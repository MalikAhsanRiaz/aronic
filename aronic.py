#!/usr/bin/env python3
"""ARONIC AI launcher + local helper endpoints.

Serves index.html on your own computer and opens it in the browser.
The AI brain is Ollama running locally; without Ollama, ARONIC still
opens in demo mode with voice, memory and Guardian tools working.

Endpoints (sab isi PC par chalte hain):
  POST /api/speak       neural voices Asad/Uzma/Gul/Salman/Swara/Madhur
  POST /api/transcribe  Whisper se awaz sunna (faster-whisper, local)
  POST /api/wake-check  openWakeWord wake check (optional, model ho to)
  POST /api/action      PC control — sirf whitelist wale kaam
  GET  /api/status      mobile remote ki maloomat (URL/PIN sirf PC par)
  GET  /api/qr.svg      mobile URL ka QR code (qrcode ho to)
  /api/ollama/*         Ollama proxy — mobile se chat ke liye

Mobile remote:  python aronic.py --lan
Phir phone (usi WiFi par) browser mein LAN URL kholo aur PIN lagao.
PIN ke baghair doosra device koi action/chat nahi kar sakta.
"""

import argparse
import asyncio
import functools
import importlib.util
import http.server
import ipaddress
import io
import json
import os
import platform
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import threading
import urllib.error
import urllib.parse
import urllib.request
import wave
import webbrowser

# Pure text helpers live in aronic_core.textutil (docs/AUDIT.md);
# re-exported here under their original names for backward compat.
# Note: monkeypatching aronic._TTS_EXPANSIONS/_WHISPER_PROMPT_ECHOES no
# longer affects the functions -- patch aronic_core.textutil instead.
from aronic_core.textutil import (  # noqa: F401
    _TTS_EXPANSIONS, _WHISPER_PROMPT_ECHOES, _clean, _clean_transcript,
    _phone_digits, normalize_model_name, prepare_tts_text)

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PORT = 8765
BUILD_ID = "2026-12-24-agent29"  # UI build marker; cache purani screen na dikhaye
OLLAMA_URL = "http://127.0.0.1:11434"

def runtime_file_path():
    """Chaltay server ka port yahan likha jata hai (3D mode parhta hai)."""
    override = os.environ.get("ARONIC_RUNTIME_FILE")
    if override:
        return override
    appdata = os.environ.get("APPDATA")
    base = os.path.join(appdata, "ARONIC AI") if appdata else \
        os.path.join(os.path.expanduser("~"), ".aronic-ai")
    return os.path.join(base, "runtime.json")


def write_runtime_file(port, tls=False):
    """Asal port profile mein likho — 3D/desktop hardcoded na rahen."""
    try:
        path = runtime_file_path()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        data = {"port": int(port), "build": BUILD_ID, "pid": os.getpid(),
                "url": "%s://127.0.0.1:%d" % (
                    "https" if tls else "http", int(port))}
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp, path)
        return path
    except Exception:
        return ""

# Neural voices ARONIC offers. Anything else is refused, so the
# endpoint can never be used as a general text-to-speech proxy.
NEURAL_VOICES = {
    "ur-PK-AsadNeural": "Asad (male, Pakistani Urdu)",
    "ur-PK-UzmaNeural": "Uzma (female, Pakistani Urdu)",
    "ur-IN-GulNeural": "Gul (female, Urdu)",
    "ur-IN-SalmanNeural": "Salman (male, Urdu)",
    "hi-IN-SwaraNeural": "Swara (female, Hindi)",
    "hi-IN-MadhurNeural": "Madhur (male, Hindi)",
}
DEFAULT_VOICE = "ur-PK-AsadNeural"
MAX_SPEAK_CHARS = 1200
MAX_AUDIO_BYTES = 25 * 1024 * 1024
WHISPER_MODELS = ("tiny", "base", "small")  # tiny/base tez, small saaf
WHISPER_MODEL = os.environ.get("ARONIC_WHISPER_MODEL", "base")
if WHISPER_MODEL not in WHISPER_MODELS:
    WHISPER_MODEL = "base"
# Prompt Roman Urdu mein hai taake transcript bhi Roman Urdu aye (command
# parser Roman alfaaz pehchanta hai) aur aam naam/hukm pehle se maloom hon.
WHISPER_INITIAL_PROMPT = (
    "Assalam o alaikum Malik, main ARONIC hoon. Roman Urdu mein baat karo. "
    "Aronic suno, kaisay ho, YouTube par gana chalao, WhatsApp kholo, "
    "message karo, call karo, Google par search karo, awaz kam karo, "
    "awaz zyada karo, briefing sunao, khabrain sunao, reminder lagao, "
    "timer lagao, screen dekho, file kholo, ruko, band karo, shukriya, Allah Hafiz.")
# _WHISPER_PROMPT_ECHOES: aronic_core.textutil se import hota hai (upar).
OLLAMA_PREFERRED_MODEL = "qwen3:8b"
OLLAMA_FAST_MODELS = ("llama3.2:1b", "qwen2.5:1.5b",
                      "llama3.2:latest", "qwen2.5:3b")
OLLAMA_KEEP_ALIVE = "30m"


# ---------------------------------------------------------------- voice out
# _TTS_EXPANSIONS/prepare_tts_text: aronic_core.textutil (upar import).
_tts_cache = {}
_tts_cache_lock = threading.Lock()


def synthesize(text, voice=DEFAULT_VOICE):
    """Return MP3 bytes for ``text`` in a neural voice.

    Raises ImportError when edge-tts is not installed, ValueError
    for an unknown voice or empty text.
    """
    if voice not in NEURAL_VOICES:
        raise ValueError("unknown voice: %s" % voice)
    text = prepare_tts_text(text)[:MAX_SPEAK_CHARS]
    if not text:
        raise ValueError("empty text")
    # agent11: server cache — dohra/prefetch jumla foran, rukawat nahi
    key = (voice, text.lower())
    with _tts_cache_lock:
        hit = _tts_cache.get(key)
        if hit:
            _tts_cache[key] = _tts_cache.pop(key)
            return hit
    import edge_tts  # optional dependency; ImportError -> 501

    async def _collect():
        chunks = []
        communicate = edge_tts.Communicate(text, voice)
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        return b"".join(chunks)

    try:
        audio = asyncio.run(asyncio.wait_for(_collect(), timeout=25))
    except asyncio.TimeoutError as exc:
        raise RuntimeError("neural voice timeout") from exc
    if audio:
        with _tts_cache_lock:
            _tts_cache[key] = audio
            while len(_tts_cache) > 40:
                _tts_cache.pop(next(iter(_tts_cache)))
    return audio


# --------------------------------------------------------------- voice in
_whisper_models = {}
_whisper_lock = threading.Lock()


def _load_whisper(model_name=None):
    """faster-whisper model ek dafa load karo (pehli dafa download hoga).

    tiny/base tez hain, small sab se saaf lekin sust. ImportError agar
    faster-whisper install nahi hai, ValueError ghalat model par.
    """
    name = (model_name or WHISPER_MODEL).strip().lower()
    if name not in WHISPER_MODELS:
        raise ValueError("unknown whisper model: %s" % name)
    if name in _whisper_models:
        return _whisper_models[name]
    with _whisper_lock:
        if name not in _whisper_models:
            from faster_whisper import WhisperModel  # ImportError -> 501
            _whisper_models[name] = WhisperModel(
                name, device="cpu", compute_type="int8")
    return _whisper_models[name]


def whisper_available():
    # find_spec: bhaari import har /api/status par na ho (interface
    # sust lagta tha). Asal import transcribe ke waqt hota hai.
    return _module_present("faster_whisper")


# ------------------------------------------- open-source voice detector
# Silero VAD (MIT, snakers4) aur openWakeWord (Apache-2.0 code,
# dscripka) — dono OPTIONAL hain. Install na hon, model na ho, ya
# koi error aye to ARONIC puranay tareeqay (browser wake + Whisper
# ka apna VAD) par chalta rehta hai, kabhi rukta nahi.
def _module_present(name):
    """Package hai ya nahi — import kiye baghair (torch bhaari hai)."""
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def silero_vad_available():
    return (os.environ.get("ARONIC_SILERO_VAD", "1") != "0"
            and _module_present("silero_vad"))


_silero_model = None
_silero_failed = False
_silero_lock = threading.Lock()


def _load_silero_vad():
    """Silero VAD model ek dafa load karo; na mile to None (fallback)."""
    global _silero_model, _silero_failed
    if _silero_model is not None or _silero_failed:
        return _silero_model
    with _silero_lock:
        if _silero_model is None and not _silero_failed:
            try:
                from silero_vad import load_silero_vad
                _silero_model = load_silero_vad()
            except Exception:
                _silero_failed = True
    return _silero_model


def _silero_speech_timestamps(model, samples):
    """Silero se speech hisay (sample number mein) lao."""
    import torch
    from silero_vad import get_speech_timestamps

    audio = torch.from_numpy(samples)
    return get_speech_timestamps(
        audio, model, sampling_rate=16000, threshold=0.35,
        min_speech_duration_ms=80, min_silence_duration_ms=300,
        speech_pad_ms=200)


def trim_speech_silero(samples):
    """Silero VAD se khamoshi kaat kar sirf boli hui awaz rakho.

    Optional hai: package/model/error kuch bhi ho to asal audio
    waisa ka waisa wapis. Speech bilkul na mile tab bhi asal audio
    hi jata hai — aadha suna jumla phenkna nahi, best guess chalegi.
    Khamoshi katne se Whisper tez hota hai aur khaali hisay par
    ghalat alfaaz (hallucination) kam ate hain.
    """
    try:
        import numpy as np

        samples = np.asarray(samples, dtype=np.float32)
        if len(samples) < 4800 or not silero_vad_available():
            return samples
        model = _load_silero_vad()
        if model is None:
            return samples
        stamps = _silero_speech_timestamps(model, samples)
        if not stamps:
            return samples
        parts = [samples[max(0, int(s["start"])):int(s["end"])]
                 for s in stamps]
        parts = [p for p in parts if len(p)]
        if not parts:
            return samples
        trimmed = np.concatenate(parts).astype(np.float32)
        # Bohat chhota reh jaye ya kuch kata hi na ho to asal rakho
        if len(trimmed) < 3200 or len(trimmed) >= len(samples):
            return samples
        return np.ascontiguousarray(trimmed)
    except Exception:
        return samples


def wake_model_path():
    """Custom "Aronic" wake model ka path, agar rakha ho.

    openWakeWord ke tayyar model (alexa/hey_jarvis waghera) ARONIC
    ke naam ke nahi hain aur un ki license bhi alag hai, is liye
    hum koi model bundle nahi karte. Apna train kiya hua model
    aronic_wake.onnx naam se is folder mein rakho, ya
    ARONIC_WAKE_MODEL mein path do — tab hi ye rasta chalta hai,
    warna browser wake word hi kaam karta hai.
    """
    env = os.environ.get("ARONIC_WAKE_MODEL", "").strip()
    if env and os.path.isfile(env):
        return env
    for name in ("aronic_wake.onnx", "aronic_wake.tflite"):
        path = os.path.join(HERE, name)
        if os.path.isfile(path):
            return path
    return ""


def openwakeword_available():
    return _module_present("openwakeword") and bool(wake_model_path())


_oww_model = None
_oww_failed = False
_oww_lock = threading.Lock()


def _load_openwakeword():
    """openWakeWord model ek dafa load karo; na mile to None."""
    global _oww_model, _oww_failed
    if _oww_model is not None or _oww_failed:
        return _oww_model
    with _oww_lock:
        if _oww_model is None and not _oww_failed:
            try:
                from openwakeword.model import Model

                path = wake_model_path()
                if not path:
                    _oww_failed = True
                    return None
                framework = "onnx" if path.endswith(".onnx") else "tflite"
                _oww_model = Model(wakeword_models=[path],
                                   inference_framework=framework)
            except Exception:
                _oww_failed = True
    return _oww_model


def detect_wake_word(samples, threshold=0.5):
    """openWakeWord se wake naam check karo.

    Returns {"wake": bool, "score": float} ya None jab openWakeWord
    ya custom model mojood nahi — tab browser wake hi rasta hai.
    """
    try:
        import numpy as np

        if not openwakeword_available():
            return None
        model = _load_openwakeword()
        if model is None:
            return None
        pcm = np.clip(np.asarray(samples, dtype=np.float32),
                      -1.0, 1.0)
        pcm = (pcm * 32767).astype(np.int16)
        if hasattr(model, "reset"):
            model.reset()
        best = 0.0
        # openWakeWord 16 kHz par 1280 sample (80ms) ke frame leta hai
        for i in range(0, max(len(pcm), 1), 1280):
            frame = pcm[i:i + 1280]
            if len(frame) < 1280:
                frame = np.pad(frame, (0, 1280 - len(frame)))
            scores = model.predict(frame)
            if isinstance(scores, dict) and scores:
                best = max(best, float(max(scores.values())))
        return {"wake": best >= threshold, "score": round(best, 4)}
    except Exception:
        return None


def decode_wav_to_array(data):
    """WAV bytes ko 16 kHz mono float32 array mein badlo (stdlib wave).

    Ye is liye hai ke faster-whisper ka apna audio kholna PyAV (av)
    par hai, aur puranay av par wo "open() got an unexpected keyword
    argument 'metadata_errors'" de kar gir jata hai. Browser ab WAV
    bhejta hai, hum khud decode karke Whisper ko array dete hain —
    av.open chalta hi nahi, version ka masla hi khatam.
    """
    import numpy as np  # faster-whisper ke saath ata hai

    with wave.open(io.BytesIO(data), "rb") as wav:
        channels = wav.getnchannels()
        width = wav.getsampwidth()
        rate = wav.getframerate()
        frames = wav.readframes(wav.getnframes())
    if width == 2:
        samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32)
        samples /= 32768.0
    elif width == 1:
        samples = (np.frombuffer(frames, dtype=np.uint8)
                   .astype(np.float32) - 128.0) / 128.0
    elif width == 4:
        samples = np.frombuffer(frames, dtype=np.int32).astype(np.float32)
        samples /= 2147483648.0
    else:
        raise ValueError("unsupported wav sample width: %s" % width)
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    if rate != 16000 and len(samples):
        target = int(len(samples) * 16000 / rate)
        samples = np.interp(
            np.linspace(0, len(samples) - 1, target),
            np.arange(len(samples)), samples).astype(np.float32)
    return normalize_audio_array(samples)


def normalize_audio_array(samples):
    """Halki/door ki awaz ko Whisper ke liye barabar zor par lao.

    DC offset hatao, phir peak ko 0.95 tak uthao (zyada se zyada 12x,
    taake sirf shor ho to wo cheekh na ban jaye). Browser bhi WAV
    banate waqt yehi karta hai — dono taraf ho to koi raasta halka
    nahi rehta.
    """
    import numpy as np

    samples = np.asarray(samples, dtype=np.float32)
    if not len(samples):
        return samples
    samples = samples - float(np.mean(samples))
    peak = float(np.max(np.abs(samples)))
    if 0.001 < peak < 0.95:
        gain = min(0.95 / peak, 12.0)
        samples = np.clip(samples * gain, -1.0, 1.0)
    return np.ascontiguousarray(samples, dtype=np.float32)


# _clean_transcript: aronic_core.textutil (upar import).
def _transcribe_once(model, audio, language):
    """Ek koshish: (text, score). Score zyada = zyada bharosa.

    beam_size=5 aur temperature=0 se ghalat alfaaz kam hote hain.
    VAD bohat naram rakha hai (threshold 0.25, speech_pad 500ms) aur
    no_speech/log_prob ki hadd neechi hai taake halki ya door ki
    awaz ka aadha jumla bhi wapis aye — khaali transcript par
    ARONIC ko "dobara bolo" kehna hi na pare, best guess chalti hai.
    """
    segments, _info = model.transcribe(
        audio,
        language=language,
        beam_size=5,
        temperature=0,
        condition_on_previous_text=False,
        without_timestamps=True,
        vad_filter=True,
        vad_parameters={
            "threshold": 0.25,
            "min_speech_duration_ms": 50,
            "min_silence_duration_ms": 700,
            "speech_pad_ms": 500,
        },
        no_speech_threshold=0.7,
        log_prob_threshold=-1.8,
        compression_ratio_threshold=2.4,
        initial_prompt=WHISPER_INITIAL_PROMPT,
    )
    parts, log_probs, no_speech = [], [], []
    for seg in segments:
        parts.append((getattr(seg, "text", "") or "").strip())
        if getattr(seg, "avg_logprob", None) is not None:
            log_probs.append(float(seg.avg_logprob))
        if getattr(seg, "no_speech_prob", None) is not None:
            no_speech.append(float(seg.no_speech_prob))
    text = _clean_transcript(" ".join(parts))
    if not text:
        return "", -99.0
    score = (sum(log_probs) / len(log_probs)) if log_probs else -0.5
    if no_speech:
        score -= max(no_speech)
    return text, score


_transcribe_lock = threading.Lock()


def _transcribe_audio_inner(data, suffix=".webm", model_name=None):
    """Audio bytes ko text mein badlo (Urdu/Roman Urdu/English).

    Pehle Urdu, phir auto-detect, phir English try hota hai — jo
    koshish saaf text de wahi ruk jati hai, kamzor/khaali ho to agli
    zubaan khud try hoti hai. Raises ImportError jab faster-whisper
    nahi hai, ValueError khaali audio ya ghalat model par. Pehli dafa
    model download hoga (tiny ~75 MB, base ~145 MB, small ~500 MB),
    phir sab offline hai. WAV aye to khud decode + normalize karke
    array dete hain (purana PyAV metadata_errors bug bypass).
    """
    if not data:
        raise ValueError("empty audio")
    model = _load_whisper(model_name)
    audio = None
    if (suffix or "").lower() == ".wav" or data[:4] == b"RIFF":
        try:
            decoded = decode_wav_to_array(data)
        except Exception:
            decoded = None
        if decoded is not None and len(decoded):
            # Silero VAD (optional) khamoshi kaat de to Whisper tez
            # aur saaf; na ho to audio waisa hi jata hai
            audio = trim_speech_silero(decoded)
    path = None
    if audio is None:
        fd, path = tempfile.mkstemp(suffix=suffix or ".webm")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        audio = path
    try:
        best_text, best_score = "", -99.0
        for language in ("ur", None, "en"):
            try:
                text, score = _transcribe_once(model, audio, language)
            except TypeError as exc:
                if "metadata_errors" in str(exc):
                    raise RuntimeError(
                        "PyAV (av) package purana hai. Command Prompt mein "
                        "chalao: pip install -U av faster-whisper — phir "
                        "ARONIC dobara kholo.") from exc
                raise
            if score > best_score:
                best_text, best_score = text, score
            # Theek-thaak jawab mil gaya to baaki koshishon ka intezar
            # nahi — aadha suna jumla bhi best guess ke tor par qabool.
            # Theek-thaak text mil jaye to baaki zubaanon ki poori
            # transcription dobara na chalao — yahi 3x susti thi.
            # Sirf khaali/bohat kamzor jawab par agli zubaan try ho.
            if best_text and (best_score > -2.0 or
                              (best_score > -3.5 and
                               len(best_text.split()) >= 3)):
                break
        return best_text
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def transcribe_audio(data, suffix=".webm", model_name=None):
    """Ek waqt mein ek hi transcription — room chunks aur voice
    race saath chal paren to CPU par do Whisper ek dusray ko sust
    kar dete thay aur jawab aur dair se ata tha."""
    with _transcribe_lock:
        return _transcribe_audio_inner(data, suffix, model_name)


# ------------------------------------------------------------ local brain
# normalize_model_name: aronic_core.textutil (upar import).
def pick_ollama_model(names, saved=""):
    """Installed models mein se sahi chuno. Purani saved setting jo
    ab installed nahi, wo kabhi nahi chalegi (yahi 'model not found'
    ki wajah thi) — qwen3:8b pehle, phir saved (agar installed ho),
    phir tez models, phir jo bhi pehla installed ho."""
    installed = [str(n) for n in (names or []) if n]
    if not installed:
        return ""
    by_norm = {}
    for n in installed:
        by_norm.setdefault(normalize_model_name(n), n)
    for want in (OLLAMA_PREFERRED_MODEL, saved) + OLLAMA_FAST_MODELS:
        hit = by_norm.get(normalize_model_name(want))
        if hit:
            return hit
    return installed[0]


_ollama_cache = {"at": 0.0, "data": None}


def ollama_status(force=False):
    """Ollama se installed models poochho (127.0.0.1, phir localhost).
    10 second cache taake /api/status sust na ho. Kabhi exception
    nahi — Roman Urdu error ke saath dict wapis."""
    import time as _time
    now = _time.time()
    if not force and _ollama_cache["data"] is not None and \
            now - _ollama_cache["at"] < 10:
        return _ollama_cache["data"]
    urls = [OLLAMA_URL]
    if "127.0.0.1" in OLLAMA_URL:
        urls.append(OLLAMA_URL.replace("127.0.0.1", "localhost"))
    names, last_err = [], ""
    for base in urls:
        try:
            with urllib.request.urlopen(base + "/api/tags",
                                        timeout=3) as res:
                data = json.loads(res.read().decode("utf-8"))
            names = [m.get("name") for m in data.get("models", [])
                     if isinstance(m, dict) and m.get("name")]
            last_err = ""
            break
        except Exception as exc:
            last_err = str(exc)
    if last_err:
        result = {"ok": False, "models": [], "selected": "",
                  "error": "Ollama band hai — Ollama app kholo, "
                           "phir Aronic dobara kholo."}
    elif not names:
        result = {"ok": False, "models": [], "selected": "",
                  "error": "Ollama chal raha hai lekin model koi "
                           "nahi — Command Prompt mein likho: "
                           "ollama pull qwen3:8b"}
    else:
        result = {"ok": True, "models": names,
                  "selected": pick_ollama_model(names), "error": ""}
    _ollama_cache.update(at=now, data=result)
    return result


def preload_ollama():
    """Pasandeeda installed model pehle se garam rakho (keep_alive).
    Ollama band ho ya model na ho to khamoshi se wapis."""
    status = ollama_status(force=True)
    model = status.get("selected") or ""
    if not model:
        return None
    body = json.dumps({"model": model, "prompt": "",
                       "keep_alive": OLLAMA_KEEP_ALIVE,
                       "stream": False}).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA_URL + "/api/generate", data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as res:
            res.read()
    except Exception:
        return None
    return model


def preload_ollama_async():
    """Preload background thread mein — ARONIC khulna na ruke."""
    if os.environ.get("ARONIC_NO_PRELOAD"):
        return None
    thread = threading.Thread(target=preload_ollama, daemon=True)
    thread.start()
    return thread


# ------------------------------------------------------------- PC control
# Sirf yehi actions chal sakte hain. Koi arbitrary command / URL nahi —
# browser ya mobile se koi bhi aur cheez mangay to refuse.
ALLOWED_ACTIONS = {
    "youtube_search", "youtube_home", "whatsapp_open",
    "whatsapp_message", "whatsapp_call", "google_search",
    "open_app", "volume", "open_mail", "browser_home",
    "site_search", "open_site",
    "close_app", "window_action", "running_apps", "system_status",
    "brightness", "screenshot", "organize_files", "create_folder",
    "workflow",
    # Jarvis-inspired app/system access (clean-room winaccess)
    "press_key", "hotkey", "media_control", "scroll_access",
    "type_access", "active_window", "uia_inspect", "uia_click",
    "pc_info", "services_status", "browser_open", "tray_status",
    "installed_check",
}
ALLOWED_APPS = {"notepad", "calculator", "explorer", "chrome", "spotify"}


# _clean/_phone_digits: aronic_core.textutil (upar import).
def _first_youtube_video(query, fetcher=None):
    """YouTube search page se pehli video ka ID nikalo (best effort)."""
    url = "https://www.youtube.com/results?search_query=" + \
        urllib.parse.quote_plus(query)
    try:
        if fetcher is not None:
            html = fetcher(url)
        else:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=3) as res:
                html = res.read().decode("utf-8", "ignore")
        m = re.search(r'"videoId":"([A-Za-z0-9_-]{11})"', html)
        if m:
            return "https://www.youtube.com/watch?v=%s&autoplay=1" % m.group(1)
    except Exception:
        pass
    return None


def _app_command(app):
    """Whitelist app ke liye command list (shell kabhi nahi)."""
    system = platform.system()
    if system == "Windows":
        return {
            "notepad": ["notepad.exe"],
            "calculator": ["calc.exe"],
            "explorer": ["explorer.exe"],
            # cmd /c start kabhi nahi: seedha argument list.
            "chrome": ["explorer.exe", "https://www.google.com"],
            "spotify": ["explorer.exe", "spotify:"],
        }[app]
    return {
        "notepad": ["gedit"],
        "calculator": ["gnome-calculator"],
        "explorer": ["xdg-open", os.path.expanduser("~")],
        "chrome": ["google-chrome"],
        "spotify": ["xdg-open", "https://open.spotify.com"],
    }[app]


def _verify_launched_app(name, window_backend=None, sleeper=None,
                         attempts=8):
    """Launch ke baad asal window/process confirm karo.

    True = window mili, False = backend tha magar window nahi ayi,
    None = is machine par verify ka zariya hi nahi (jhoot nahi).
    """
    backend = window_backend
    if backend is None and platform.system() == "Windows":
        from aronic_core.operator import default_window_backend
        backend = default_window_backend()
    if backend is None:
        return None
    from aronic_core.operator import AppController
    import time
    sleeper = sleeper or time.sleep
    controller = AppController(backend, sleeper=lambda s: None)
    for attempt in range(max(1, attempts)):
        try:
            if controller.is_running(name):
                return True
        except Exception:
            return None
        if attempt + 1 < attempts:
            sleeper(0.4)
    return False


def _launch_result_message(label, verified, fallback=False):
    if fallback and verified is True:
        return ("Malik, %s desktop app ki window confirm nahi hui, "
                "is liye browser mein khol diya hai." % label)
    if verified is True:
        return "Malik, %s open kar diya hai." % label
    if verified is False:
        return ("Malik, %s nahi khul saka — spawn ke baad uski "
                "window confirm nahi hui. Diagnostic mein exact "
                "attempt/error dekh lo." % label)
    if fallback:
        return ("Malik, %s desktop app ki window confirm nahi hui, "
                "is liye browser mein khol diya hai." % label)
    return ("Malik, %s kholne ka hukm bhej diya hai; is machine "
            "par window verify ka zariya nahi mila." % label)


def _spawn_detached(cmd, runner=None, cwd=None):
    """Argument-list spawn jo Aronic band honay par app ko na mare.

    Merged zip ka proven rasta shortcut/AppsFolder tha. Direct .exe
    par working directory shortcut jaisi rakho, stdio band karo aur
    Windows par alag process group do — warna kuch apps Aronic ke
    invalid/console handles ya ghalat cwd ki wajah se khamoshi se
    band ho jati hain. Test runner ko sirf argv milta hai.
    """
    argv = [str(x) for x in cmd]
    if runner is not None:
        return runner(argv)
    kwargs = {"stdin": subprocess.DEVNULL,
              "stdout": subprocess.DEVNULL,
              "stderr": subprocess.DEVNULL, "close_fds": True}
    if cwd and os.path.isdir(cwd):
        kwargs["cwd"] = cwd
    if platform.system() == "Windows":
        kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200) |
            getattr(subprocess, "DETACHED_PROCESS", 0x8))
    return subprocess.Popen(argv, **kwargs)


def _volume_command(direction):
    if platform.system() == "Windows":
        code = {"up": 175, "down": 174, "mute": 173}[direction]
        script = ("(New-Object -ComObject WScript.Shell)"
                  ".SendKeys([char]%d)" % code)
        return ["powershell", "-NoProfile", "-Command", script]
    arg = {"up": "5%+", "down": "5%-", "mute": "toggle"}[direction]
    return ["pactl", "set-sink-volume", "@DEFAULT_SINK@", arg] \
        if direction != "mute" else \
        ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"]


def _pyautogui():
    # DPI scaling (125%/150%) par coordinates screen se na milen to
    # click galat jagah lagta hai — pehle process ko DPI-aware karo
    if platform.system() == "Windows":
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    import pyautogui  # ImportError -> 501, hint ke saath
    pyautogui.FAILSAFE = True  # mouse corner mein le jao to ruk jayega
    pyautogui.PAUSE = 0.03
    return pyautogui


class VisualActionError(ValueError):
    """Visual kaam beech mein ruka — wajah + steps saath jate hain,
    taake ARONIC khamosh na rahe, bol kar bataye kahan ruka."""

    def __init__(self, message, steps=None):
        super().__init__(message)
        self.steps = list(steps or [])


def _visual_log_path():
    override = os.environ.get("ARONIC_VISUAL_LOG")
    if override:
        return override
    appdata = os.environ.get("APPDATA")
    base = os.path.join(appdata, "ARONIC AI") if appdata else \
        os.path.join(os.path.expanduser("~"), ".aronic-ai")
    return os.path.join(base, "visual.log")


def _visual_log(step):
    """Har visual step file mein likho — masla aye to wajah mile."""
    try:
        import time
        path = _visual_log_path()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with open(path, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (stamp, step))
        return path
    except Exception:
        return ""


def _log_step(steps, text):
    steps.append(text)
    _visual_log(text)
    return text


# ------------------------------------------------- clipboard (focus check)
# Type karne ke baad Ctrl+A/Ctrl+C se parh kar confirm karte hain ke
# lafz asal mein usi khane mein gaye. Baghair is check ke, app samne
# na ho to typing kahin aur chali jati thi aur pata bhi nahi chalta tha.
def _clipboard_get(gui=None):
    if gui is not None and hasattr(gui, "get_clipboard"):
        return gui.get_clipboard()
    if platform.system() != "Windows":
        return None
    try:
        import ctypes
        import time
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        # Clipboard kisi aur app ke paas lock ho to thora intezar karke
        # dobara try karo — ek fail par "verify nahi ho saka" keh kar
        # jhooti kamyabi nahi manni chahiye
        opened = False
        for _try in range(4):
            if user32.OpenClipboard(None):
                opened = True
                break
            time.sleep(0.08)
        if not opened:
            return None
        try:
            handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
            if not handle:
                return ""
            ptr = kernel32.GlobalLock(handle)
            try:
                return ctypes.wstring_at(ptr) if ptr else ""
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()
    except Exception:
        return None


def _clipboard_set(text, gui=None):
    if gui is not None and hasattr(gui, "set_clipboard"):
        gui.set_clipboard(text)
        return True
    if platform.system() != "Windows":
        return False
    try:
        import ctypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        data = (str(text) + "\0").encode("utf-16-le")
        handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        if not handle:
            return False
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            kernel32.GlobalFree(handle)
            return False
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(handle)
        if not user32.OpenClipboard(None):
            kernel32.GlobalFree(handle)
            return False
        try:
            user32.EmptyClipboard()
            if user32.SetClipboardData(13, handle):
                return True  # handle ab system ka hai, free nahi karna
            kernel32.GlobalFree(handle)
            return False
        finally:
            user32.CloseClipboard()
    except Exception:
        return False


def _paste_visible(gui, text, sleeper):
    """Clipboard se paste — typewrite na chale (Urdu script) to ye."""
    if not _clipboard_set(text, gui):
        return False
    gui.hotkey("ctrl", "v")
    sleeper(0.15)
    return True


_FIELD_SENTINEL = "aronic-verify-7f3a9c-empty-field"


def _field_text(gui, sleeper):
    """Focus wale khane ka text Ctrl+A/Ctrl+C se parho (None = na parha).

    Khaali khane mein Ctrl+C Windows par clipboard badalta hi nahi —
    pehle Malik ka purana copy kiya text khane ka text samjha jata
    tha, wo WhatsApp message ke aage jur jata tha aur auto-send ke
    baad khaali khana bhi bhara lagta tha (dobara send ki koshish).
    Ab pehle ek nishan clipboard mein rakho; copy ke baad bhi wahi
    nishan ho to khana khaali hai.
    """
    before = _clipboard_get(gui)
    if before is None:
        return None
    if not _clipboard_set(_FIELD_SENTINEL, gui):
        return None
    gui.hotkey("ctrl", "a")
    sleeper(0.06)
    gui.hotkey("ctrl", "c")
    sleeper(0.08)
    text = _clipboard_get(gui)
    gui.press("end")  # selection khatam, cursor aakhir par
    _clipboard_set(before, gui)  # Malik ka clipboard wapis
    if text is None or text == _FIELD_SENTINEL:
        return "" if text == _FIELD_SENTINEL else None
    return text


def _type_and_verify(gui, text, sleeper, steps, what="text",
                     existing=""):
    """Saamne type karo, phir parh kar confirm karo ke likha gaya.

    Pehle typewrite (aankhon ke saamne harf harf), na mile to saaf
    karke clipboard paste. Dono fail hon to VisualActionError —
    jhooti "ho gaya" kabhi nahi.
    """
    expected = (existing + text) if existing else text
    _type_visible(gui, text)
    sleeper(0.12)
    got = _field_text(gui, sleeper)
    if got is None:
        _log_step(steps, "%s type kar diya (focus check mumkin nahi "
                         "tha)." % what)
        return True
    if got.strip() == expected.strip():
        _log_step(steps, "%s type ho gaya, parh kar confirm bhi kar "
                         "liya." % what)
        return True
    _visual_log("%s typewrite se nahi gaya (khane mein: %r) — paste "
                "try kar raha hon." % (what, (got or "")[:60]))
    # Khana saaf karke paste karo (purana draft tha to wo bhi wapis)
    gui.hotkey("ctrl", "a")
    sleeper(0.06)
    gui.press("backspace")
    sleeper(0.08)
    if _paste_visible(gui, expected, sleeper):
        got = _field_text(gui, sleeper)
        if got is not None and got.strip() == expected.strip():
            _log_step(steps, "%s paste karke likh diya, confirm bhi "
                             "ho gaya." % what)
            return True
    raise VisualActionError(
        "Malik, %s likha nahi ja saka — khana focus mein nahi aya. "
        "App ko saamne bari window mein khol kar dobara bolo, main "
        "phir koshish karunga." % what, steps)


def _click_visible(gui, x, y):
    """Mouse insaan ki tarah ahista wahan le ja kar click karo —
    Malik ko cursor chalta hua dikhe, achanak teleport na ho."""
    try:
        gui.moveTo(int(x), int(y), duration=0.18)
    except Exception:
        pass
    gui.click(int(x), int(y))


# -------------------------------------- dekh kar click (UI Automation)
# Coordinate andazay se click aksar ghalat jagah lagta tha (layout,
# DPI, 14-inch tang window). Windows UI Automation app ke andar ke
# asal hisse naam/type se deta hai: search khana, chat list mein
# exact naam, message khana, voice/video call button. Pehle ye
# rasta, phir screenshot OCR, phir template tasveer, aakhir mein
# purana coordinate andaza. Package na ho to kuch rukta nahi.
_UIA_NAMES = {
    "search": ("search or start new chat", "search", "search chats",
               "تلاش", "search or start a new chat"),
    "message": ("type a message", "type message", "message",
                "پیغام لکھیں", "پیغام"),
    "send": ("send", "بھیجیں"),
    "voice": ("voice call", "audio call", "call", "آواز کال"),
    "video": ("video call", "ویڈیو کال"),
}
_UIA_TYPES = {
    "search": ("edit", "combobox"),
    "message": ("edit",),
    "send": ("button",),
    "voice": ("button",),
    "video": ("button",),
    "chat": ("listitem", "dataitem", "button", "text", "treeitem"),
}


def _norm_uia_text(text):
    return re.sub(r"\s+", " ", str(text or "").strip().lower())


def _uia_attr(element, *names):
    for name in names:
        try:
            value = element.get(name) if isinstance(element, dict) \
                else getattr(element, name, None)
            if callable(value):
                value = value()
            if value not in (None, ""):
                return value
        except Exception:
            continue
    # pywinauto wrapper: element_info ke andar naam/type hota hai
    try:
        info = element.element_info
        for name in names:
            value = getattr(info, name, None)
            if value not in (None, ""):
                return value
    except Exception:
        pass
    return None


def _uia_rect(element):
    """Element ki asal jagah (left, top, right, bottom) ya None."""
    raw = _uia_attr(element, "rect", "bounding_rectangle",
                    "BoundingRectangle", "rectangle")
    if raw is None:
        return None
    try:
        if isinstance(raw, dict):
            left = raw.get("left", raw.get("x", 0))
            top = raw.get("top", raw.get("y", 0))
            right = raw.get("right", left + raw.get("width", 0))
            bottom = raw.get("bottom", top + raw.get("height", 0))
        elif isinstance(raw, (list, tuple)) and len(raw) == 4:
            left, top, right, bottom = raw
        else:
            left, top = raw.left, raw.top
            right = getattr(raw, "right", None)
            bottom = getattr(raw, "bottom", None)
            if right is None:
                right = left + raw.width
            if bottom is None:
                bottom = top + raw.height
        rect = (int(left), int(top), int(right), int(bottom))
    except Exception:
        return None
    if rect[2] - rect[0] <= 2 or rect[3] - rect[1] <= 2:
        return None
    return rect


def _uia_info(element):
    name = _uia_attr(element, "name", "Name", "window_text",
                     "friendly_class_name")
    ctype = _uia_attr(element, "control_type", "ControlTypeName",
                      "controltype", "class_name", "ClassName")
    ctype = _norm_uia_text(ctype).replace("control", "").strip()
    return {
        "element": element,
        "name": str(name or ""),
        "type": ctype,
        "automation_id": str(_uia_attr(
            element, "automation_id", "AutomationId") or ""),
        "rect": _uia_rect(element),
    }


def _uia_children(element):
    try:
        if isinstance(element, dict):
            return list(element.get("children") or [])
        for method in ("GetChildren", "children"):
            fn = getattr(element, method, None)
            if callable(fn):
                return list(fn() or [])
    except Exception:
        pass
    return []


def _uia_walk(root, max_nodes=3000, max_depth=14):
    """UIA tree ke saaray hisse (breadth pehle, hadd ke saath)."""
    if root is None:
        return []
    out, queue = [], [(root, 0)]
    while queue and len(out) < max_nodes:
        element, depth = queue.pop(0)
        out.append(element)
        if depth < max_depth:
            queue.extend((child, depth + 1)
                         for child in _uia_children(element))
    return out


def _uia_score(info, kind, contact="", rect=None, sidebar=None):
    """Element kitna pakka match hai; -1 = bilkul nahi."""
    name = _norm_uia_text(info["name"])
    ctype = info["type"]
    auto_id = _norm_uia_text(info["automation_id"])
    er = info["rect"]
    if er is None:
        return -1
    if rect and not (rect[0] - 4 <= er[0] and er[2] <= rect[2] + 4
                     and rect[1] - 4 <= er[1]
                     and er[3] <= rect[3] + 4):
        return -1  # window se bahir wala hissa kabhi click nahi
    if kind == "chat":
        wanted = _norm_uia_text(contact)
        if not wanted or ctype == "edit":
            return -1  # search khane mein likha naam chat nahi hai
        first = re.split(r"[\n\r]", name)[0].strip()
        if name == wanted or first == wanted:
            score = 100
        elif re.match(re.escape(wanted) + r"\s*[,|:\-–—]", name):
            score = 90  # "Ali, salaam, 9:41 PM" wali list item
        else:
            return -1  # "Ali" ke liye "Alina" kabhi nahi
        if ctype in _UIA_TYPES["chat"]:
            score += 10
        if rect and sidebar:
            cx = (er[0] + er[2]) // 2
            if cx > rect[0] + sidebar + 24:
                return -1  # upar chat header hai, list wali chat nahi
            if er[1] < rect[1] + 110:
                return -1  # search khane ke aas paas hai
            score += 10
        return score
    names = _UIA_NAMES.get(kind, ())
    if kind == "voice" and "video" in name:
        return -1
    if kind == "message" and "search" in name:
        return -1
    if kind == "search" and "message" in name:
        return -1
    score = -1
    for wanted in names:
        if name == wanted:
            score = max(score, 100)
        elif wanted in name:
            score = max(score, 75)
        elif wanted.replace(" ", "") in auto_id.replace(" ", ""):
            score = max(score, 70)
    if score < 0:
        return -1
    if ctype in _UIA_TYPES.get(kind, ()):
        score += 15
    elif ctype and kind in ("search", "message") and ctype != "edit":
        score -= 25
    if rect:
        if kind == "search" and er[1] > rect[1] + 240:
            score -= 30
        if kind == "message" and er[3] < rect[3] - 220:
            score -= 30
        if kind in ("voice", "video", "send") and \
                er[0] < rect[0] + (rect[2] - rect[0]) // 3:
            score -= 20
    return score


def _uia_root(window, gui):
    """Window ka UIA root: test wala nakli tree, warna asal Windows.

    Pehle uiautomation, phir pywinauto (backend='uia'). Dono
    optional hain — na hon to None aur puranay rastay chalte hain.
    """
    for source in (gui, window):
        if source is None:
            continue
        root = getattr(source, "uia_root", None)
        try:
            root = root() if callable(root) else root
        except Exception:
            root = None
        if root is not None:
            return root
        getter = getattr(source, "get_uia_root", None)
        if callable(getter):
            try:
                root = getter(window)
            except TypeError:
                try:
                    root = getter()
                except Exception:
                    root = None
            except Exception:
                root = None
            if root is not None:
                return root
    if platform.system() != "Windows":
        return None
    hwnd = _window_hwnd(window)
    if not hwnd:
        return None
    try:
        import uiautomation
        root = uiautomation.ControlFromHandle(int(hwnd))
        if root is not None:
            return root
    except Exception as exc:
        _visual_log("uiautomation nahi chala: %s" % exc)
    try:
        from pywinauto import Application
        app = Application(backend="uia").connect(handle=int(hwnd))
        return app.window(handle=int(hwnd))
    except Exception as exc:
        _visual_log("pywinauto nahi chala: %s" % exc)
    return None


def _uia_find(window, gui, kind, contact="", rect=None, sidebar=None):
    """Naam/type se sab se pakka element dhoondo (info dict ya None)."""
    root = _uia_root(window, gui)
    if root is None:
        return None
    best, best_score = None, 49  # kamzor match par click nahi
    for element in _uia_walk(root):
        info = _uia_info(element)
        score = _uia_score(info, kind, contact, rect, sidebar)
        if score > best_score:
            best, best_score = info, score
    if best is not None:
        _visual_log("UIA %s mila: name=%r type=%s rect=%s score=%s"
                    % (kind, best["name"], best["type"],
                       best["rect"], best_score))
    return best


def _uia_click(window, gui, kind, steps, label, contact="",
               rect=None, sidebar=None):
    """Dekh kar exact element ke center par click; True = ho gaya."""
    info = _uia_find(window, gui, kind, contact, rect, sidebar)
    if info is None:
        return False
    element, er = info["element"], info["rect"]
    # Khana ho to pehle focus bhi maango, phir mouse se click saamne
    # dikhao taake Malik ko pata chale kahan click hua
    for method in ("SetFocus", "set_focus"):
        fn = getattr(element, method, None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass
            break
    cx, cy = (er[0] + er[2]) // 2, (er[1] + er[3]) // 2
    _log_step(steps, "Dekh kar click kar raha hon: %s." % label)
    _click_visible(gui, cx, cy)
    _log_step(steps, "Dekh kar %s par click kar diya." % label)
    return True


def _ocr_data(gui):
    """Screenshot se lafz + jagah (pytesseract, warna easyocr).

    Dono optional hain. easyocr bhari hai, is liye sirf tab jab
    pytesseract na mile; model pehli dafa download ho sakta hai.
    """
    injected = getattr(gui, "ocr_data", None)
    if injected is not None:
        try:
            return injected() if callable(injected) else injected
        except Exception:
            return None
    try:
        import pytesseract
        return pytesseract.image_to_data(
            gui.screenshot(), output_type=pytesseract.Output.DICT)
    except Exception:
        pass
    try:
        import easyocr
        reader = getattr(_ocr_data, "_reader", None)
        if reader is None:
            reader = easyocr.Reader(["en"], gpu=False, verbose=False)
            _ocr_data._reader = reader
        shot = gui.screenshot()
        try:
            import numpy as np
            image = np.array(shot)
        except Exception:
            image = shot
        data = {"text": [], "left": [], "top": [], "width": [],
                "height": [], "block_num": [], "par_num": [],
                "line_num": []}
        for i, (box, text, _conf) in enumerate(
                reader.readtext(image) or []):
            xs = [int(p[0]) for p in box]
            ys = [int(p[1]) for p in box]
            data["text"].append(str(text))
            data["left"].append(min(xs)); data["top"].append(min(ys))
            data["width"].append(max(xs) - min(xs))
            data["height"].append(max(ys) - min(ys))
            data["block_num"].append(1); data["par_num"].append(1)
            data["line_num"].append(i + 1)
        return data
    except Exception:
        return None


def _template_match_click(gui, image_path, rect=None, steps=None,
                          label="button"):
    """Icon ki tasveer screen par dhoond kar exact center click.

    Pehle OpenCV multi-scale template matching (header walay hisse
    tak mehdood), warna pyautogui locateCenterOnScreen.
    """
    try:
        import cv2
        import numpy as np
        shot = gui.screenshot()
        screen = cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2GRAY)
        template = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
        if template is not None and screen.size:
            ox = oy = 0
            region = screen
            if rect:
                ox, oy = max(0, rect[0]), max(0, rect[1])
                region = screen[oy:rect[1] + 140, ox:rect[2]]
            best = (0.0, None, None)
            for scale in (0.75, 0.9, 1.0, 1.15, 1.3):
                resized = cv2.resize(
                    template, None, fx=scale, fy=scale,
                    interpolation=cv2.INTER_AREA)
                if resized.shape[0] > region.shape[0] or \
                        resized.shape[1] > region.shape[1]:
                    continue
                result = cv2.matchTemplate(region, resized,
                                           cv2.TM_CCOEFF_NORMED)
                _min, peak, _minloc, loc = cv2.minMaxLoc(result)
                if peak > best[0]:
                    best = (peak, loc, resized.shape)
            if best[0] >= 0.82 and best[1] is not None:
                cx = ox + best[1][0] + best[2][1] // 2
                cy = oy + best[1][1] + best[2][0] // 2
                _click_visible(gui, cx, cy)
                if steps is not None:
                    _log_step(steps, "Tasveer se %s mil gaya, exact "
                                     "jagah click kar diya." % label)
                return True
    except Exception as exc:
        _visual_log("Template matching nahi chala: %s" % exc)
    if hasattr(gui, "locateCenterOnScreen"):
        try:
            region = None
            if rect:
                region = (rect[0], rect[1], rect[2] - rect[0], 140)
            try:
                pos = gui.locateCenterOnScreen(
                    image_path, confidence=0.8, region=region)
            except Exception:
                pos = gui.locateCenterOnScreen(image_path)
        except Exception:
            pos = None
        if pos:
            _click_visible(gui, pos[0], pos[1])
            if steps is not None:
                _log_step(steps, "Tasveer se %s mil gaya, click kar "
                                 "diya." % label)
            return True
    return False


def _screenshot_on_failure(gui, steps):
    try:
        path = os.path.join(os.path.dirname(_visual_log_path()) or ".",
                            "visual-fail.png")
        gui.screenshot(path)
        _visual_log("Fail wali screen ki tasveer: " + path)
        return path
    except Exception:
        return ""


def _ocr_screen_text(gui):
    """Screen par likha parhne ki koshish (optional).

    Eyes verify bhi yehi istemal karta hai; OCR na ho to khaali
    jawab ata hai aur kaam rukta nahi.
    """
    injected = getattr(gui, "ocr_text", None)
    if injected is not None:
        try:
            if isinstance(injected, list):
                return str(injected.pop(0)) if injected else ""
            return str(injected() if callable(injected)
                       else injected or "")
        except Exception:
            return ""
    data = _ocr_data(gui) if getattr(gui, "ocr_data", None) \
        is not None else None
    if data:
        return " ".join(str(w) for w in data.get("text", []))[:500]
    try:
        import pytesseract  # optional
        shot = gui.screenshot()
        return (pytesseract.image_to_string(shot) or "")[:500]
    except Exception:
        return ""


def _ocr_exact_chat_click(gui, contact, rect, sidebar):
    """Search natayej mein bilkul wahi naam parh kar usi par click.

    Down+Enter pehli chat khol deta tha — ek naam ki kai chats ya
    group upar ho to message ghalat jagah type hota tha. OCR mile
    to sidebar mein exact naam wali line click hoti hai; na mile
    to False (purana keyboard rasta chalega).
    """
    data = _ocr_data(gui)
    if not data:
        return False
    left, top, right, bottom = rect
    wanted = re.sub(r"\s+", " ", str(contact).strip().lower())
    lines = {}
    for i, word in enumerate(data.get("text", [])):
        if not str(word).strip():
            continue
        key = (data["block_num"][i], data["par_num"][i],
               data["line_num"][i])
        lines.setdefault(key, []).append(i)
    for idxs in lines.values():
        text = " ".join(str(data["text"][i]) for i in idxs)
        if re.sub(r"\s+", " ", text.strip().lower()) != wanted:
            continue
        x = min(data["left"][i] for i in idxs)
        y = min(data["top"][i] for i in idxs)
        h = max(data["height"][i] for i in idxs)
        # Sirf sidebar wali chat list, upar search khana nahi
        if left <= x <= left + sidebar and y > top + 140:
            w = max(data["left"][i] + data["width"][i]
                    for i in idxs) - x
            _click_visible(gui, x + w // 2, y + h // 2)
            return True
    return False


# -------------------------------------- ARONIC Eyes (har jagah dekh kar)
# WhatsApp wala dekh-kar-click ab aam hai: koi bhi app ya site ho,
# pehle UIA tree mein naam/type se asal hisa, phir screenshot OCR se
# likha hua lafz, phir icon ki tasveer (template), aur click hamesha
# exact center par. Click ke baad screen dobara parh kar verify hota
# hai; verify saaf fail ho to doosra candidate try hota hai. Kuch na
# mile to False — purana coordinate rasta caller ke paas rehta hai.
_EYES_SYNONYMS = {
    "search": ("search", "find", "search youtube", "search facebook",
               "search instagram", "search mail", "search settings",
               "find a setting", "تلاش", "تلاش کریں"),
    "message": ("type a message", "message", "write a message",
                "پیغام لکھیں"),
    "send": ("send", "بھیجیں"),
    "play": ("play", "play video", "چلائیں"),
    "pause": ("pause", "روکیں"),
    "login": ("log in", "login", "sign in", "لاگ ان"),
    "home": ("home", "ہوم"),
    "profile": ("profile", "your profile", "account"),
    "settings": ("settings", "setting", "ترتیبات"),
    "wifi": ("wi-fi", "wifi", "wi fi", "wireless"),
    "bluetooth": ("bluetooth",),
    "next": ("next", "continue", "اگلا"),
    "back": ("back", "previous", "واپس"),
    "close": ("close", "dismiss", "بند کریں"),
    "menu": ("menu", "more options", "more"),
    "notifications": ("notifications", "notification"),
    "friends": ("friends", "friend requests"),
    "watch": ("watch", "videos"),
    "reels": ("reels",),
    "subscribe": ("subscribe",),
    "like": ("like", "پسند"),
    "comment": ("comment", "write a comment", "تبصرہ"),
    "share": ("share", "شیئر"),
    "download": ("download", "save"),
    "open": ("open", "کھولیں"),
    "new": ("new", "create", "create post", "what's on your mind",
            "whats on your mind"),
    "text": ("text editor", "document", "edit", "write here",
             "type here"),
}
_EYES_CLICKABLE = ("button", "edit", "link", "listitem", "dataitem",
                   "treeitem", "tabitem", "menuitem", "checkbox",
                   "radiobutton", "combobox", "document", "text",
                   "image", "hyperlink")


def _eyes_descriptions(description):
    """Ek description ya list ko naam ke variants mein badlo."""
    if isinstance(description, (list, tuple)):
        raw = [str(x) for x in description if str(x).strip()]
    else:
        raw = [str(description or "")]
    out = []
    for item in raw:
        key = _norm_uia_text(item)
        variants = [item] + list(_EYES_SYNONYMS.get(key, ()))
        for variant in variants:
            if _norm_uia_text(variant) not in \
                    [_norm_uia_text(x) for x in out]:
                out.append(variant)
    return out


def _eyes_text_score(text, descriptions):
    """Naam kitna pakka match hai; -1 = bilkul nahi.

    Exact sab se upar, phir pura jumla andar, phir alfaaz ka
    overlap — lekin ek lafz walay naam par sirf exact/word-boundary
    match, taake "Ali" ke liye "Alina" aur "play" ke liye "display"
    kabhi click na ho.
    """
    name = _norm_uia_text(text)
    if not name:
        return -1
    best = -1
    for wanted_raw in descriptions:
        wanted = _norm_uia_text(wanted_raw)
        if not wanted:
            continue
        if name == wanted:
            best = max(best, 100)
        elif re.match(re.escape(wanted) + r"\s*[,|:\-–—]", name):
            best = max(best, 92)
        elif len(wanted.split()) > 1 and wanted in name:
            best = max(best, 84)
        elif re.search(r"(?<![a-z0-9])" + re.escape(wanted) +
                       r"(?![a-z0-9])", name):
            best = max(best, 78)
        else:
            want_tokens = set(re.findall(r"[a-z0-9]+", wanted))
            name_tokens = set(re.findall(r"[a-z0-9]+", name))
            if len(want_tokens) >= 2 and name_tokens:
                overlap = len(want_tokens & name_tokens) / \
                    len(want_tokens)
                if overlap >= 0.6:
                    best = max(best, int(45 + overlap * 35))
    return best


def _eyes_inside(er, rect):
    if er is None:
        return False
    if not rect:
        return True
    return (rect[0] - 4 <= er[0] and er[2] <= rect[2] + 4
            and rect[1] - 4 <= er[1] and er[3] <= rect[3] + 4)


def _eyes_uia_candidates(window, gui, descriptions, rect=None):
    root = _uia_root(window, gui)
    if root is None:
        return []
    out = []
    for element in _uia_walk(root):
        info = _uia_info(element)
        er = info["rect"]
        if not _eyes_inside(er, rect):
            continue
        enabled = _uia_attr(element, "IsEnabled", "is_enabled",
                            "enabled")
        if enabled is False:
            continue
        ctype = info["type"]
        if rect and ctype in ("window", "pane", "group", ""):
            # Poori window jitna bara hisa button nahi hota
            if er[2] - er[0] > (rect[2] - rect[0]) * 0.92 and \
                    er[3] - er[1] > (rect[3] - rect[1]) * 0.6:
                continue
        value = str(_uia_attr(element, "Value", "value",
                              "HelpText", "help_text") or "")
        score = max(_eyes_text_score(info["name"], descriptions),
                    _eyes_text_score(info["automation_id"],
                                     descriptions),
                    _eyes_text_score(value, descriptions))
        if score < 55:
            continue
        if ctype in _EYES_CLICKABLE:
            score += 12
        elif ctype in ("window", "pane", "group"):
            score -= 20
        # Chhota, saaf hisa baray container se behtar hai
        if rect and er[2] - er[0] > (rect[2] - rect[0]) * 0.8:
            score -= 10
        out.append({"source": "uia", "name": info["name"],
                    "type": ctype, "rect": er, "element": element,
                    "score": score,
                    "center": ((er[0] + er[2]) // 2,
                               (er[1] + er[3]) // 2)})
    return out


def _eyes_ocr_candidates(gui, descriptions, rect=None):
    data = _ocr_data(gui)
    if not data or not data.get("text"):
        return []
    lines = {}
    for i, word in enumerate(data.get("text", [])):
        if not str(word).strip():
            continue
        try:
            key = (data["block_num"][i], data["par_num"][i],
                   data["line_num"][i])
        except Exception:
            key = (1, 1, i + 1)
        lines.setdefault(key, []).append(i)
    out = []
    groups = list(lines.values())
    # Ek lafz wala button line ke andar bhi ho sakta hai
    groups += [[i] for i, w in enumerate(data.get("text", []))
               if str(w).strip()]
    seen = set()
    for idxs in groups:
        try:
            text = " ".join(str(data["text"][i]) for i in idxs)
            x = min(int(data["left"][i]) for i in idxs)
            y = min(int(data["top"][i]) for i in idxs)
            r = max(int(data["left"][i]) + int(data["width"][i])
                    for i in idxs)
            b = max(int(data["top"][i]) + int(data["height"][i])
                    for i in idxs)
        except Exception:
            continue
        er = (x, y, r, b)
        if er in seen or not _eyes_inside(er, rect):
            continue
        seen.add(er)
        score = _eyes_text_score(text, descriptions)
        if score < 55:
            continue
        out.append({"source": "ocr", "name": text, "type": "text",
                    "rect": er, "element": None,
                    "score": score - 4,  # UIA zyada pakka hota hai
                    "center": ((x + r) // 2, (y + b) // 2)})
    return out


def _template_find(gui, image_path, rect=None):
    """Icon tasveer ka exact center dhoondo (click kiye baghair)."""
    if not image_path or not os.path.isfile(image_path):
        # Test wala nakli gui tasveer ka naam de sakta hai
        if not hasattr(gui, "locateCenterOnScreen"):
            return None
    try:
        import cv2
        import numpy as np
        shot = gui.screenshot()
        screen = cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2GRAY)
        template = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
        if template is not None and screen.size:
            ox = oy = 0
            region = screen
            if rect:
                ox, oy = max(0, rect[0]), max(0, rect[1])
                region = screen[oy:rect[3], ox:rect[2]]
            best = (0.0, None, None)
            for scale in (0.75, 0.9, 1.0, 1.15, 1.3):
                resized = cv2.resize(
                    template, None, fx=scale, fy=scale,
                    interpolation=cv2.INTER_AREA)
                if resized.shape[0] > region.shape[0] or \
                        resized.shape[1] > region.shape[1]:
                    continue
                result = cv2.matchTemplate(region, resized,
                                           cv2.TM_CCOEFF_NORMED)
                _min, peak, _minloc, loc = cv2.minMaxLoc(result)
                if peak > best[0]:
                    best = (peak, loc, resized.shape)
            if best[0] >= 0.82 and best[1] is not None:
                cx = ox + best[1][0] + best[2][1] // 2
                cy = oy + best[1][1] + best[2][0] // 2
                w, h = best[2][1], best[2][0]
                return {"source": "template", "name": image_path,
                        "type": "image",
                        "rect": (cx - w // 2, cy - h // 2,
                                 cx + w // 2, cy + h // 2),
                        "element": None, "score": 94,
                        "center": (cx, cy)}
    except Exception as exc:
        _visual_log("Eyes template nahi chala: %s" % exc)
    if hasattr(gui, "locateCenterOnScreen"):
        try:
            region = None
            if rect:
                region = (rect[0], rect[1], rect[2] - rect[0],
                          rect[3] - rect[1])
            try:
                pos = gui.locateCenterOnScreen(
                    image_path, confidence=0.8, region=region)
            except Exception:
                pos = gui.locateCenterOnScreen(image_path)
        except Exception:
            pos = None
        if pos:
            cx, cy = int(pos[0]), int(pos[1])
            return {"source": "template", "name": image_path,
                    "type": "image",
                    "rect": (cx - 20, cy - 20, cx + 20, cy + 20),
                    "element": None, "score": 90,
                    "center": (cx, cy)}
    return None


def _eyes_template_candidates(gui, descriptions, rect=None,
                              template=None):
    paths = []
    if template:
        paths.append(template)
    for desc in descriptions:
        slug = re.sub(r"[^a-z0-9]+", "-",
                      _norm_uia_text(desc)).strip("-")
        if slug:
            paths.append(os.path.join(HERE, "docs", "icons",
                                      slug + ".png"))
            paths.append(os.path.join(HERE, "docs", slug + ".png"))
    out, seen = [], set()
    for path in paths:
        if path in seen:
            continue
        seen.add(path)
        found = _template_find(gui, path, rect=rect)
        if found:
            out.append(found)
    return out


def _eyes_candidates(window, gui, description, rect=None,
                     template=None):
    """Saaray pakkay candidate, behtreen pehle (UIA > OCR > tasveer)."""
    descriptions = _eyes_descriptions(description)
    found = []
    found += _eyes_uia_candidates(window, gui, descriptions, rect)
    found += _eyes_ocr_candidates(gui, descriptions, rect)
    found += _eyes_template_candidates(gui, descriptions, rect,
                                       template)
    found.sort(key=lambda c: -c["score"])
    # Ek hi jagah do raston se aye to ek hi rakho
    out, centers = [], []
    for cand in found:
        cx, cy = cand["center"]
        if any(abs(cx - x) <= 12 and abs(cy - y) <= 12
               for x, y in centers):
            continue
        centers.append((cx, cy))
        out.append(cand)
    for cand in out[:3]:
        _visual_log("Eyes candidate: %s name=%r rect=%s score=%s"
                    % (cand["source"], cand["name"], cand["rect"],
                       cand["score"]))
    return out


def _eyes_find(window, gui, description, rect=None, template=None):
    candidates = _eyes_candidates(window, gui, description, rect,
                                  template)
    return candidates[0] if candidates else None


def _eyes_verify(gui, verify_text="", before=""):
    """Click ke baad screen parh kar check: True/False/None.

    None = pata nahi chal saka (OCR nahi hai) — is par dobara
    click nahi hota, warna sahi click bhi ulta par sakta hai.
    False sirf tab jab screen parha gaya aur matlooba lafz nahi mila.
    """
    checker = getattr(gui, "eyes_verify", None)
    if callable(checker):
        try:
            result = checker(verify_text)
            return None if result is None else bool(result)
        except Exception:
            return None
    if not verify_text:
        return None
    after = _ocr_screen_text(gui)
    if not after.strip():
        return None
    return _norm_uia_text(verify_text) in _norm_uia_text(after)


def _eyes_click(window, gui, description, steps, label=None,
                rect=None, verify_text="", sleeper=None,
                template=None, retries=2):
    """ARONIC Eyes: dekh kar exact jagah click, verify, retry.

    True = click ho gaya. Kuch pakka na mile to False aur caller
    purana coordinate rasta chala sakta hai.
    """
    import time
    sleeper = sleeper or time.sleep
    label = label or (description if isinstance(description, str)
                      else description[0])
    candidates = _eyes_candidates(window, gui, description, rect,
                                  template)
    if not candidates:
        _visual_log("Eyes ko %r nahi mila." % (label,))
        return False
    _log_step(steps, "Dekh kar click kar raha hon: %s." % label)
    before = _ocr_screen_text(gui) if verify_text else ""
    for attempt, cand in enumerate(candidates[:max(1, retries + 1)]):
        element = cand.get("element")
        if element is not None:
            for method in ("SetFocus", "set_focus"):
                fn = getattr(element, method, None)
                if callable(fn):
                    try:
                        fn()
                    except Exception:
                        pass
                    break
        cx, cy = cand["center"]
        _click_visible(gui, cx, cy)
        sleeper(0.45)
        verdict = _eyes_verify(gui, verify_text, before)
        if verdict is False and attempt < len(candidates) - 1 \
                and attempt < retries:
            _log_step(steps, "Dekh kar check kiya, %s wahan nahi "
                             "khula — doosri jagah try kar raha hon."
                      % label)
            continue
        if verdict is True:
            _log_step(steps, "Dekh kar %s par exact jagah click kar "
                             "diya, screen par confirm bhi ho gaya."
                      % label)
        else:
            _log_step(steps, "Dekh kar %s par exact jagah click kar "
                             "diya." % label)
        return True
    return False


def _eyes_focus_and_type(window, gui, description, text, sleeper,
                         steps, label="search", rect=None):
    """Eyes se khana dhoond kar click + type + parh kar verify."""
    if not _eyes_click(window, gui, description, steps,
                       label=label + " walay khanay", rect=rect,
                       sleeper=sleeper):
        return False
    sleeper(0.2)
    try:
        gui.hotkey("ctrl", "a")
        sleeper(0.06)
        gui.press("backspace")
        sleeper(0.08)
        _type_and_verify(gui, text, sleeper, steps,
                         what=label + " search")
        return True
    except VisualActionError:
        _visual_log("Eyes %s khana focus verify nahi hua." % label)
        return False


# ------------------------------------------------- window saamne lana
def _hwnd_rect(hwnd):
    """HWND ki asal jagah (left, top, right, bottom) ya None."""
    if not hwnd or platform.system() != "Windows":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        if ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return (rect.left, rect.top, rect.right, rect.bottom)
    except Exception:
        pass
    return None


def _window_hwnd(window):
    return getattr(window, "hwnd", None) or \
        getattr(window, "_hWnd", None)


def _window_rect(window):
    """Window ki asal jagah (left, top, right, bottom) ya None.

    Click screen ke hisaab se nahi, WINDOW ke hisaab se honay chahiye:
    window bari na ho, doosri jagah ho ya DPI scaling ho to puranay
    screen-coordinate click khaali jagah par lagte thay aur WhatsApp
    mein search/message kuch nahi hota tha.

    HWND pehle check hota hai: _CtypesWindow ke left/top/width
    properties khud yehi function bulati hain, pehle wo parhne se
    infinite recursion ho jata tha aur ctypes wala rasta (pygetwindow
    fail ho to) hamesha crash karta tha.
    """
    if window is None or window is False:
        return None
    rect = _hwnd_rect(_window_hwnd(window))
    if rect and rect[2] - rect[0] > 200:
        return rect
    # _CtypesWindow par left/top properties dobara yahin ayengi —
    # unke liye seedha HWND wala jawab hi hai, jo upar mil chuka
    if isinstance(window, _CtypesWindow):
        return rect
    left = getattr(window, "left", None)
    top = getattr(window, "top", None)
    width = getattr(window, "width", None)
    height = getattr(window, "height", None)
    if None not in (left, top, width, height) and width > 200:
        return (int(left), int(top), int(left + width),
                int(top + height))
    return rect


def _window_process(window):
    """Window kis program ki hai (WhatsApp.exe / chrome.exe) ya ''."""
    hwnd = _window_hwnd(window)
    if hwnd and platform.system() == "Windows":
        return _process_name_for_hwnd(hwnd).lower()
    return str(getattr(window, "process", "") or "").lower()


_BROWSER_PROCESSES = ("chrome.exe", "msedge.exe", "firefox.exe",
                      "brave.exe", "opera.exe")


def _window_score(title, process, parts):
    """Window kitni pakki match hai — zyada number, zyada pakki.

    Sirf title dekhna khatarnak tha: Chrome mein khuli "WhatsApp Web"
    wali tab ka title bhi whatsapp hai, aur wo desktop app se pehle
    mil jati thi — phir search/message browser mein type hota tha.
    Process naam asal app ko pehchanta hai, is liye wo sab se upar.
    """
    low = str(title or "").lower()
    proc = str(process or "").lower()
    if not low.strip() or "aronic" in low:
        return -1
    score = -1
    for part in parts:
        if not part:
            continue
        if proc and part.replace(" ", "") in proc.replace(" ", ""):
            score = max(score, 100)
        if low.strip() == part:
            score = max(score, 80)
        elif part in low:
            score = max(score, 40)
    if score < 0:
        return -1
    wants_browser = any("chrome" in part or "browser" in part
                        for part in parts)
    if proc in _BROWSER_PROCESSES and not wants_browser:
        score -= 50  # browser tab hai, desktop app nahi
    if wants_browser and proc and proc not in _BROWSER_PROCESSES:
        score -= 50  # title mein chrome hai par program aur hai
    return score


def _minimize_aronic(gui, sleeper, target_parts=()):
    """ARONIC AI ki apni window peeche karo taake click asal app par lage.

    Sirf asal ARONIC AI window: desktop app ka title "ARONIC AI" (purana "ARONIC AI" bhi),
    ya browser tab jiska title Aroni/ARONIC se shuru ho. Pehle title mein
    "aronic" anay wali KOI bhi window minimize ho jati thi — code
    editor mein khuli aronic.py ya folder wali window bhi. Aur jab
    Chrome hi saamne lana ho to Chrome window minimize nahi karni,
    warna wahi window peeche ja kar phir dhoondni parti thi.
    """
    wants_browser = any("chrome" in p or "browser" in p
                        for p in target_parts)
    try:
        windows = gui.getAllWindows() if hasattr(gui, "getAllWindows") \
            else []
        for window in windows or []:
            title = str(getattr(window, "title", "") or "")
            low = title.lower().strip()
            is_desktop = low in ("aroni ai", "aronic ai")
            is_browser_tab = low.startswith(("aroni", "aronic")) and \
                any(browser in low for browser in
                    ("google chrome", "microsoft edge", "firefox",
                     "brave", "opera"))
            if not (is_desktop or is_browser_tab):
                continue
            if is_browser_tab and not is_desktop and wants_browser:
                continue
            if hasattr(window, "minimize"):
                window.minimize()
            elif platform.system() == "Windows":
                import ctypes
                hwnd = _window_hwnd(window)
                if hwnd:
                    ctypes.windll.user32.ShowWindow(hwnd, 6)
            sleeper(0.15)
            _visual_log("ARONIC AI window peeche kar di.")
            return True
    except Exception as exc:
        _visual_log("ARONIC minimize fail: %s" % exc)
    return False


def _is_foreground(window):
    """Window asal mein saamne hai ya nahi (None = pata nahi)."""
    hwnd = _window_hwnd(window)
    if hwnd and platform.system() == "Windows":
        try:
            import ctypes
            return ctypes.windll.user32.GetForegroundWindow() == hwnd
        except Exception:
            return None
    active = getattr(window, "isActive", None)
    return bool(active) if isinstance(active, bool) else None


def _bring_window_front(title_parts, gui, sleeper, steps, wait_s=8,
                        required=False):
    """App ki window dhoondo, saamne lao, bari (maximize) karo.

    Window wapis milti hai (rect ke liye) ya False. Title se na mile
    to process naam se bhi dhoondta hai (WhatsApp ki window ka title
    kabhi chat wala naam ho jata hai).

    required=True ho (WhatsApp/Chrome/Settings) aur window na mile
    ya saamne na aye to VisualActionError — pehle Alt+Tab daba kar
    kisi bhi window ko saamne la kar usi mein type/click kar diya
    jata tha, jo ghalat app mein message likh sakta tha.
    """
    parts = [p.lower() for p in title_parts if p]
    _minimize_aronic(gui, sleeper, parts)
    for _attempt in range(max(1, int(wait_s / 0.35))):
        window = _find_window(parts, gui)
        if window is not None:
            try:
                if getattr(window, "isMinimized", False):
                    window.restore()
                    sleeper(0.15)
                window.activate()
                sleeper(0.2)
                try:
                    window.maximize()
                except Exception:
                    pass
                sleeper(0.2)
                if _is_foreground(window) is False:
                    # Saamne nahi ayi — ctypes se zor laga kar dekho,
                    # phir bhi na aye to agli koshish, type nahi
                    win = _find_window_ctypes(parts) \
                        if platform.system() == "Windows" else None
                    if win is not None:
                        win.restore(); win.activate(); win.maximize()
                        sleeper(0.2)
                        window = win
                    if _is_foreground(window) is False:
                        _visual_log("Window saamne nahi ayi: %r" %
                                    getattr(window, "title", ""))
                        sleeper(0.35)
                        continue
                rect = _window_rect(window)
                _log_step(steps, "Window saamne la kar bari kar di.")
                _visual_log("Window: %r rect=%s" % (
                    getattr(window, "title", ""), rect))
                return window
            except Exception as exc:
                _visual_log("Window activate fail: %s" % exc)
                if platform.system() == "Windows":
                    win = _find_window_ctypes(parts)
                    if win is not None:
                        try:
                            win.restore(); win.activate(); win.maximize()
                            sleeper(0.2)
                            if _is_foreground(win) is not False:
                                _log_step(steps, "Window saamne la kar "
                                                 "bari kar di.")
                                return win
                        except Exception:
                            pass
        sleeper(0.35)
    if required:
        _screenshot_on_failure(gui, steps)
        raise VisualActionError(
            "Malik, %s wali window saamne nahi ayi, is liye main ne "
            "kahin type ya click nahi kiya — ghalat app mein likhne "
            "se behtar ruk gaya. App khol kar saamne lao, phir "
            "dobara bolo. Tafseel visual.log mein hai."
            % (title_parts[0] if title_parts else "app"), steps)
    _log_step(steps, "Window ka naam nahi mila — jaisi hai waisi "
                     "koshish kar raha hon.")
    return False


def _find_window(parts, gui):
    """Sab se pakki match wali window (process + title), ARONIC kabhi nahi."""
    try:
        windows = []
        if hasattr(gui, "getAllWindows"):
            windows = gui.getAllWindows() or []
        elif hasattr(gui, "getWindowsWithTitle"):
            for part in parts:
                windows += gui.getWindowsWithTitle(part) or []
        best, best_score = None, -1
        for window in windows:
            title = str(getattr(window, "title", "") or "")
            score = _window_score(title, _window_process(window), parts)
            if score > best_score:
                best, best_score = window, score
        if best is not None:
            return best
    except Exception as exc:
        _visual_log("Window list fail: %s" % exc)
    if platform.system() == "Windows":
        return _find_window_ctypes(parts)
    return None


class _CtypesWindow:
    """ctypes se mili window — pygetwindow jaisa chhota sa wrapper."""

    def __init__(self, hwnd):
        self.hwnd = hwnd
        self.title = ""
        self.isMinimized = False

    @property
    def isActive(self):
        import ctypes
        return ctypes.windll.user32.GetForegroundWindow() == self.hwnd

    @property
    def left(self):
        rect = _hwnd_rect(self.hwnd)
        return rect[0] if rect else 0

    @property
    def top(self):
        rect = _hwnd_rect(self.hwnd)
        return rect[1] if rect else 0

    @property
    def width(self):
        rect = _hwnd_rect(self.hwnd)
        return rect[2] - rect[0] if rect else 0

    @property
    def height(self):
        rect = _hwnd_rect(self.hwnd)
        return rect[3] - rect[1] if rect else 0

    def restore(self):
        import ctypes
        ctypes.windll.user32.ShowWindow(self.hwnd, 9)  # SW_RESTORE

    def minimize(self):
        import ctypes
        ctypes.windll.user32.ShowWindow(self.hwnd, 6)  # SW_MINIMIZE

    def activate(self):
        import ctypes
        user32 = ctypes.windll.user32
        # Windows foreground rokta hai — Alt trick + thread attach
        try:
            fg = user32.GetForegroundWindow()
            cur = user32.GetWindowThreadProcessId(fg, None)
            mine = ctypes.windll.kernel32.GetCurrentThreadId()
            if cur and cur != mine:
                user32.AttachThreadInput(mine, cur, True)
                try:
                    user32.SetForegroundWindow(self.hwnd)
                finally:
                    user32.AttachThreadInput(mine, cur, False)
        except Exception:
            pass
        user32.keybd_event(0x12, 0, 0, 0)       # Alt down
        user32.SetForegroundWindow(self.hwnd)
        user32.BringWindowToTop(self.hwnd)
        user32.keybd_event(0x12, 0, 2, 0)       # Alt up

    def maximize(self):
        import ctypes
        ctypes.windll.user32.ShowWindow(self.hwnd, 3)  # SW_MAXIMIZE


def _process_name_for_hwnd(hwnd):
    """Window kis program ki hai (masalan WhatsApp.exe) ya ''."""
    try:
        import ctypes
        from ctypes import wintypes
        pid = wintypes.DWORD(0)
        ctypes.windll.user32.GetWindowThreadProcessId(
            hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        handle = ctypes.windll.kernel32.OpenProcess(
            0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if ctypes.windll.kernel32.QueryFullProcessImageNameW(
                    handle, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value)
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    except Exception:
        pass
    return ""


def _find_window_ctypes(parts):
    """Title YA process naam se sab se pakki window.

    Pehle jo window pehle milti thi wahi le li jati thi — Chrome ki
    WhatsApp Web tab desktop WhatsApp se pehle aa sakti thi. Ab sab
    dekh kar process naam wali asal app ko tarjeeh milti hai.
    """
    try:
        import ctypes
        from ctypes import wintypes
        found = []
        user32 = ctypes.windll.user32

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _enum(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            title = ""
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value or ""
            proc = _process_name_for_hwnd(hwnd)
            score = _window_score(title or proc, proc, parts)
            if score >= 0:
                win = _CtypesWindow(hwnd)
                win.title = title or proc
                win.isMinimized = bool(user32.IsIconic(hwnd))
                found.append((score, win))
            return True

        user32.EnumWindows(_enum, 0)
        if not found:
            return None
        found.sort(key=lambda item: item[0], reverse=True)
        return found[0][1]
    except Exception as exc:
        _visual_log("ctypes window dhoondna fail: %s" % exc)
        return None


def _require_gui(gui):
    """Visual kaam se pehle mouse/keyboard wala hissa check karo —
    app khol kar phir khamosh fail honay se behtar pehle bata do."""
    if gui is not None:
        return gui
    try:
        return _pyautogui()
    except Exception:
        raise VisualActionError(
            "Malik, screen par kaam karne wala hissa (pyautogui) is "
            "app mein nahi mila, is liye main sirf app khol sakta "
            "hon, search/type nahi. BUILD-APP.bat dobara chala kar "
            "nayi app banao, phir ye kaam hoga.")


def _speak_on_call(script):
    """Script Asad awaz mein speaker se chalao.

    Sachi baat: doosri taraf wala tabhi sunega jab mic speaker ki
    awaz pakray, ya VB-CABLE jaisi virtual cable lagi ho (README
    mein tareeqa hai). Baghair cable ke awaz halki/goonj wali hogi.
    """
    audio = synthesize(script, DEFAULT_VOICE)
    fd, path = tempfile.mkstemp(suffix=".mp3")
    with os.fdopen(fd, "wb") as f:
        f.write(audio)
    if platform.system() == "Windows":
        os.startfile(path)  # noqa: S606 - apni banayi file
    else:
        subprocess.Popen(["ffplay", "-nodisp", "-autoexit", path])
    return path



# ------------------------------------------- desktop apps (visual kaam)
# Malik chahta hai kaam laptop ki asal apps ke andar saamne ho: app
# khule, naam search ho, message aankhon ke saamne type ho. Sirf wohi
# app khulti hai jo laptop par asal mein installed mili (Start Menu /
# Desktop shortcuts / Windows AppsFolder) — arbitrary command kabhi
# nahi, aur khatarnak system tools block hain.
BLOCKED_APP_WORDS = {
    "cmd", "command prompt", "powershell", "windows powershell",
    "terminal", "regedit", "registry editor", "uninstall", "setup",
    "installer", "disk management", "device manager", "services",
    "task scheduler", "group policy", "credential manager",
    "windows security", "control panel", "run", "msconfig",
}
_apps_cache = {"at": 0, "apps": []}


def _norm_app_name(name):
    return re.sub(r"\s+", " ",
                  re.sub(r"[^a-z0-9 ]", " ", str(name or "").lower())).strip()


def _start_menu_roots():
    roots = []
    appdata = os.environ.get("APPDATA")
    programdata = os.environ.get("ProgramData")
    if appdata:
        roots.append(os.path.join(
            appdata, "Microsoft", "Windows", "Start Menu", "Programs"))
    if programdata:
        roots.append(os.path.join(
            programdata, "Microsoft", "Windows", "Start Menu", "Programs"))
    roots.append(os.path.join(os.path.expanduser("~"), "Desktop"))
    return roots


def _windows_start_apps():
    """Windows AppsFolder wali apps (Store apps bhi, WhatsApp samait)."""
    if platform.system() != "Windows":
        return []
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-StartApps | ConvertTo-Json -Compress"],
            capture_output=True, text=True, timeout=4)
        data = json.loads(out.stdout or "[]")
        if isinstance(data, dict):
            data = [data]
        return [{"name": str(a.get("Name") or ""),
                 "appid": str(a.get("AppID") or ""), "kind": "appid"}
                for a in data if a.get("Name") and a.get("AppID")]
    except Exception:
        return []


# Bola hua naam -> asal app naam ke tukray. Roman Urdu / bigri awaz
# wali shaklein bhi: "watsap", "krom", "eksel" sab sahi app tak jayen.
APP_ALIASES = {
    "vs code": "visual studio code", "vscode": "visual studio code",
    "visual studio": "visual studio", "word": "microsoft word",
    "ms word": "microsoft word", "excel": "microsoft excel",
    "eksel": "microsoft excel", "powerpoint": "microsoft powerpoint",
    "power point": "microsoft powerpoint", "ppt": "microsoft powerpoint",
    "paorpoint": "microsoft powerpoint", "outlook": "microsoft outlook",
    "teams": "microsoft teams", "onenote": "microsoft onenote",
    "paint": "paint", "notepad": "notepad", "notpad": "notepad",
    "calculator": "calculator", "calc": "calculator",
    "kalkulator": "calculator", "file explorer": "file explorer",
    "explorer": "file explorer", "chrome": "google chrome",
    "krom": "google chrome", "google krom": "google chrome",
    "edge": "microsoft edge", "firefox": "firefox",
    "vlc": "vlc media player", "spotify": "spotify",
    "telegram": "telegram", "discord": "discord", "zoom": "zoom",
    "capcut": "capcut", "photoshop": "adobe photoshop",
    "premiere": "adobe premiere pro", "obs": "obs studio",
    "steam": "steam", "watsap": "whatsapp", "whats app": "whatsapp",
    "feisbuk": "facebook", "fb": "facebook", "insta": "instagram",
    "instagaram": "instagram", "ig": "instagram", "yt": "youtube",
    "yutube": "youtube", "tik tok": "tiktok",
    "snipping tool": "snipping tool", "task manager": "task manager",
    "settings": "settings", "camera": "camera", "photos": "photos",
    "store": "microsoft store", "microsoft store": "microsoft store",
    "terminal app": "windows terminal", "git bash": "git bash",
    "android studio": "android studio", "pycharm": "pycharm",
    "intellij": "intellij idea", "postman": "postman",
    "wireshark": "wireshark", "nmap": "nmap", "burp": "burp suite",
    "packet tracer": "cisco packet tracer",
    "cisco packet tracer": "cisco packet tracer",
}
# Installed na mile to browser mein ye site (sirf mashhoor sites).
SITE_FALLBACKS = {
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "tiktok": "https://www.tiktok.com",
    "youtube": "https://www.youtube.com",
    "whatsapp": "https://web.whatsapp.com/",
    "telegram": "https://web.telegram.org/",
    "discord": "https://discord.com/app",
    "spotify": "https://open.spotify.com",
    "gmail": "https://mail.google.com",
    "google drive": "https://drive.google.com",
    "github": "https://github.com",
    "linkedin": "https://www.linkedin.com",
    "twitter": "https://x.com", "x": "https://x.com",
}
_SKIP_EXE_WORDS = ("uninstall", "setup", "installer", "update",
                   "updater", "crash", "helper", "service", "daemon")


def _exe_from_icon(value):
    """Registry DisplayIcon/App Paths value se .exe path nikalo."""
    text = str(value or "").strip()
    m = re.search(r'"([^"]+?\.exe)"', text, re.I) or \
        re.search(r"([A-Za-z]:\\[^,]+?\.exe)", text, re.I) or \
        re.search(r"(/[^,]+?\.exe)", text, re.I)
    if m:
        return m.group(1)
    cleaned = re.sub(r",-?\d+$", "", text).strip().strip('"')
    if cleaned.lower().endswith(".exe"):
        return cleaned
    return ""


def _windows_registry_apps(reader=None):
    """Registry Uninstall + App Paths se installed apps.

    reader test ke liye: dicts ki list deta hai
    {name, icon|path|install_location}. Asal mein winreg parhta hai.
    Sirf wohi app jiska .exe asal mein maujood ho.
    """
    rows = []
    if reader is not None:
        rows = list(reader() or [])
    elif platform.system() == "Windows":
        try:
            import winreg
            hives = [(winreg.HKEY_LOCAL_MACHINE,
                      r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                     (winreg.HKEY_LOCAL_MACHINE,
                      r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                     (winreg.HKEY_CURRENT_USER,
                      r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")]
            for hive, sub in hives:
                try:
                    with winreg.OpenKey(hive, sub) as key:
                        for i in range(winreg.QueryInfoKey(key)[0]):
                            try:
                                with winreg.OpenKey(
                                        key, winreg.EnumKey(key, i)) as app_key:
                                    def val(n):
                                        try:
                                            return winreg.QueryValueEx(
                                                app_key, n)[0]
                                        except OSError:
                                            return ""
                                    if val("SystemComponent") == 1:
                                        continue
                                    rows.append({
                                        "name": val("DisplayName"),
                                        "icon": val("DisplayIcon"),
                                        "install_location":
                                            val("InstallLocation")})
                            except OSError:
                                continue
                except OSError:
                    continue
            for hive in (winreg.HKEY_LOCAL_MACHINE,
                         winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(
                            hive, "SOFTWARE\\Microsoft\\Windows\\"
                                  "CurrentVersion\\App Paths") as key:
                        for i in range(winreg.QueryInfoKey(key)[0]):
                            exe_name = winreg.EnumKey(key, i)
                            try:
                                with winreg.OpenKey(key, exe_name) as k:
                                    path = winreg.QueryValueEx(k, "")[0]
                            except OSError:
                                continue
                            rows.append({
                                "name": os.path.splitext(exe_name)[0],
                                "path": path})
                except OSError:
                    continue
        except Exception:
            return []
    apps = []
    for row in rows:
        name = str(row.get("name") or "").strip()
        path = _exe_from_icon(row.get("path") or row.get("icon"))
        if not path and row.get("install_location"):
            loc = str(row["install_location"]).strip().strip('"')
            if os.path.isdir(loc):
                for fn in sorted(os.listdir(loc)):
                    if fn.lower().endswith(".exe") and not any(
                            w in fn.lower() for w in _SKIP_EXE_WORDS):
                        path = os.path.join(loc, fn)
                        break
        if name and path and os.path.isfile(path):
            apps.append({"name": name, "kind": "exe", "path": path})
    return apps


def _common_path_apps(roots=None):
    """Program Files / LocalAppData Programs mein .exe apps (depth 2)."""
    if roots is None:
        if platform.system() != "Windows":
            return []
        roots = [os.environ.get("ProgramFiles"),
                 os.environ.get("ProgramFiles(x86)"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""),
                              "Programs") if os.environ.get(
                                  "LOCALAPPDATA") else None]
    apps = []
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            depth = os.path.relpath(dirpath, root).count(os.sep)
            if depth >= 2:
                dirnames[:] = []
            for fn in filenames:
                low = fn.lower()
                if not low.endswith(".exe") or any(
                        w in low for w in _SKIP_EXE_WORDS):
                    continue
                name = os.path.splitext(fn)[0]
                # Folder naam aksar asal app naam hota hai
                folder = os.path.basename(dirpath)
                label = folder if depth >= 1 and len(folder) > 2 else name
                apps.append({"name": label, "kind": "exe",
                             "path": os.path.join(dirpath, fn),
                             "exe": name})
    return apps


_KIND_ORDER = {"lnk": 0, "appid": 1, "exe": 2, "builtin": 3}


def scan_installed_apps(roots=None, use_cache=True, force_refresh=False,
                        registry_apps=None, common_apps=None,
                        start_apps=None):
    """Installed apps: Start Menu/Desktop .lnk + AppsFolder (UWP) +
    registry (Uninstall/App Paths) + common install folders.
    Cache 5 minute; force_refresh=True par dobara scan."""
    import time
    if roots is None and registry_apps is None and \
            common_apps is None and start_apps is None:
        if use_cache and not force_refresh and \
                time.time() - _apps_cache["at"] < 300 and \
                _apps_cache["apps"]:
            return list(_apps_cache["apps"])
    found = []
    for root in (roots if roots is not None else _start_menu_roots()):
        if not os.path.isdir(root):
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            for filename in filenames:
                if not filename.lower().endswith(".lnk"):
                    continue
                name = os.path.splitext(filename)[0]
                if _norm_app_name(name):
                    found.append({"name": name, "kind": "lnk",
                                  "path": os.path.join(dirpath, filename)})
    if roots is None or start_apps is not None:
        found += list(start_apps if start_apps is not None
                      else _windows_start_apps())
    if roots is None or registry_apps is not None:
        found += list(registry_apps if registry_apps is not None
                      else _windows_registry_apps())
    if roots is None or common_apps is not None:
        found += list(common_apps if common_apps is not None
                      else _common_path_apps())
    # Dedupe: ek naam ek app, shortcut/UWP ko .exe par tarjeeh
    best = {}
    for app in found:
        key = _norm_app_name(app.get("name"))
        if not key or key in BLOCKED_APP_WORDS:
            continue
        old = best.get(key)
        if old is None or _KIND_ORDER.get(app.get("kind"), 9) < \
                _KIND_ORDER.get(old.get("kind"), 9):
            best[key] = app
    apps = sorted(best.values(), key=lambda a: _norm_app_name(a["name"]))
    if roots is None and registry_apps is None and \
            common_apps is None and start_apps is None:
        _apps_cache.update(at=time.time(), apps=list(apps))
    return apps


def _app_match_score(wanted, key):
    """Bola naam vs installed naam score 0-100 (fuzzy + alias)."""
    if not wanted or not key:
        return 0
    if key == wanted:
        return 100
    alias = APP_ALIASES.get(wanted)
    if alias:
        if key == alias:
            return 97
        if key.startswith(alias) or alias in key:
            return 93
        if all(w in key.split() for w in alias.split()):
            return 90
    if key.startswith(wanted) or wanted.startswith(key):
        return 85
    if all(w in key.split() for w in wanted.split()):
        return 80
    if wanted in key:
        return 75
    # Awaz/phonetic + edit distance: bigra suna naam bhi mile
    wt, kt = wanted.split(), key.split()
    phon = sum(1 for w in wt if any(
        _phonetic_key(w) == _phonetic_key(k) for k in kt))
    if wt and phon == len(wt):
        return 68
    joined_w, joined_k = wanted.replace(" ", ""), key.replace(" ", "")
    dist = _edit_distance(joined_w, joined_k)
    longest = max(len(joined_w), len(joined_k), 1)
    ratio = 1 - dist / longest
    if ratio >= 0.72:
        return int(45 + ratio * 25)
    if phon:
        return 55
    return 0


def _ranked_app_candidates(name, apps=None):
    wanted = _norm_app_name(name)
    if not wanted or wanted in BLOCKED_APP_WORDS or \
            any(w in wanted.split() for w in ("uninstall", "setup")):
        return []
    scored = []
    for app in (apps if apps is not None else scan_installed_apps()):
        key = _norm_app_name(app.get("name"))
        if not key or key in BLOCKED_APP_WORDS:
            continue
        score = _app_match_score(wanted, key)
        exe = _norm_app_name(app.get("exe"))
        if exe:
            score = max(score, _app_match_score(wanted, exe) - 2)
        if score >= 55:
            # Merged zip mein shortcut/AppsFolder asal kaam karta tha.
            # Registry/common .exe qareebi score par usay hara kar
            # helper/updater khol sakta tha jo foran band ho jaye.
            kind_penalty = {"lnk": 0, "appid": 1, "exe": 8,
                            "builtin": 10}.get(app.get("kind"), 6)
            scored.append((score - kind_penalty, score, -len(key), app))
    scored.sort(key=lambda item: (item[0], item[1], item[2]),
                reverse=True)
    # Effective score wapis karo taake ambiguity bhi proven-kind
    # tartib se faisla kare, raw score se ulta nahi.
    return [(eff, app) for eff, _score, _neg, app in scored]


def find_installed_app(name, apps=None):
    """Naam se installed app dhoondo — list se bahir kuch nahi khulta."""
    ranked = _ranked_app_candidates(name, apps)
    return ranked[0][1] if ranked else None


def find_installed_app_candidates(name, apps=None, limit=5):
    """Milti julti apps — exact/clear match ho to sirf wahi, warna
    ranked list taake Malik se poochha ja sakay."""
    ranked = _ranked_app_candidates(name, apps)
    if not ranked:
        return []
    top_score, top = ranked[0]
    wanted = _norm_app_name(name)
    alias = APP_ALIASES.get(wanted)
    exact_exists = any(
        _norm_app_name(app.get("name")) in (wanted, alias)
        for _score, app in ranked)
    if top_score >= 95 or exact_exists:
        # Exact app maujood hai; proven shortcut pehle try hoga aur
        # window na aye to chain exact candidate tak khud jayegi,
        # Malik se ghair-zaroori sawal nahi.
        return [top]
    if len(ranked) == 1 or top_score - ranked[1][0] >= 12:
        return [top]
    return [app for _score, app in ranked[:limit]]


def app_not_found_message(name, apps=None):
    """Roman Urdu error + qareebi naam tajweez."""
    ranked = _ranked_app_candidates(name, apps)
    near = [app["name"] for _s, app in ranked[:3]]
    if not near:
        # Halka sa milta naam bhi tajweez karo
        wanted = _norm_app_name(name)
        pool = apps if apps is not None else scan_installed_apps()
        near = [a["name"] for a in pool
                if _app_match_score(wanted, _norm_app_name(a["name"])) >= 40
                ][:3]
    msg = ("Malik, “%s” naam ki app laptop par installed nahi mili."
           % _clean(name, 60))
    if near:
        msg += " Shayad ye wali hai: %s? Naam theek bol kar dobara kaho." \
            % ", ".join(near)
    else:
        msg += (" Pehle wo app install kar lo, ya naam waisa bolo jaisa "
                "Start Menu mein likha hai.")
    return msg


def _yt_text(node):
    if isinstance(node, dict):
        if node.get("simpleText"):
            return node["simpleText"]
        runs = node.get("runs") or []
        return "".join(r.get("text", "") for r in runs
                       if isinstance(r, dict))
    return ""


_yt_results_cache = {}


def _youtube_results(query, fetcher=None, limit=8):
    """Search natayej (id + asal title + channel) sahi jor ke saath.

    Pehle regex videoId ke baad 400 harf mein title dhoondta tha —
    asal page mein title aksar is se door hota hai, to id kisi aur
    video ke title se jur jata tha aur ghalat gana chal jata tha.
    Ab ytInitialData JSON parh kar har videoRenderer ka apna
    title/channel liya jata hai; JSON na mile to regex fallback.
    """
    url = ("https://www.youtube.com/results?search_query=" +
           urllib.parse.quote_plus(query))
    if fetcher is None:
        import time as _t
        hit = _yt_results_cache.get(query.lower())
        if hit and _t.time() - hit[0] < 600:
            return list(hit[1][:limit])
    try:
        if fetcher is not None:
            html = fetcher(url)
        else:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0",
                              "Accept-Language": "en-US,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=3) as res:
                html = res.read().decode("utf-8", "ignore")
    except Exception:
        return []
    results, seen = [], set()

    def add(video_id, title, channel=""):
        if video_id in seen or not str(title or "").strip():
            return
        seen.add(video_id)
        results.append({"id": video_id, "title": _clean(title, 120),
                        "channel": _clean(channel, 60)})

    m = re.search(r"var ytInitialData\s*=\s*(\{.+?\});</script>",
                  html, re.S)
    if m:
        try:
            data = json.loads(m.group(1))
        except Exception:
            data = None
        # Document order (DFS): pehle BFS tha, gehra pehla natija
        # baad wali shelf ke peeche chala jata tha aur bari list par
        # pop(0) sust bhi tha.
        stack = [data] if data else []
        while stack and len(results) < limit:
            node = stack.pop()
            if isinstance(node, dict):
                vr = node.get("videoRenderer")
                if isinstance(vr, dict) and vr.get("videoId"):
                    add(vr["videoId"], _yt_text(vr.get("title")),
                        _yt_text(vr.get("ownerText")) or
                        _yt_text(vr.get("longBylineText")))
                stack.extend(reversed(list(node.values())))
            elif isinstance(node, list):
                stack.extend(reversed(node))
    if not results:
        pattern = re.compile(
            r'"videoId":"([A-Za-z0-9_-]{11})".{0,2000}?'
            r'"title":\{(?:"runs":\[\{"text":"((?:[^"\\]|\\.)+)"'
            r'|"simpleText":"((?:[^"\\]|\\.)+)")', re.S)
        for video_id, t1, t2 in pattern.findall(html):
            title = t1 or t2
            try:
                title = json.loads('"%s"' % title)
            except Exception:
                pass
            add(video_id, title)
            if len(results) >= limit:
                break
    if fetcher is None and results:
        import time as _t
        _yt_results_cache[query.lower()] = (_t.time(), list(results))
    return results


_YT_STOP = {"gana", "song", "video", "ka", "ki", "ke", "par", "pe",
            "youtube", "chalao", "play", "sunao", "lagao", "mujhe",
            "mera", "meri", "wala", "wali", "official"}
_YT_PENALTY = ("shorts", "#shorts", "live", "cover", "remix",
               "slowed", "reverb", "8d", "karaoke", "instrumental",
               "lyrics", "reaction", "status", "ringtone", "mashup")


def _yt_tokens(text):
    return [w for w in re.findall(r"[a-z0-9]+", str(text).lower())
            if w not in _YT_STOP and len(w) > 1]



def _phonetic_key(word):
    """Awaz ki shakal: ahmed/ahmad, zainab/jainab ek hi key."""
    w = str(word or "").lower()
    for a, b in (("ph", "f"), ("q", "k"), ("c", "k"), ("x", "ks"),
                 ("v", "w"), ("z", "j")):
        w = w.replace(a, b)
    w = re.sub(r"[aeiou]+", "a", w)
    w = re.sub(r"(.)\1+", r"\1", w)
    return re.sub(r"h(?=[bcdfgjklmnpqrstw])", "", w)


def _edit_distance(a, b):
    dp = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, dp[0] = dp[0], i
        for j, cb in enumerate(b, 1):
            cur = dp[j]
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1,
                        prev + (0 if ca == cb else 1))
            prev = cur
    return dp[-1]


_MISHEARD_QUERY = {
    "atif islam": "atif aslam", "atif aslm": "atif aslam",
    "arjit sing": "arijit singh", "arijit sing": "arijit singh",
    "rahat fate ali": "rahat fateh ali khan",
    "nusrat fate ali": "nusrat fateh ali khan",
    "kok studio": "coke studio", "coke studo": "coke studio",
    "sidhu musa wala": "sidhu moose wala",
    "karan ojla": "karan aujla", "diljit dosanj": "diljit dosanjh",
    "shreya ghosal": "shreya ghoshal", "sonu negam": "sonu nigam",
    "jubin notiyal": "jubin nautiyal", "neha kakar": "neha kakkar",
}


def _correct_search_query(query):
    """Suni hui query ke mashhoor bigray naam theek karo."""
    q = " " + str(query or "").lower().strip() + " "
    for bad, good in _MISHEARD_QUERY.items():
        q = q.replace(" " + bad + " ", " " + good + " ")
        q = q.replace(" " + bad + " ", " " + good + " ")
    return re.sub(r"\s+", " ", q).strip()


def _youtube_rank(query, results):
    """Query se sab se milta julta gana pehle — pehla natija nahi.

    Ads/shorts/cover aksar pehle ate hain; title+channel ke alfaaz
    query se mila kar score banta hai, na-manga version (cover/live/
    slowed waghera) peeche jata hai.
    """
    query = _correct_search_query(query)
    qtokens = _yt_tokens(query)
    qphrase = " ".join(qtokens)
    qwords = set(re.findall(r"[a-z0-9]+", str(query).lower()))
    scored = []
    for i, r in enumerate(results):
        title = str(r.get("title", "")).lower()
        hay = title + " " + str(r.get("channel", "")).lower()
        # Poora lafz mila karo, tukra nahi: pehle "ali" Malik mein
        # aur "live" Alive/Discover(cover) mein mil jata tha, sahi
        # gana peeche aur ghalat gana aage aa jata tha.
        hay_words = re.findall(r"[a-z0-9]+", hay)
        hay_set = set(hay_words)
        title_set = set(re.findall(r"[a-z0-9]+", title))
        score = 0.0
        if qphrase and (" " + qphrase + " ") in \
                (" " + " ".join(hay_words) + " "):
            score += 10
        matched = 0.0
        for tok in qtokens:
            if tok in hay_set:
                score += 3
                matched += 1
            elif len(tok) >= 4 and any(
                    _phonetic_key(tok) == _phonetic_key(w) or
                    _edit_distance(tok, w) <= (2 if len(tok) >= 7 else 1)
                    for w in hay_set if len(w) >= 4):
                # Bigra suna lafz bhi sahi title se mil jaye:
                # "aslm" -> Aslam, "jainab" -> Zainab
                score += 2
                matched += 0.7
        if qtokens:
            score += 4.0 * matched / len(qtokens)
        for bad in _YT_PENALTY:
            bad_word = bad.lstrip("#")
            if bad_word in title_set and bad_word not in qwords:
                score -= 4
        if "official" in title_set:
            score += 1.5
        score -= i * 0.05  # barabar hon to pehla natija
        scored.append((score, r))
    scored.sort(key=lambda x: -x[0])
    return scored


def _youtube_best(query, results):
    """Saaf best match ho to (result, True), warna (best, False)."""
    if not results:
        return None, False
    ranked = _youtube_rank(query, results)
    best_score, best = ranked[0]
    second = ranked[1][0] if len(ranked) > 1 else -99
    qtokens = _yt_tokens(query)
    clear = bool(qtokens) and best_score >= 6 and \
        best_score - second >= 2
    return best, clear or len(results) == 1


def _launch_candidate(app, opener=None, runner=None):
    """Ek installed candidate ko merged-zip walay tareeqay se kholo."""
    kind = app.get("kind")
    if kind == "lnk":
        if opener is not None:
            opener(app["path"])
            return "shortcut-opener"
        if platform.system() == "Windows":
            os.startfile(app["path"])  # noqa: S606 - installed shortcut
            return "shortcut-startfile"
        _spawn_detached(["xdg-open", app["path"]], runner=runner)
        return "shortcut-xdg-open"
    if kind == "exe":
        _spawn_detached([app["path"]], runner=runner,
                        cwd=os.path.dirname(app["path"]))
        return "exe-detached-cwd"
    if kind == "builtin":
        cmd = _app_command(_norm_app_name(app["name"]))
        cwd = os.path.dirname(cmd[0]) if os.path.isabs(cmd[0]) else None
        _spawn_detached(cmd, runner=runner, cwd=cwd)
        return "builtin-detached"
    if kind == "protocol":
        opened = (opener or webbrowser.open)(app["url"])
        if opened is False:
            raise OSError("protocol handler ne %s nahi khola" % app["url"])
        return "protocol"
    # AppsFolder (Store/UWP app) — merged zip ka proven rasta.
    _spawn_detached(
        ["explorer.exe", "shell:AppsFolder\\" + app["appid"]],
        runner=runner)
    return "appsfolder-explorer"


def _candidate_key(app):
    return (app.get("kind"), app.get("path") or app.get("appid") or
            app.get("url") or _norm_app_name(app.get("name")))


def launch_installed_app(name, apps=None, opener=None, runner=None):
    """Installed app asal desktop par kholo. Mili hui app wapis karo."""
    app = find_installed_app(name, apps)
    if app is None:
        raise ValueError(app_not_found_message(name, apps))
    _launch_candidate(app, opener=opener, runner=runner)
    return app


def _launch_installed_verified(name, apps=None, opener=None, runner=None,
                               window_backend=None, sleeper=None,
                               launcher=None, extra_candidates=()):
    """Candidates tartib se try karo; window na aye to agli koshish.

    Pehle spawn kamyab samajh kar ruk jate thay, chahe app khamoshi
    se band ho gayi ho. Ab exact attempt/error diagnostic mein jata
    hai aur shortcut -> AppsFolder -> exe -> builtin/protocol chain
    verified window par hi rukti hai. Verify ka zariya na ho
    (verified None) to duplicate launch nahi karte.
    """
    attempts = []
    if launcher is not None:
        try:
            app = dict(launcher(name))
        except Exception as exc:
            attempts.append({"name": name, "kind": "launcher",
                             "method": "launcher", "verified": False,
                             "error": "%s: %s" % (type(exc).__name__, exc)})
            return None, False, attempts
        verified = _verify_launched_app(
            app.get("name") or name, window_backend, sleeper)
        attempts.append({"name": app.get("name") or name,
                         "kind": app.get("kind") or "launcher",
                         "method": "launcher", "verified": verified,
                         "error": "" if verified is not False else
                         "window confirm nahi hui"})
        return app, verified, attempts

    ranked = [app for _score, app in
              _ranked_app_candidates(name, apps)]
    candidates, seen = [], set()
    for app in ranked + list(extra_candidates):
        key = _candidate_key(app)
        if key not in seen:
            seen.add(key)
            candidates.append(app)
    if not candidates:
        raise ValueError(app_not_found_message(name, apps))
    last_app = None
    for index, app in enumerate(candidates[:6]):
        record = {"name": app.get("name") or name,
                  "kind": app.get("kind") or "unknown",
                  "target": app.get("path") or app.get("appid") or
                  app.get("url") or "", "method": "",
                  "verified": False, "error": ""}
        try:
            record["method"] = _launch_candidate(
                app, opener=opener, runner=runner)
        except Exception as exc:
            record["error"] = "%s: %s" % (type(exc).__name__, exc)
            attempts.append(record)
            continue
        last_app = app
        verified = _verify_launched_app(
            app.get("name") or name, window_backend, sleeper,
            attempts=8 if index == 0 else 5)
        record["verified"] = verified
        if verified is False:
            record["error"] = "spawn ho gaya lekin window confirm nahi hui"
        attempts.append(record)
        if verified is not False:
            return app, verified, attempts
    return last_app, False, attempts


def _type_visible(gui, text, interval=0.02):
    """Aankhon ke saamne ahista type karo taake Malik dekh sakay."""
    text = str(text or "")
    if not text:
        return
    if all(ord(ch) < 128 for ch in text):
        gui.typewrite(text, interval=interval)
    else:
        # Urdu script typewrite se nahi likhti — clipboard paste karo,
        # wo bhi na ho to harf harf koshish (verify baad mein hoga)
        import time
        if not _paste_visible(gui, text, time.sleep):
            for ch in text:
                gui.typewrite(ch, interval=interval)


def _visual_open_whatsapp(launcher=None, apps=None, opener=None,
                          runner=None, window_backend=None,
                          sleeper=None):
    """WhatsApp desktop candidates, phir protocol; verified result.

    Return app dict mein verified + launch_attempts lazmi hain taake
    caller jhooti kamyabi na bolay aur exact error diagnostic mein
    dikha sakay.
    """
    extra = []
    if platform.system() == "Windows":
        extra.append({"name": "WhatsApp", "kind": "protocol",
                      "url": "whatsapp://"})
    try:
        app, verified, attempts = _launch_installed_verified(
            "whatsapp", apps=apps, opener=opener, runner=runner,
            window_backend=window_backend, sleeper=sleeper,
            launcher=launcher, extra_candidates=extra)
    except ValueError:
        if not extra:
            raise
        app, verified, attempts = _launch_installed_verified(
            "whatsapp", apps=[], opener=opener, runner=runner,
            window_backend=window_backend, sleeper=sleeper,
            extra_candidates=extra)
    if app is None:
        app = {"name": "WhatsApp", "kind": "protocol"}
    app = dict(app)
    app["verified"] = verified
    app["launch_attempts"] = attempts
    return app


def _focus_search_and_type(gui, text, sleeper, steps, positions,
                           shortcuts=(), what="naam",
                           shortcuts_first=False):
    """Search khana kai tareeqon se focus karke naam type + verify.

    Har koshish: jagah click / shortcut, purana saaf, type, parh kar
    confirm. Jo tareeqa kaam kar jaye wahi ruk jata hai. Koi bhi na
    chale to saaf error — galat jagah type karke chup nahi rehta.
    """
    clicks = [("click %s" % (pos,), pos) for pos in positions]
    keys = [("shortcut %s" % "+".join(k), k) for k in shortcuts]
    attempts = keys + clicks if shortcuts_first else clicks + keys
    for label, target in attempts:
        try:
            gui.press("escape")
            sleeper(0.1)
            if isinstance(target, tuple) and len(target) == 2 and \
                    all(isinstance(v, (int, float)) for v in target):
                _click_visible(gui, target[0], target[1])
            else:
                gui.hotkey(*target)
            sleeper(0.2)
            gui.hotkey("ctrl", "a")
            sleeper(0.06)
            gui.press("backspace")
            sleeper(0.08)
            _type_and_verify(gui, text, sleeper, steps,
                             what="%s search" % what)
            _visual_log("Search focus ho gaya (%s)." % label)
            return True
        except VisualActionError:
            _visual_log("Search koshish fail (%s), agli try." % label)
            # Galat khane mein gaya ho to saaf kar do, nishan na rahe
            try:
                gui.hotkey("ctrl", "a")
                gui.press("backspace")
            except Exception:
                pass
            continue
    _screenshot_on_failure(gui, steps)
    raise VisualActionError(
        "Malik, search wala khana focus nahi ho saka, is liye %s "
        "type nahi kiya — galat jagah likhne se behtar ruk gaya. "
        "App saamne bari window mein kholo, phir dobara bolo. "
        "Tafseel visual.log mein hai." % what, steps)


def _whatsapp_layout(rect):
    """14-inch (1366x768 / 1920x1080 scaled) ke liye jagahen.

    Choti window mein sidebar tang hoti hai; click hamesha window
    rect ke andar aur sidebar/chat ki asal hadd ke hisaab se.
    Iconon ka faasla window ki chorai se nahi badalta — pehle bari
    window par call icon aur bayein mana jata tha, is liye 1920
    wali screen par click search/video par lag sakta tha. Ab har
    size par dayein kinare se wahi faasla hai jo asal header mein
    hai: menu, search, voice, video (dayein se bayein).
    """
    left, top, right, bottom = rect
    width, height = right - left, bottom - top
    narrow = width <= 1400
    sidebar = min(420, max(280, int(width * 0.31))) if width > 900 else width
    search_x = left + min(sidebar - 60, max(120, sidebar // 2))
    search = [(search_x, top + 92), (search_x, top + 118),
              (search_x, top + 78),
              (left + int(sidebar * 0.62), top + 104),
              (left + 150, top + 130)]
    chat_left = left + (sidebar if width > 900 else 0)
    msg_x = chat_left + int((right - chat_left) * 0.52)
    # Message khana neeche wali patti ke beech mein hai, uska center
    # bottom se takreeban 34px upar — pehle 52-60px upar click hota
    # tha jo chat walay hisse par lagta tha, khana focus hi nahi hota
    # tha aur message type nahi hota tha
    message = [(msg_x, bottom - 34),
               (chat_left + int((right-chat_left)*0.42), bottom - 40),
               (chat_left + int((right-chat_left)*0.65), bottom - 28)]
    call_y = top + 60
    voice = (right - 100, call_y)
    video = (right - 136, call_y)
    return {"narrow": narrow, "sidebar": sidebar, "search": search,
            "message": message, "voice": voice, "video": video}


def _clear_and_type(gui, text, sleeper, steps, what="naam"):
    gui.hotkey("ctrl", "a"); sleeper(0.06)
    gui.press("backspace"); sleeper(0.08)
    _type_and_verify(gui, text, sleeper, steps, what="%s search" % what)


def _whatsapp_header_matches(window, gui, contact, rect, sidebar):
    """Khuli chat ke upar wala naam wahi hai ya nahi.

    True = pakka wahi, False = header mein koi aur naam saaf
    dikha, None = parh hi nahi saka (UIA/OCR nahi). Ghalat chat
    mein message/call janay se rokne ke liye hai.
    """
    wanted = _norm_uia_text(contact)
    if not wanted:
        return None
    left, top, right, bottom = rect
    candidates = []
    root = _uia_root(window, gui)
    if root is not None:
        for element in _uia_walk(root):
            info = _uia_info(element)
            er = info["rect"]
            if er is None:
                continue
            cx = (er[0] + er[2]) // 2
            if cx <= left + sidebar or er[1] > top + 110:
                continue
            name = _norm_uia_text(
                re.split(r"[\n\r]", info["name"])[0])
            if name:
                candidates.append(name)
    data = _ocr_data(gui) if getattr(gui, "ocr_data", None) \
        is not None else None
    if data:
        lines = {}
        for i, word in enumerate(data.get("text", [])):
            if not str(word).strip():
                continue
            key = (data["block_num"][i], data["par_num"][i],
                   data["line_num"][i])
            lines.setdefault(key, []).append(i)
        for idxs in lines.values():
            x = min(data["left"][i] for i in idxs)
            y = min(data["top"][i] for i in idxs)
            if x > left + sidebar and y < top + 110:
                candidates.append(_norm_uia_text(" ".join(
                    str(data["text"][i]) for i in idxs)))
    if not candidates:
        return None
    for name in candidates:
        if name == wanted or name.startswith(wanted + " ") or \
                name.startswith(wanted + ","):
            return True
    ignore = ("online", "last seen", "typing", "search",
              "whatsapp", "click here", "tap here")
    plausible = [n for n in candidates
                 if 1 <= len(n.split()) <= 4
                 and not any(n.startswith(i) for i in ignore)]
    return False if plausible else None


def _visual_whatsapp_chat(contact, gui, sleeper, steps=None,
                          _retry=False):
    """Desktop app samne lao, naam search karke chat saamne kholo.

    Click window ke rect ke hisaab se hain (screen ke nahi) aur
    search pehle Ctrl+F se focus hota hai — layout/DPI badle tab bhi
    naam search khane mein hi jata hai, parh kar verify ke saath.
    """
    steps = steps if steps is not None else []
    window = _bring_window_front(["whatsapp"], gui, sleeper, steps,
                                 required=True)
    sleeper(0.9)  # app load / chat list anay do
    rect = _window_rect(window) or (0, 0) + gui.size()
    left, top, right, bottom = rect
    width, height = right - left, bottom - top
    _visual_log("WhatsApp rect=%s contact=%r" % (rect, contact))
    if contact:
        layout = _whatsapp_layout(rect)
        searched = False
        # 1) Dekh kar: UIA se asal search khana naam/type se
        if _uia_click(window, gui, "search", steps,
                      "search walay khanay", rect=rect):
            sleeper(0.25)
            try:
                _clear_and_type(gui, contact, sleeper, steps)
                searched = True
            except VisualActionError:
                _visual_log("UIA search khana focus verify nahi hua, "
                            "coordinate rasta try kar raha hon.")
        if not searched:
            _focus_search_and_type(
                gui, contact, sleeper, steps, layout["search"],
                shortcuts=[("ctrl", "n")], what="naam")
        sleeper(1.1)  # natayej anay do
        # 2) Dekh kar exact chat: UIA list item, phir OCR, aakhir
        # mein Down+Enter (pehli chat)
        if not _uia_click(window, gui, "chat", steps,
                          "%s wali chat" % contact, contact=contact,
                          rect=rect, sidebar=layout["sidebar"]):
            ocr = _ocr_screen_text(gui)
            if ocr:
                _visual_log("Screen par parha: " +
                            ocr.replace("\n", " ")[:200])
            if not _ocr_exact_chat_click(gui, contact, rect,
                                         layout["sidebar"]):
                gui.press("down")
                sleeper(0.4)
                gui.press("enter")
        sleeper(1.2)
        window = _bring_window_front(["whatsapp"], gui, sleeper,
                                     steps, wait_s=3,
                                     required=True) or window
        rect = _window_rect(window) or rect
        left, top = rect[0], rect[1]
        # Khuli chat wahi hai ya nahi, header parh kar confirm karo.
        # Ghalat chat ho to ek dafa dobara search karke kholo —
        # pehle baghair confirm message/call ghalat chat par jata tha
        header = _whatsapp_header_matches(
            window, gui, contact, rect, layout["sidebar"])
        if header is False and not _retry:
            _log_step(steps, "Khuli chat %s ki nahi lagi Malik, "
                             "dobara search karke khol raha hon."
                      % contact)
            try:
                gui.press("escape")
            except Exception:
                pass
            return _visual_whatsapp_chat(
                contact, gui, sleeper, steps, _retry=True)
        if header is False:
            _log_step(steps, "Chat ka naam screen se confirm nahi "
                             "ho saka Malik, screen dekh lo — "
                             "kaam aage barha raha hon.")
        _log_step(steps, "%s ki chat khol di hai." % contact)
    return width, height


def _visual_whatsapp_message_box(message, gui, sleeper, steps):
    """Message wala khana focus karke message type + verify karo."""
    window = _bring_window_front(["whatsapp"], gui, sleeper, steps,
                                 wait_s=4, required=True)
    rect = _window_rect(window) or (0, 0) + gui.size()
    left, top, right, bottom = rect
    width = right - left
    positions = _whatsapp_layout(rect)["message"]
    # Dekh kar pehle: UIA se asal message khana naam/type se
    info = _uia_find(window, gui, "message", rect=rect)
    if info is not None:
        er = info["rect"]
        positions = [((er[0] + er[2]) // 2, (er[1] + er[3]) // 2)] + positions
        _log_step(steps, "Dekh kar message wala khana mil gaya.")
    last_error = None
    for x, y in positions:
        try:
            _click_visible(gui, x, y)
            sleeper(0.5)
            existing = _field_text(gui, sleeper) or ""
            if existing.strip() == message.strip():
                _log_step(steps, "Message pehle se type hai.")
                return
            prefix = (existing + " ") if existing.strip() and \
                not existing.endswith((" ", "\n")) else existing
            _type_and_verify(gui, message, sleeper, steps,
                             what="message", existing=prefix)
            return
        except VisualActionError as exc:
            last_error = exc
            _visual_log("Message khana koshish fail (%s,%s)." % (x, y))
    # Aakhri koshish Eyes se: khana dekh kar focus + type + verify
    if _eyes_focus_and_type(
            window, gui,
            ["type a message", "message", "write a message"],
            message, sleeper, steps, label="message", rect=rect):
        return
    _screenshot_on_failure(gui, steps)
    raise VisualActionError(
        "Malik, chat khul gayi lekin message wala khana focus nahi "
        "ho saka, is liye message type nahi kiya. Chat par click "
        "karke dobara bolo.", steps) from last_error


def _visual_whatsapp_call_button(gui, sleeper, steps, video=False):
    """Chat ke upar call wala button dhoond kar click karo.

    Pehle tasveer (docs/whatsapp-call.png / -video.png) se, na mile
    to upar-dayein hisse ki kai jagah. Voice aur video dono.
    """
    window = _bring_window_front(["whatsapp"], gui, sleeper, steps,
                                 wait_s=4, required=True)
    rect = _window_rect(window) or (0, 0) + gui.size()
    kind = "video" if video else "voice"
    # 1) Dekh kar: UIA se asal call button naam/type se
    if _uia_click(window, gui, kind, steps,
                  "%s call walay button" % kind, rect=rect):
        sleeper(0.8)
        ocr = _ocr_screen_text(gui)
        if ocr and re.search(r"calling|ringing|video call|voice call",
                             ocr, re.I):
            _log_step(steps, "%s call lag gayi hai." % kind.title())
        return "uia"
    # 2) Eyes se: button ka naam screen par parh kar exact click
    if _eyes_click(window, gui,
                   ["voice call", "audio call"] if kind == "voice"
                   else ["video call"],
                   steps, label="%s call walay button" % kind,
                   rect=rect):
        sleeper(0.8)
        return "eyes"
    # 3) Tasveer se: template matching (OpenCV / pyautogui)
    for name in ("whatsapp-%s.png" % kind, "whatsapp-call.png"):
        img = os.path.join(HERE, "docs", name)
        if os.path.isfile(img) and _template_match_click(
                gui, img, rect=rect, steps=steps,
                label="%s call wala button" % kind):
            sleeper(0.8)
            return "image"
    # Upar-dayein iconon ki tarteeb: video, voice, search, menu.
    # Sirf EK click — kai jagah click karne se search/menu khul
    # sakta hai ya call lag kar kat sakti hai.
    cx, cy = _whatsapp_layout(rect)[kind]
    _click_visible(gui, cx, cy)
    sleeper(0.8)
    _visual_log("%s call click: x=%s y=%s" % (kind, cx, cy))
    ocr = _ocr_screen_text(gui)
    if ocr and re.search(r"calling|ringing|video call|voice call",
                         ocr, re.I):
        _log_step(steps, "%s call lag gayi hai." % kind.title())
    else:
        _log_step(steps, "%s call wala button click kar diya hai — "
                         "screen par dekh lo call lagi ya nahi."
                  % kind.title())
    return "coordinate"


def _visual_generic_app(app_name, search="", text="", gui=None,
                        launcher=None, apps=None, opener=None,
                        runner=None, sleeper=None,
                        window_backend=None):
    """Koi bhi installed app kholo, phir search/likhna saamne karo.

    Sirf kholna ho to merged-zip chain verified hai: shortcut /
    AppsFolder pehle, window na aye to agli candidate, phir builtin.
    Search/text ho to window saamne lana hi verification hai.
    """
    import time
    sleeper = sleeper or time.sleep
    if search or text:
        gui = _require_gui(gui)
    norm = _norm_app_name(app_name)
    extra = []
    if norm in ALLOWED_APPS:
        extra.append({"name": norm, "kind": "builtin"})
    if search or text:
        if launcher is not None:
            app = dict(launcher(app_name))
            attempts = [{"name": app.get("name") or app_name,
                         "kind": "launcher", "method": "launcher",
                         "verified": None, "error": ""}]
        else:
            try:
                app = dict(launch_installed_app(
                    app_name, apps=apps, opener=opener, runner=runner))
                attempts = [{"name": app.get("name") or app_name,
                             "kind": app.get("kind"), "method": "candidate",
                             "verified": None, "error": ""}]
            except ValueError:
                if not extra:
                    raise
                app = dict(extra[0])
                _launch_candidate(app, opener=opener, runner=runner)
                attempts = [{"name": app["name"], "kind": "builtin",
                             "method": "builtin-detached",
                             "verified": None, "error": ""}]
        verified = None
    else:
        app, verified, attempts = _launch_installed_verified(
            app_name, apps=apps, opener=opener, runner=runner,
            window_backend=window_backend, sleeper=sleeper,
            launcher=launcher, extra_candidates=extra)
        if app is None:
            app = {"name": app_name.title(), "kind": "unknown"}
        app = dict(app)
    app["verified"] = verified
    app["launch_attempts"] = attempts
    steps = []
    if verified is True:
        _log_step(steps, "%s khol diya hai." % app["name"])
    elif verified is False:
        _log_step(steps, "%s nahi khul saka — window confirm nahi hui."
                  % app["name"])
    else:
        _log_step(steps, "%s kholne ka hukm bhej diya hai."
                  % app["name"])
    if not (search or text) and platform.system() == "Windows":
        # Khuli hui app peeche na reh jaye — window saamne lao
        try:
            _bring_window_front([app["name"], app_name], gui,
                                sleeper, steps, wait_s=4)
        except Exception:
            pass
    if search or text:
        window = _bring_window_front([app["name"], app_name], gui,
                                     sleeper, steps)
        # Click window ke rect ke hisaab se — pehle screen ke fixed
        # coordinate thay, window beech mein ho to click bahir lagta tha
        rect = _window_rect(window) or (0, 0) + gui.size()
        left, top, right, bottom = rect
        width, height = right - left, bottom - top
        if search:
            # ARONIC Eyes pehle: search khana dekh kar exact click
            if not _eyes_focus_and_type(
                    window, gui,
                    ["search", "find", "search %s" % app["name"]],
                    search, sleeper, steps, label="search",
                    rect=rect):
                positions = [(left + int(width * 0.5), top + 80),
                             (left + 220, top + 90),
                             (left + int(width * 0.85), top + 80)]
                _focus_search_and_type(
                    gui, search, sleeper, steps, positions,
                    shortcuts=[("ctrl", "f"), ("ctrl", "k"),
                               ("ctrl", "e")],
                    what="search")
            sleeper(0.6)
            gui.press("enter")
            sleeper(1.0)
            _log_step(steps, "“%s” search kar diya hai." % search)
        if text:
            # Likhne wala hisa bhi dekh kar; na mile to beech wala
            # purana rasta
            if not _eyes_click(window, gui,
                               ["text", "document", "edit",
                                app["name"]],
                               steps, label="likhne walay hisse",
                               rect=rect, sleeper=sleeper):
                _click_visible(gui, left + width // 2,
                               top + height // 2)
            sleeper(0.5)
            existing = _field_text(gui, sleeper) or ""
            prefix = (existing + " ") if existing.strip() and \
                not existing.endswith((" ", "\n")) else existing
            _type_and_verify(gui, text, sleeper, steps,
                             what="likhai", existing=prefix)
            _log_step(steps, "Likh diya hai, saamne dekh lo.")
    return app, steps


# -------------------------------------- browser profiles (account chunna)
def _chrome_user_data_dir():
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return os.path.join(local, "Google", "Chrome", "User Data")
    return os.path.join(os.path.expanduser("~"), ".config",
                        "google-chrome")


_profile_scan_cache = {"at": 0, "profiles": []}


def scan_chrome_profiles(user_data_dir=None):
    """Browser profiles ke sirf NAAM parho — password kabhi nahi.

    Local State ke info_cache se naam, aur User Data ke profile
    folders se pakki list — dono mila kar. Pehle sirf info_cache
    parha jata tha; naam khaali ho ya file lock ho to profile
    ghayab lagta tha, ARONIC poochhta hi nahi tha aur Chrome apna
    profile picker khol deta tha.
    """
    base = user_data_dir or _chrome_user_data_dir()
    import time
    if user_data_dir is None and _profile_scan_cache["profiles"] and \
            time.time() - _profile_scan_cache["at"] < 120:
        return [dict(x) for x in _profile_scan_cache["profiles"]]
    found = {}
    try:
        with open(os.path.join(base, "Local State"),
                  encoding="utf-8") as f:
            state = json.load(f)
        cache = (state.get("profile") or {}).get("info_cache") or {}
        for folder, info in cache.items():
            if re.fullmatch(r"Default|Profile \d+", str(folder)):
                name = _clean((info or {}).get("name"), 60)
                found[str(folder)] = name or str(folder)
    except Exception as exc:
        _visual_log("Local State parhna fail: %s" % exc)
    try:
        if os.path.isdir(base):
            for folder in os.listdir(base):
                if re.fullmatch(r"Default|Profile \d+", folder) and \
                        os.path.isdir(os.path.join(base, folder)):
                    found.setdefault(folder, folder)
    except Exception:
        pass
    def sort_key(item):
        folder = item[0]
        return (0, 0) if folder == "Default" else \
            (1, int(folder.split()[1]))
    profiles = [{"id": folder, "name": name}
                for folder, name in sorted(found.items(), key=sort_key)]
    # Do profiles ka naam ek jaisa ho to sawal mein farq nazar aye,
    # warna Malik naam bol kar ghalat account chun sakta tha
    names = [x["name"] for x in profiles]
    for prof in profiles:
        if names.count(prof["name"]) > 1:
            prof["name"] = "%s (%s)" % (prof["name"], prof["id"])
    _visual_log("Profiles mile: %s" %
                [(x["id"], x["name"]) for x in profiles])
    if user_data_dir is None:
        _profile_scan_cache.update(
            at=time.time(), profiles=[dict(x) for x in profiles])
    return profiles


def _default_profile(profiles):
    """Default account: 'Default' folder, warna pehla profile."""
    for prof in profiles or []:
        if prof.get("id") == "Default":
            return prof
    return profiles[0] if profiles else None


def _chrome_exe():
    import shutil
    found = shutil.which("chrome") or shutil.which("google-chrome")
    if found:
        return found
    for root in (os.environ.get("ProgramFiles"),
                 os.environ.get("ProgramFiles(x86)"),
                 os.environ.get("LOCALAPPDATA")):
        if root:
            candidate = os.path.join(
                root, "Google", "Chrome", "Application", "chrome.exe")
            if os.path.isfile(candidate):
                return candidate
    return "chrome"


def _launch_browser_profile(profile_id, profiles=None, runner=None,
                            url=None):
    """Chuna hua profile seedha URL ke saath kholo.

    --profile-directory + --no-first-run se Chrome ka profile
    picker bypass ho jata hai; URL saath denay se site seedhi
    khulti hai, picker par Ctrl+L type nahi hota. ID scanned list
    se match lazmi hai.
    """
    known = profiles if profiles is not None else scan_chrome_profiles()
    match = next((x for x in known if x["id"] == profile_id), None)
    if match is None:
        raise ValueError("ye profile laptop par nahi mila")
    cmd = [_chrome_exe(), "--profile-directory=" + match["id"],
           "--no-first-run", "--no-default-browser-check"]
    if url:
        cmd.append(url)
    _visual_log("Browser launch: %s" % " ".join(cmd[1:]))
    _spawn_detached(cmd, runner=runner,
                    cwd=os.path.dirname(cmd[0])
                    if os.path.isabs(cmd[0]) else None)
    return match


def _browser_profile_choice(params, profiles):
    """Profile choice ab launch kabhi nahi rokti.

    Page pehle poochhta hai (jawab na aye to 10 second baad default
    account). Server tak baghair chune aye to bhi default account
    se khulega — pehle needs_choice wapis jata tha aur ask
    fail/timeout ho jaye to YouTube/site kuch khulta hi nahi tha.
    """
    return None


# Site search: sirf yehi sites, har ek ka search khana kahan hota hai.
# search_pos mein y window ke upar se px hai, Chrome ki tab+address
# patti (~92px) samait — pehle y=62-78 tha jo address bar par lagta
# tha: naam wahan type ho kar verify bhi ho jata tha aur Enter par
# site ki bajaye Google search khul jati thi. x 2 se chota ho to
# window ki chorai ka hissa, warna bayein se px.
VISUAL_SITES = {
    "youtube": {"domain": "youtube.com", "label": "Video wali site",
                "search_keys": [("/",)],
                "search_pos": [(0.46, 120), (0.38, 120)],
                "result_pos": [(0.32, 0.46), (0.32, 0.64),
                               (0.32, 0.82), (0.55, 0.46),
                               (0.55, 0.64)]},
    "facebook": {"domain": "facebook.com", "label": "Facebook",
                 # Ctrl+K Chrome mein address bar kholta hai, Facebook
                 # ka search nahi — is liye shortcut nahi, sirf click
                 "search_keys": [],
                 "search_pos": [(235, 120), (180, 120), (290, 120)],
                 "result_pos": [(0.42, 0.34), (0.42, 0.50)]},
    "instagram": {"domain": "instagram.com", "label": "Instagram",
                  "search_keys": [],
                  "search_pos": [(110, 262), (36, 262), (110, 220)],
                  "result_pos": [(0.42, 0.34), (0.42, 0.50)]},
    "google": {"domain": "google.com", "label": "Search",
               "search_keys": [],
               "search_pos": [(0.5, 0.42), (0.5, 0.35)],
               "result_pos": [(0.35, 0.35), (0.35, 0.50)]},
    "gmail": {"domain": "mail.google.com", "label": "Mail",
              "search_keys": [("/",)],
              "search_pos": [(0.45, 124)],
              "result_pos": [(0.45, 0.34)]},
    "x": {"domain": "x.com", "label": "X",
          "search_keys": [("/",)],
          "search_pos": [(0.78, 124)],
          "result_pos": [(0.50, 0.34)]},
    "tiktok": {"domain": "tiktok.com", "label": "TikTok",
               "search_keys": [], "search_pos": [(0.5, 120)],
               "result_pos": [(0.42, 0.34)]},
    "github": {"domain": "github.com", "label": "Code wali site",
               "search_keys": [("/",)],
               "search_pos": [(235, 120)],
               "result_pos": [(0.40, 0.38)]},
}


# Har site ke search khanay ke asal naam — Eyes inhein UIA/OCR mein
# dhoondta hai, coordinate andaza sirf fallback hai
_EYES_SITE_SEARCH = {
    "youtube": ["search youtube", "search"],
    "facebook": ["search facebook", "search"],
    "instagram": ["search instagram", "search"],
    "google": ["search google", "search"],
    "gmail": ["search mail", "search"],
    "x": ["search", "search x"],
    "github": ["search or jump to", "search github", "search"],
}
for _site_name, _eyes_names in _EYES_SITE_SEARCH.items():
    if _site_name in VISUAL_SITES:
        VISUAL_SITES[_site_name]["eyes_search"] = _eyes_names


def _visual_browser(gui, sleeper, runner=None, opener=None,
                    profile=None, profiles=None, steps=None, url=None,
                    require_window=True):
    """Browser saamne kholo — foran, picker kabhi nahi, rukna kabhi nahi.

    Chuna hua profile ho to wahi; na ho/ghalat ho to default
    account se seedha URL khul jata hai aur step mein bata bhi
    deta hai. Window saamne na aye aur require_window False ho
    (sirf kholna hai, type nahi karna) to bhi kamyabi hai —
    browser to khul gaya. Window wapis milti hai (rect ke liye)
    ya False.
    """
    steps = steps if steps is not None else []
    known = profiles if profiles is not None else scan_chrome_profiles()
    chosen = profile
    if not any(x["id"] == chosen for x in known):
        fallback = _default_profile(known)
        chosen = fallback["id"] if fallback else None
        if fallback and len(known) > 1:
            _log_step(steps, "Account ka jawab nahi aya Malik, "
                             "default account (%s) se khol raha hon."
                             % fallback["name"])
    if chosen:
        _launch_browser_profile(chosen, profiles=known,
                                runner=runner, url=url)
    elif url:
        exe = _chrome_exe()
        _spawn_detached(
            [exe, "--no-first-run", "--no-default-browser-check", url],
            runner=runner,
            cwd=os.path.dirname(exe) if os.path.isabs(exe) else None)
    else:
        try:
            launch_installed_app("chrome", opener=opener, runner=runner)
        except Exception:
            _spawn_detached(_app_command("chrome"), runner=runner)
    return _bring_window_front(["chrome", "google chrome"], gui,
                               sleeper, steps,
                               required=require_window)


def _visual_goto(gui, sleeper, steps, domain, already_front=False):
    """Address bar mein site type karke kholo — verify ke saath."""
    if not already_front:
        _bring_window_front(["chrome", "google chrome"], gui, sleeper,
                            steps, wait_s=4, required=True)
    gui.hotkey("ctrl", "l")
    sleeper(0.25)
    gui.hotkey("ctrl", "a")
    sleeper(0.15)
    _type_and_verify(gui, domain, sleeper, steps, what="site ka naam")
    gui.press("enter")
    sleeper(0.6)
    _log_step(steps, "%s khol di hai." % domain)


def _visual_site_search(site, query, gui, sleeper, runner=None,
                        opener=None, profile=None, profiles=None,
                        choice_index=0, click_result=True,
                        choice_id=""):
    """Koi bhi site: kholo, search saamne type karo, natija click karo.

    YouTube, Facebook, Instagram, Google, Mail, X, GitHub — sab par
    yehi pakka tareeqa: window samne, search focus kai tareeqon se,
    type parh kar verify, phir natayej par click. Click Chrome
    window ke rect ke hisaab se hain, screen ke nahi.
    """
    info = VISUAL_SITES.get(site)
    if info is None:
        raise ValueError("ye site allowed nahi hai: %s" % site)
    steps = []
    window = _visual_browser(gui, sleeper, runner, opener, profile,
                             profiles, steps,
                             url="https://" + info["domain"],
                             require_window=bool(query))
    sleeper(0.5)  # site load honay do
    _log_step(steps, "%s khol di hai." % info["domain"])
    if not query:
        return steps  # sirf kholna tha — ho gaya
    rect = _window_rect(window) or (0, 0) + gui.size()
    left, top, right, bottom = rect
    width, height = right - left, bottom - top
    # ARONIC Eyes pehle: site ka asal search khana dekh kar click
    if not _eyes_focus_and_type(
            window, gui, info.get("eyes_search", ["search"]),
            query, sleeper, steps, label="search", rect=rect):
        positions = []
        for x, y in info["search_pos"]:
            positions.append(
                (left + int(width * x) if x < 2 else left + int(x),
                 top + int(height * y) if y < 2 else top + int(y)))
        _focus_search_and_type(gui, query, sleeper, steps, positions,
                               shortcuts=info["search_keys"],
                               what="search")
    sleeper(0.25)
    gui.press("enter")
    sleeper(0.5 if choice_id else 1.0)
    _log_step(steps, "“%s” search kar diya hai." % query)
    if choice_id and re.fullmatch(r"[A-Za-z0-9_-]{11}", choice_id):
        # Malik ne jo video chuni thi wahi kholo — natayej ki list
        # par andaza click karne se aksar doosri video chal jati thi,
        # khaas kar teesri/chauthi pasand par
        _visual_goto(gui, sleeper, steps,
                     "youtube.com/watch?v=%s&autoplay=1" % choice_id,
                     already_front=True)
        _log_step(steps, "Chuni hui video chala di hai, saamne dekho.")
    elif click_result:
        results = info["result_pos"]
        idx = max(0, min(int(choice_index or 0), len(results) - 1))
        # Pehla natija Eyes se: query wala title/naam dekh kar exact
        # click; doosri pasand ho to purana coordinate rasta
        if idx == 0 and _eyes_click(
                window, gui, query, steps,
                label="“%s” walay natijay" % query, rect=rect,
                sleeper=sleeper):
            _log_step(steps, "Natija khol diya hai, saamne dekho.")
        else:
            x, y = results[idx]
            _click_visible(gui, left + width * x, top + height * y)
            sleeper(0.4)
            _log_step(steps, "Pehla natija khol diya hai, "
                             "saamne dekho.")
    return steps


def _visual_youtube(query, gui, sleeper, runner=None, opener=None,
                    profile=None, profiles=None, choice_index=0,
                    choice_id=""):
    return _visual_site_search("youtube", query, gui, sleeper, runner,
                               opener, profile, profiles, choice_index,
                               choice_id=choice_id)


def _visual_search(query, gui, sleeper, runner=None, opener=None,
                   profile=None, profiles=None):
    return _visual_site_search("google", query, gui, sleeper, runner,
                               opener, profile, profiles,
                               click_result=False)


def _visual_settings(topic, gui, sleeper, opener=None):
    """Windows Settings saamne kholo, topic search type karo."""
    steps = []
    (opener or webbrowser.open)("ms-settings:")
    window = _bring_window_front(["settings"], gui, sleeper, steps,
                                 required=True)
    if topic:
        rect = _window_rect(window) or (0, 0) + gui.size()
        left, top = rect[0], rect[1]
        width = rect[2] - rect[0]
        if not _eyes_focus_and_type(
                window, gui,
                ["find a setting", "search settings", "search"],
                topic, sleeper, steps, label="settings search",
                rect=rect):
            _focus_search_and_type(
                gui, topic, sleeper, steps,
                [(left + 220, top + 90),
                 (left + int(width * 0.2), top + 90)],
                shortcuts=[("ctrl", "f")], what="settings search")
        sleeper(0.8)
        gui.press("enter")
        sleeper(1.0)
        # Natijon mein topic dekh kar exact click, verify ke saath
        _eyes_click(window, gui, topic, steps,
                    label="“%s” wali setting" % topic, rect=rect,
                    verify_text=topic, sleeper=sleeper)
        _log_step(steps, "Settings mein “%s” search kar diya hai." % topic)
    else:
        _log_step(steps, "Settings khol di hai.")
    return steps


def _open_url_fast(url, profile=None, profiles=None, runner=None,
                   opener=None, steps=None, attempts=None):
    """URL kholo; Chrome spawn fail ho to default browser fallback.

    attempts list mile to har method/error diagnostic ke liye record
    hota hai. Sirf spawn par success ka dawa nahi — caller window
    verify karke hi final message bolta hai.
    """
    steps = steps if steps is not None else []
    known = profiles if profiles is not None else scan_chrome_profiles()
    chosen = profile if any(x["id"] == profile for x in known) else None
    if chosen is None:
        fallback = _default_profile(known)
        chosen = fallback["id"] if fallback else None
    method = "chrome-profile" if chosen else "chrome-exe"
    try:
        if chosen:
            _launch_browser_profile(chosen, profiles=known,
                                    runner=runner, url=url)
        elif runner is not None:
            exe = _chrome_exe()
            _spawn_detached(
                [exe, "--no-first-run",
                 "--no-default-browser-check", url], runner=runner,
                cwd=os.path.dirname(exe) if os.path.isabs(exe) else None)
        else:
            method = "default-browser"
            if (opener or webbrowser.open)(url) is False:
                raise OSError("default browser ne URL nahi khola")
        if attempts is not None:
            attempts.append({"name": "Browser", "kind": "browser",
                             "target": url, "method": method,
                             "verified": None, "error": ""})
    except Exception as exc:
        if attempts is not None:
            attempts.append({"name": "Browser", "kind": "browser",
                             "target": url, "method": method,
                             "verified": False,
                             "error": "%s: %s" %
                             (type(exc).__name__, exc)})
        if (opener or webbrowser.open)(url) is False:
            _spawn_detached(["explorer.exe", url], runner=runner)
            method = "explorer-url"
        else:
            method = "default-browser"
        if attempts is not None:
            attempts.append({"name": "Browser", "kind": "browser",
                             "target": url, "method": method,
                             "verified": None, "error": ""})
    _log_step(steps, "Browser mein kholne ka hukm bhej diya hai.")
    return steps


_action_lock = threading.Lock()


_operator_history = []


def _operator_registry(opener=None, runner=None, gui=None,
                       launcher=None, apps=None, sleeper=None,
                       profiles=None, window_backend=None):
    """Workflow tools: asal perform_action hi chalata hai, taake
    har step wahi whitelist/confirm/profile rules follow kare."""
    from aronic_core.operator import ToolRegistry
    registry = ToolRegistry(
        audit=lambda event, **kw: _visual_log(
            "Operator %s %s" % (event, kw.get("tool", ""))))

    def _tool(action):
        def handler(**params):
            return _perform_action_inner(
                action, params, opener, runner, None, None, None,
                gui, launcher, apps, sleeper, profiles,
                window_backend)
        return handler

    for name in ("open_app", "open_site", "site_search",
                 "youtube_search", "youtube_home", "google_search",
                 "whatsapp_open", "volume", "brightness",
                 "close_app", "window_action", "screenshot",
                 "press_key", "hotkey", "media_control",
                 "scroll_access", "active_window", "pc_info",
                 "browser_open"):
        registry.register(name, _tool(name),
                          confirm=(name == "close_app"))
    return registry


def diag_log_path():
    override = os.environ.get("ARONIC_DIAG_LOG")
    if override:
        return override
    appdata = os.environ.get("APPDATA")
    base = os.path.join(appdata, "ARONIC AI") if appdata else \
        os.path.join(os.path.expanduser("~"), ".aronic-ai")
    return os.path.join(base, "voice-diagnostic.log")


def write_diag_log(entry):
    """Voice diagnostic hamesha file mein — suna hukm, action,
    natija, error. Masla aye to Malik screenshot/log bhej sake,
    andaza na lagana pare. File 256KB par ghum jati hai."""
    try:
        import time
        path = diag_log_path()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if os.path.isfile(path) and os.path.getsize(path) > 262144:
            os.replace(path, path + ".old")
        safe = {k: str(v)[:500] for k, v in dict(entry or {}).items()
                if k in ("event", "heard", "action", "result",
                         "error", "at", "build")}
        safe["build"] = BUILD_ID
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("[%s] %s\n" % (
                time.strftime("%Y-%m-%d %H:%M:%S"),
                json.dumps(safe, ensure_ascii=False)))
        return path
    except Exception:
        return ""


def voice_command_fallback(command, confirm=False, **kw):
    """Deterministic safety net: frontend parser miss kare to bhi
    app hukm LLM tak na jaye (wahi 'main open nahi kar sakta'
    wala jawab ata tha). Urdu script/Roman dono, existing
    perform_action/launcher hi chalata hai, duplicate nahi."""
    from aronic_core.mind import normalize_mixed
    text = normalize_mixed(command)
    text = re.sub(r"[.,!?;:\"'()\-–—،؟؛]", " ", text)
    for bad, good in (("insta gram", "instagram"),
                      ("tik tok", "tiktok"), ("whats app", "whatsapp"),
                      ("not pad", "notepad"), ("v s code", "vs code"),
                      ("face book", "facebook"), ("crome", "chrome"),
                      ("watsapp", "whatsapp"), ("yutube", "youtube")):
        text = re.sub(r"\b" + bad + r"\b", good, text)
    text = re.sub(r"^(?:(?:okay|ok|so|well|acha|theek hai|suno|"
                  r"bhai|yaar|please|zara|jaldi|i said|can you|"
                  r"could you|would you|will you|kindly|"
                  r"i want you to|mujhe)\b\s*)+", "", text)
    text = re.sub(r"(?:\s+(?:please|for me|now|bro|sir|bhai|"
                  r"yaar|thanks|shukriya))+$", "", text)
    text = re.sub(r"^(open|start|launch|run|bring) (?:up|on) ",
                  r"\1 ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\b(khol do|open karo|open kar do|launch karo|"
                  r"start karo)\b", "kholo", text)
    text = re.sub(r"\b(band kar do|close karo)\b", "band karo", text)
    text = re.sub(r"^(?:hey )?(?:aronic|aaronic|aronik)[ ,:]+", "",
                  text).strip()
    social = {"whatsapp": "whatsapp_open", "youtube": "youtube_home"}
    m = re.match(r"^(?:open |kholo )?(whatsapp|youtube|facebook|"
                 r"instagram|tiktok)(?: kholo| chalao| open)?$", text)
    if m:
        site = m.group(1)
        action = social.get(site, "open_site")
        result = perform_action(action, {"site": site, "app": site},
                                **kw)
        return {"handled": True, "action": action, **result}
    m = re.match(r"^(.+?) (minimize|maximize|restore)( karo)?$", text)
    if m:
        result = perform_action(
            "window_action",
            {"app": m.group(1).strip(), "window_action": m.group(2)},
            **kw)
        return {"handled": True, "action": "window_action", **result}
    m = re.match(r"^(?:switch to|go to) (.+)$", text) or \
        re.match(r"^(.+?) (?:par|pe) (?:switch karo|jao)$", text)
    if m:
        result = perform_action(
            "window_action",
            {"app": m.group(1).strip(), "window_action": "switch"},
            **kw)
        return {"handled": True, "action": "window_action", **result}
    m = re.match(r"^(.+?) band karo$", text) or \
        re.match(r"^band karo (.+)$", text)
    if m and m.group(1).strip() not in ("awaz", "bolna", "tab",
                                        "window", "pc", "laptop"):
        if not confirm:
            return {"handled": True, "needs_confirm": True,
                    "action": "close_app",
                    "message": "%s band karun Malik? Kaam save na "
                               "ho to ur sakta hai."
                               % m.group(1).strip()}
        result = perform_action(
            "close_app", {"app": m.group(1).strip(), "confirm": True},
            **kw)
        return {"handled": True, "action": "close_app", **result}
    m = re.match(r"^(.+?) (?:kholo|chalao)$", text) or \
        re.match(r"^(?:open|launch|kholo) (.+)$", text)
    if m:
        app = re.sub(r"\s+(please|na|bhai)$", "",
                     m.group(1).strip())
        app = re.sub(r"^(mujhe|mere liye)\s+", "", app)
        app = re.sub(r"\s+ko$", "", app)
        if app and not re.search(r"\b(search|message|call|video|"
                                 r"gaana|song)\b", app):
            result = perform_action("open_app", {"app": app}, **kw)
            return {"handled": True, "action": "open_app", **result}
    return {"handled": False, "normalized": text}


def perform_action(action, params=None, opener=None, runner=None,
                   youtube_fetcher=None, automator=None, speaker=None,
                   gui=None, launcher=None, apps=None, sleeper=None,
                   profiles=None, window_backend=None):
    """Ek waqt mein ek hi PC action.

    Live transcript dobara aye ya Malik susti par hukm dohra de to
    do action ek saath mouse/keyboard/clipboard par larte thay aur
    message do dafa ja sakta tha. Doosra hukm saaf mana hoga;
    shutdown cancel is lock se bahir hai, wo hamesha chalega.
    """
    if not _action_lock.acquire(blocking=False):
        raise ValueError("Malik, pehla kaam abhi chal raha hai — "
                         "wo mukammal honay do, phir dobara bolo.")
    try:
        result = _perform_action_inner(
            action, params, opener, runner, youtube_fetcher,
            automator, speaker, gui, launcher, apps, sleeper,
            profiles, window_backend)
        _operator_history.append({
            "action": action, "ok": bool(result.get("ok", True)),
            "message": result.get("message", "")})
        del _operator_history[:-100]
        return result
    finally:
        _action_lock.release()


def _perform_action_inner(action, params=None, opener=None, runner=None,
                   youtube_fetcher=None, automator=None, speaker=None,
                   gui=None, launcher=None, apps=None, sleeper=None,
                   profiles=None, window_backend=None):
    """Whitelist PC action chalao. Dict wapis: ok/message/url.

    Har kaam screen par saamne hota hai: desktop app khulti hai, naam
    search hota hai, message type hota dikhta hai. Message default mein
    Haan wali tasdeeq ke baad hi send hota hai; call ka wazeh
    hukm milay to call button khud click hota hai.
    """
    params = params or {}
    opener = opener or webbrowser.open
    # runner None rakho: helpers _spawn_detached (cwd/devnull/alag
    # process group) istemal karte hain. Pehle yahan plain Popen
    # default ban jata tha aur wo sab bypass ho jata tha.
    if action not in ALLOWED_ACTIONS:
        raise ValueError("action allowed nahi hai: %s" % action)

    import time
    sleeper = sleeper or time.sleep

    def visual_gui():
        if gui is not None:
            return gui
        if platform.system() == "Windows":
            try:
                return _pyautogui()
            except Exception:
                return None
        return None

    # "google chrome" ya app-choice se chuni hui Chrome par bhi
    # profile wala sawal lazmi hai — pehle sirf exact "chrome" par
    # poochha jata tha, baqi raston se picker khul jata tha
    _app_norm = _norm_app_name(params.get("app_id") or params.get("app"))
    if action in ("youtube_home", "youtube_search", "site_search",
                  "google_search", "open_mail", "browser_home") or \
            (action == "open_app" and
             _app_norm in ("chrome", "google chrome")):
        choice = _browser_profile_choice(params, profiles)
        if choice is not None:
            return choice

    if action in ("youtube_home", "youtube_search"):
        query = _clean(params.get("query"), 200)
        if action == "youtube_search" and not query:
            raise ValueError("video ke liye naam chahiye")
        choice_id = _clean(params.get("choice_id"), 20)
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", choice_id or ""):
            choice_id = ""
        if not choice_id and query and \
                params.get("choice_index") is None:
            # Hamesha title match karke best video chuno — pehla
            # natija / andaza click hi ghalat gana chalata tha.
            # Saaf match ho to seedha wahi; uljha ho to poochho.
            results = _youtube_results(query, youtube_fetcher)
            best, clear = _youtube_best(query, results)
            if best and clear:
                choice_id = best["id"]
            elif params.get("ask_choice") and len(results) > 1:
                ranked = [r for _, r in _youtube_rank(query, results)]
                return {"ok": True, "needs_choice": True,
                        "choice_kind": "song",
                        "choices": [r["title"] + (
                            " — " + r["channel"]
                            if r.get("channel") else "")
                            for r in ranked],
                        "choice_ids": [r["id"] for r in ranked],
                        "message": "Malik, “%s” ke kai milte julte "
                                   "natayej mile hain. Konsa chalun?"
                                   % query}
            elif best:
                choice_id = best["id"]
        vgui = visual_gui()
        if vgui is not None:
            try:
                steps = _visual_youtube(
                    query, vgui, sleeper, runner, opener,
                    params.get("profile"), profiles,
                    int(params.get("choice_index") or 0),
                    choice_id=choice_id)
                return {"ok": True, "visual": True, "steps": steps,
                        "message": steps[-1]}
            except VisualActionError as exc:
                # Window focus na mile to bhi video/site khulegi —
                # pehle pura action ruk jata tha, kuch khulta hi nahi tha
                url = ("https://www.youtube.com/watch?v=%s&autoplay=1"
                       % choice_id) if choice_id else \
                    "https://www.youtube.com/results?search_query=" + \
                    urllib.parse.quote_plus(query) if query else \
                    "https://www.youtube.com"
                steps = _open_url_fast(url, params.get("profile"),
                                       profiles, runner, opener,
                                       list(exc.steps))
                return {"ok": True, "visual": True, "fallback": True,
                        "steps": steps, "url": url,
                        "message": "Video khol di hai Malik, saamne dekho."}
        # Visual mumkin na ho (pyautogui nahi) to purana rasta, sach ke saath
        if not query:
            opener("https://www.youtube.com")
            return {"ok": True, "message": "Video khol diya hai Malik."}
        url = ("https://www.youtube.com/watch?v=%s&autoplay=1"
               % choice_id) if choice_id else \
            _first_youtube_video(query, youtube_fetcher) \
            if params.get("play", True) else None
        if not url:
            url = ("https://www.youtube.com/results?search_query=" +
                   urllib.parse.quote_plus(query))
        opener(url)
        return {"ok": True, "url": url,
                "message": "“%s” ki video chala di hai." % query}

    if action == "whatsapp_open":
        steps = []
        contact = re.sub(r"\s+", " ",
                         _clean(params.get("contact"), 80))
        app = _visual_open_whatsapp(
            launcher, apps, opener, runner,
            window_backend=window_backend, sleeper=sleeper)
        attempts = list(app.get("launch_attempts") or [])
        verified = app.get("verified")
        if contact:
            if verified is False:
                return {"ok": False, "visual": True,
                        "verified": False, "steps": steps,
                        "launch_attempts": attempts,
                        "message": _launch_result_message(
                            "WhatsApp", False)}
            vgui = _require_gui(gui)
            _visual_whatsapp_chat(contact, vgui, sleeper, steps)
            return {"ok": True, "visual": True, "verified": True,
                    "steps": steps, "launch_attempts": attempts,
                    "message": "%s ki chat khol di hai, saamne dekh lo."
                               % contact}
        if verified is not False:
            vgui = visual_gui()
            if vgui is not None:
                try:
                    _bring_window_front(["whatsapp"], vgui, sleeper,
                                        steps, required=True)
                    verified = True
                except Exception as exc:
                    attempts.append({
                        "name": "WhatsApp", "kind": "window",
                        "method": "bring-front", "verified": False,
                        "error": "%s: %s" % (type(exc).__name__, exc)})
                    verified = False
        if verified is False:
            steps = _open_url_fast(
                "https://web.whatsapp.com/", params.get("profile"),
                profiles, runner, opener, steps, attempts=attempts)
            browser_verified = _verify_launched_app(
                "whatsapp", window_backend, sleeper)
            return {"ok": browser_verified is not False,
                    "visual": True, "fallback": True,
                    "verified": browser_verified, "steps": steps,
                    "launch_attempts": attempts,
                    "url": "https://web.whatsapp.com/",
                    "message": _launch_result_message(
                        "WhatsApp", browser_verified, fallback=True)
                    if browser_verified is not False else
                    _launch_result_message("WhatsApp", False)}
        _log_step(steps, "Desktop app khol di hai.")
        return {"ok": True, "visual": True, "verified": verified,
                "steps": steps, "launch_attempts": attempts,
                "message": _launch_result_message("WhatsApp", verified)}

    if action == "whatsapp_message":
        # Newline typewrite mein Enter ban jata hai — message adhoora
        # khud send ho sakta tha, is liye ek hi line bana do.
        contact = re.sub(r"\s+", " ",
                         _clean(params.get("contact"), 80))
        message = re.sub(r"\s+", " ",
                         _clean(params.get("message"), 1000))
        phone = _phone_digits(params.get("phone"))
        if not message:
            raise ValueError("message khaali hai")
        if not (contact or phone):
            raise ValueError("kis ko message karna hai, naam batao")
        auto = bool(params.get("auto"))
        who = contact or phone
        # Pehle mouse/keyboard wala hissa check — app khol kar khamosh
        # rukna hi asal shikayat thi
        vgui = _require_gui(gui)
        steps = []
        _visual_open_whatsapp(launcher, apps, opener, runner,
                              window_backend=window_backend,
                              sleeper=sleeper)
        _log_step(steps, "Desktop app kholne ka hukm bhej diya hai.")
        _visual_whatsapp_chat(who, vgui, sleeper, steps)
        _visual_whatsapp_message_box(message, vgui, sleeper, steps)
        _log_step(steps, "Message type kar diya hai.")
        if auto:
            sleeper(0.5)
            vgui.press("enter")
            sleeper(0.7)
            left_over = _field_text(vgui, sleeper)
            if left_over and left_over.strip():
                # Enter se send nahi hua (focus gaya tha) — message
                # khana dobara focus karke send button click karo
                _visual_whatsapp_message_box(message, vgui, sleeper,
                                             steps)
                win = _bring_window_front(["whatsapp"], vgui, sleeper,
                                          steps, wait_s=3,
                                          required=True)
                r = _window_rect(win) or (0, 0) + vgui.size()
                if not _uia_click(win, vgui, "send", steps,
                                  "Send walay button", rect=r):
                    _click_visible(vgui, r[2] - 34, r[3] - 34)
                sleeper(0.7)
                left_over = _field_text(vgui, sleeper)
                if left_over and left_over.strip():
                    raise VisualActionError(
                        "Malik, message type ho gaya lekin send nahi "
                        "ho saka — chat saamne hai, Send khud dabao.",
                        steps)
            _log_step(steps, "Message bhej diya hai.")
            return {"ok": True, "visual": True, "auto_sent": True,
                    "steps": steps,
                    "message": "Auto mode: %s ko message bhej diya hai."
                               % who}
        return {"ok": True, "visual": True, "needs_confirm": True,
                "steps": steps,
                "message": "Message type kar diya hai Malik — parh kar "
                           "khud Send dabao, main khud send nahi karta."}

    if action == "whatsapp_call":
        contact = re.sub(r"\s+", " ",
                         _clean(params.get("contact"), 80))
        phone = _phone_digits(params.get("phone"))
        script = _clean(params.get("script"), 600)
        auto = bool(params.get("auto"))
        video = bool(params.get("video"))
        who = contact or phone or "us banday"
        vgui = _require_gui(gui)
        steps = []
        _visual_open_whatsapp(launcher, apps, opener, runner,
                              window_backend=window_backend,
                              sleeper=sleeper)
        _log_step(steps, "Desktop app kholne ka hukm bhej diya hai.")
        _visual_whatsapp_chat(who, vgui, sleeper, steps)
        kind = "Video" if video else "Voice"
        # "Call karo" wazeh hukm hai — Auto OFF par sirf chat khol
        # kar ruk jana hi shikayat thi ("call nahi sambhal raha").
        # Ab button hamesha click hoga; script bolna sirf Auto par.
        _visual_whatsapp_call_button(vgui, sleeper, steps,
                                     video=video)
        spoken = False
        if script and auto and not video:
            sleeper(4.0)
            (speaker or _speak_on_call)(script)
            spoken = True
            _log_step(steps, "Tumhari baat bol di hai.")
        return {"ok": True, "visual": True, "auto_call": True,
                "call_clicked": True, "spoken": spoken,
                "steps": steps,
                "message": "%s ko %s call laga di hai Malik%s."
                           % (who, kind.lower(),
                              " aur tumhari baat bol di hai. "
                              "Doosri taraf awaz saaf janay ke "
                              "liye virtual cable wala tareeqa "
                              "README mein hai."
                              if spoken else
                              " — screen par dekh lo, call ja "
                              "rahi hai")}
    if action == "open_site":
        site = _clean(params.get("site") or params.get("app"), 30).lower()
        site = {"insta": "instagram", "ig": "instagram", "fb": "facebook",
                "yt": "youtube", "tik tok": "tiktok"}.get(site, site)
        urls = {"facebook": "https://www.facebook.com",
                "instagram": "https://www.instagram.com",
                "tiktok": "https://www.tiktok.com",
                "youtube": "https://www.youtube.com",
                "whatsapp": "https://web.whatsapp.com/"}
        if site not in urls:
            raise ValueError("ye site allowed nahi hai Malik: %s" % site)
        label = site.title()
        attempts = []
        try:
            app, verified, attempts = _launch_installed_verified(
                site, apps=apps, opener=opener, runner=runner,
                window_backend=window_backend, sleeper=sleeper,
                launcher=launcher)
            if verified is not False:
                return {"ok": True, "visual": True,
                        "app": (app or {}).get("name") or label,
                        "verified": verified,
                        "launch_attempts": attempts,
                        "message": _launch_result_message(label, verified)}
        except Exception as exc:
            attempts.append({"name": label, "kind": "installed",
                             "method": "candidate-chain",
                             "verified": False,
                             "error": "%s: %s" %
                             (type(exc).__name__, exc)})
        steps = _open_url_fast(urls[site], params.get("profile"),
                               profiles, runner, opener, [],
                               attempts=attempts)
        browser_verified = _verify_launched_app(
            label, window_backend, sleeper)
        return {"ok": browser_verified is not False, "visual": True,
                "fallback": True, "verified": browser_verified,
                "steps": steps, "url": urls[site],
                "launch_attempts": attempts,
                "message": _launch_result_message(
                    label, browser_verified, fallback=True)
                if browser_verified is not False else
                _launch_result_message(label, False)}

    if action == "site_search":
        site = _clean(params.get("site"), 30).lower()
        query = _clean(params.get("query"), 200)
        if site not in VISUAL_SITES:
            raise ValueError("ye site allowed nahi hai: %s" % site)
        vgui = visual_gui()
        if vgui is not None:
            try:
                steps = _visual_site_search(
                    site, query, vgui, sleeper, runner, opener,
                    params.get("profile"), profiles,
                    int(params.get("choice_index") or 0),
                    click_result=bool(params.get("click_result", True)))
                return {"ok": True, "visual": True, "steps": steps,
                        "message": steps[-1]}
            except VisualActionError as exc:
                domain = VISUAL_SITES[site]["domain"]
                url = "https://" + domain
                if query and site == "youtube":
                    url += "/results?search_query=" + \
                        urllib.parse.quote_plus(query)
                elif query and site == "google":
                    url += "/search?q=" + urllib.parse.quote_plus(query)
                elif query and site == "facebook":
                    url += "/search/top/?q=" + \
                        urllib.parse.quote_plus(query)
                steps = _open_url_fast(url, params.get("profile"),
                                       profiles, runner, opener,
                                       list(exc.steps))
                return {"ok": True, "visual": True, "fallback": True,
                        "steps": steps, "url": url,
                        "message": "%s khol di hai Malik, saamne dekho."
                                   % VISUAL_SITES[site]["label"]}
        url = "https://" + VISUAL_SITES[site]["domain"]
        opener(url)
        return {"ok": True, "url": url,
                "message": "%s khol di hai Malik — screen par kaam "
                           "karne wala hissa nahi mila, is liye "
                           "search khud type kar lo."
                           % VISUAL_SITES[site]["label"]}

    if action in ("open_mail", "browser_home"):
        vgui = visual_gui()
        if vgui is not None:
            steps = []
            _visual_browser(
                vgui, sleeper, runner, opener,
                params.get("profile"), profiles, steps,
                url="https://mail.google.com"
                if action == "open_mail" else "https://www.google.com",
                require_window=False)
            sleeper(0.8)
            label = "Mail" if action == "open_mail" else "Search"
            _log_step(steps, label + " saamne khol diya hai.")
            return {"ok": True, "visual": True, "steps": steps,
                    "message": label + " khol diya hai, saamne dekho."}
        opener("https://mail.google.com" if action == "open_mail"
               else "https://www.google.com")
        return {"ok": True, "message": "Khol diya hai Malik."}

    if action == "google_search":
        query = _clean(params.get("query"), 200)
        if not query:
            raise ValueError("search ke liye lafz chahiye")
        vgui = visual_gui()
        if vgui is not None:
            try:
                steps = _visual_search(query, vgui, sleeper, runner,
                                       opener, params.get("profile"),
                                       profiles)
                return {"ok": True, "visual": True, "steps": steps,
                        "message": steps[-1]}
            except VisualActionError as exc:
                url = ("https://www.google.com/search?q=" +
                       urllib.parse.quote_plus(query))
                steps = _open_url_fast(url, params.get("profile"),
                                       profiles, runner, opener,
                                       list(exc.steps))
                return {"ok": True, "visual": True, "fallback": True,
                        "steps": steps, "url": url,
                        "message": "“%s” search kar diya hai, saamne "
                                   "dekho." % query}
        url = ("https://www.google.com/search?q=" +
               urllib.parse.quote_plus(query))
        opener(url)
        return {"ok": True, "url": url,
                "message": "“%s” search kar diya hai." % query}

    if action == "open_app":
        app_name = _clean(params.get("app"), 60)
        if not app_name:
            raise ValueError("app ka naam batao")
        search = _clean(params.get("search"), 200)
        text = _clean(params.get("text"), 1000)
        if _norm_app_name(app_name) in ("settings", "setting"):
            vgui = _require_gui(gui)
            steps = _visual_settings(search, vgui, sleeper, opener)
            return {"ok": True, "visual": True, "steps": steps,
                    "message": steps[-1]}
        if not params.get("app_id") and \
                _norm_app_name(app_name) not in ALLOWED_APPS:
            candidates = find_installed_app_candidates(app_name, apps)
            if len(candidates) > 1:
                return {"ok": True, "needs_choice": True,
                        "choice_kind": "app",
                        "choices": [c["name"] for c in candidates],
                        "message": "Malik, “%s” naam ki kai apps mili "
                                   "hain. Konsi kholun?" % app_name}
        if _app_norm in ("chrome", "google chrome"):
            steps, attempts = [], []
            vgui = visual_gui()
            verified = None
            try:
                if vgui is not None:
                    window = _visual_browser(
                        vgui, sleeper, runner, opener,
                        params.get("profile"), profiles, steps,
                        require_window=False)
                    attempts.append({
                        "name": "Google Chrome", "kind": "browser",
                        "method": "chrome-profile-or-exe",
                        "verified": bool(window), "error": ""})
                    verified = True if window else \
                        _verify_launched_app("chrome", window_backend,
                                             sleeper)
                else:
                    steps = _open_url_fast(
                        "https://www.google.com", params.get("profile"),
                        profiles, runner, opener, steps,
                        attempts=attempts)
                    verified = _verify_launched_app(
                        "chrome", window_backend, sleeper)
            except Exception as exc:
                attempts.append({
                    "name": "Google Chrome", "kind": "browser",
                    "method": "chrome-profile-or-exe", "verified": False,
                    "error": "%s: %s" % (type(exc).__name__, exc)})
                verified = False
            if verified is False:
                # Merged chain: installed shortcut/AppsFolder, phir
                # explorer URL/default browser. Har koshish record.
                try:
                    app, verified, more = _launch_installed_verified(
                        "chrome", apps=apps, opener=opener,
                        runner=runner, window_backend=window_backend,
                        sleeper=sleeper, launcher=launcher,
                        extra_candidates=[{"name": "chrome",
                                           "kind": "builtin"}])
                    attempts.extend(more)
                except Exception as exc:
                    attempts.append({
                        "name": "Google Chrome", "kind": "installed",
                        "method": "candidate-chain", "verified": False,
                        "error": "%s: %s" % (type(exc).__name__, exc)})
            if verified is False:
                steps = _open_url_fast(
                    "https://www.google.com", params.get("profile"),
                    profiles, runner, opener, steps, attempts=attempts)
                verified = _verify_launched_app(
                    "chrome", window_backend, sleeper)
            return {"ok": verified is not False, "visual": True,
                    "app": "Chrome", "verified": verified,
                    "steps": steps, "launch_attempts": attempts,
                    "message": _launch_result_message("Browser", verified)}
        try:
            app, steps = _visual_generic_app(
                params.get("app_id") or app_name,
                search=search, text=text, gui=gui,
                launcher=launcher, apps=apps, opener=opener,
                runner=runner, sleeper=sleeper,
                window_backend=window_backend)
        except ValueError as exc:
            site_key = APP_ALIASES.get(_norm_app_name(app_name),
                                       _norm_app_name(app_name))
            url = SITE_FALLBACKS.get(site_key) or \
                SITE_FALLBACKS.get(_norm_app_name(app_name))
            if url and not search and not text:
                attempts = [{"name": app_name, "kind": "installed",
                             "method": "candidate-chain",
                             "verified": False,
                             "error": "%s: %s" %
                             (type(exc).__name__, exc)}]
                steps = _open_url_fast(url, params.get("profile"),
                                       profiles, runner, opener, [],
                                       attempts=attempts)
                browser_verified = _verify_launched_app(
                    app_name, window_backend, sleeper)
                return {"ok": browser_verified is not False,
                        "visual": True, "fallback": True,
                        "verified": browser_verified, "url": url,
                        "steps": steps, "launch_attempts": attempts,
                        "message": _launch_result_message(
                            app_name.title(), browser_verified,
                            fallback=True)
                        if browser_verified is not False else
                        _launch_result_message(app_name.title(), False)}
            raise
        verified = app.get("verified") if not (search or text) else True
        attempts = list(app.get("launch_attempts") or [])
        if verified is False and not (search or text):
            site_key = APP_ALIASES.get(_norm_app_name(app_name),
                                       _norm_app_name(app_name))
            url = SITE_FALLBACKS.get(site_key) or \
                SITE_FALLBACKS.get(_norm_app_name(app_name))
            if url:
                steps = _open_url_fast(url, params.get("profile"),
                                       profiles, runner, opener, steps,
                                       attempts=attempts)
                browser_verified = _verify_launched_app(
                    app_name, window_backend, sleeper)
                return {"ok": browser_verified is not False,
                        "visual": True, "fallback": True,
                        "app": app["name"],
                        "verified": browser_verified, "url": url,
                        "steps": steps, "launch_attempts": attempts,
                        "message": _launch_result_message(
                            app_name.title(), browser_verified,
                            fallback=True)
                        if browser_verified is not False else
                        _launch_result_message(app_name.title(), False)}
        message = steps[-1]
        if not (search or text):
            message = _launch_result_message(app["name"], verified)
        return {"ok": verified is not False, "visual": True,
                "app": app["name"], "verified": verified,
                "steps": steps, "launch_attempts": attempts,
                "message": message}

    if action in ("close_app", "window_action", "running_apps",
                  "system_status", "brightness", "screenshot",
                  "organize_files", "create_folder", "workflow"):
        from aronic_core.operator import (
            AppController, SystemController, ToolRegistry,
            WorkflowExecutor)
        confirmed = bool(params.get("confirm"))
        if action == "running_apps":
            apps_now = AppController(window_backend).running_apps()
            return {"ok": True, "apps": apps_now,
                    "message": "Khuli apps: " + (", ".join(
                        a["name"] for a in apps_now) or "koi nahi")}
        if action in ("close_app", "window_action"):
            win_action = "close" if action == "close_app" else \
                _clean(params.get("window_action"), 20).lower()
            return AppController(window_backend).window_action(
                _clean(params.get("app"), 80), win_action,
                confirmed=confirmed)
        system = SystemController()
        if action == "system_status":
            return system.status()
        if action == "brightness":
            level = params.get("level")
            return system.brightness(
                level=int(level) if str(level).isdigit() else None,
                direction=_clean(params.get("direction"), 10) or None)
        if action == "screenshot":
            return system.screenshot()
        if action == "organize_files":
            return system.organize_files(
                _clean(params.get("folder"), 80) or "Downloads",
                dry_run=not confirmed, confirmed=confirmed)
        if action == "create_folder":
            return system.create_folder(
                _clean(params.get("name"), 80),
                _clean(params.get("folder"), 80) or "Documents")
        if action == "workflow":
            registry = _operator_registry(opener, runner, gui,
                                          launcher, apps, sleeper,
                                          profiles, window_backend)
            return WorkflowExecutor(registry).run(
                _clean(params.get("command"), 500),
                confirmed=confirmed)

    if action in ("press_key", "hotkey", "media_control",
                  "scroll_access", "type_access", "active_window",
                  "uia_inspect", "uia_click", "pc_info",
                  "services_status", "browser_open", "tray_status",
                  "installed_check"):
        # Jarvis-inspired access engine — sab whitelist, shell nahi
        from aronic_core import winaccess
        keys = winaccess.InputController(
            abort=lambda: keys.mouse_in_corner())
        if action == "press_key":
            return keys.press(_clean(params.get("key"), 20))
        if action == "hotkey":
            return keys.hotkey(_clean(params.get("hotkey"), 30))
        if action == "media_control":
            return keys.media(_clean(params.get("media"), 20))
        if action == "scroll_access":
            return keys.scroll(_clean(params.get("direction"), 10)
                               or "down", params.get("clicks") or 3)
        if action == "type_access":
            return keys.type_text(_clean(params.get("text"), 2000))
        if action == "active_window":
            from aronic_core.operator import AppController
            try:
                running = AppController(window_backend).running_apps()
            except Exception:
                running = []
            front = next((a for a in running if a.get("foreground")),
                         running[0] if running else None)
            if not front:
                return {"ok": False, "message":
                        "Malik, saamne wali window Windows par hi "
                        "dikh sakti hai."}
            return {"ok": True, "window": front,
                    "message": "Saamne %s khula hai Malik."
                               % front.get("name", "?")}
        if action == "uia_inspect":
            return winaccess.UIAccess().inspect()
        if action == "uia_click":
            return winaccess.UIAccess().click_element(
                _clean(params.get("element"), 120))
        if action == "pc_info":
            return winaccess.SystemAccess().pc_info()
        if action == "services_status":
            return winaccess.SystemAccess().service_status(
                _clean(params.get("service"), 40) or None)
        if action == "browser_open":
            return winaccess.BrowserAccess(
                runner=runner, opener=opener).open_url(
                _clean(params.get("url"), 500),
                incognito=bool(params.get("incognito")),
                new_window=bool(params.get("new_window")),
                preferred=_clean(params.get("browser"), 20) or None)
        if action == "tray_status":
            return winaccess.tray_status()
        if action == "installed_check":
            name = _clean(params.get("app"), 80)
            found = find_installed_app(name, apps)
            total = len(apps) if apps is not None else \
                len(scan_installed_apps())
            if found:
                return {"ok": True, "installed": True,
                        "app": found.get("name", name),
                        "message": "Haan Malik, %s installed hai "
                                   "(kul %d apps mili hain)."
                                   % (found.get("name", name), total)}
            return {"ok": True, "installed": False,
                    "message": "Nahi Malik, %s installed nahi mili "
                               "(kul %d apps check ki hain)."
                               % (name, total)}

    if action == "volume":
        direction = _clean(params.get("direction"), 10).lower()
        if direction not in ("up", "down", "mute"):
            raise ValueError("volume direction ghalat hai")
        _spawn_detached(_volume_command(direction), runner=runner)
        label = {"up": "Awaz barha di hai.", "down": "Awaz kam kar di hai.",
                 "mute": "Awaz band/on kar di hai."}[direction]
        return {"ok": True, "message": label}

    raise ValueError("action allowed nahi hai: %s" % action)  # unreachable



# -------------------------------------- settings hamesha save (backup)
# Keys/memory/settings sirf browser localStorage mein hon to port ya
# profile badalne se ghayab lag sakti hain. Is liye ek backup file
# %APPDATA%\ARONIC AI\settings.json mein bhi rehti hai: app khulte
# hi wahan se load, badlao par wahan save. CLEAN-OLD isay nahi chherta.
SETTINGS_BACKUP_KEYS_PREFIX = "aronic-"
SETTINGS_BACKUP_SKIP = {"aronic-gemini-reply-cache",
                        "aronic-gemini-cooldowns", "aronic-pin",
                        # Professional: API keys plaintext backup mein
                        # kabhi nahi; OS keyring unka ghar hai.
                        "aronic-gemini-key"}


def settings_backup_path():
    override = os.environ.get("ARONIC_SETTINGS_BACKUP")
    if override:
        return override
    appdata = os.environ.get("APPDATA")
    base = os.path.join(appdata, "ARONIC AI") if appdata else \
        os.path.join(os.path.expanduser("~"), ".aronic-ai")
    return os.path.join(base, "settings.json")


_settings_backup_lock = threading.Lock()


def load_settings_backup(path=None):
    candidates = [path or settings_backup_path()]
    if path is None:
        candidates += [
            os.path.join(os.path.expanduser("~"), ".aronic-ai",
                         "settings.json"),
            os.path.join(HERE, "settings.json"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""),
                         "ARONIC AI", "settings.json")]
    for cand in candidates:
        if not cand or not os.path.exists(cand):
            continue
        try:
            return _load_settings_file(cand)
        except Exception:
            continue
    return {}


def _load_settings_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        items = data.get("items") if isinstance(data, dict) else None
        if isinstance(items, dict):
            # Sirf asal string values — None/number ko "None" bana kar
            # restore karna settings kharab kar deta tha
            from aronic_core.professional import is_secret_setting
            return {k: v for k, v in items.items()
                    if isinstance(k, str) and isinstance(v, str)
                    and k.startswith(SETTINGS_BACKUP_KEYS_PREFIX)
                    and k not in SETTINGS_BACKUP_SKIP
                    and not is_secret_setting(k)}
    except Exception:
        pass
    return {}


def save_settings_backup(items, path=None, deleted=None):
    """Sirf aronic- wali settings, atomic likhai, purani file mehfooz.

    Purani backup se MERGE hota hai, replace nahi — nayi build/port
    par khaali localStorage se ek save purani keys mita sakta tha.
    Jo cheez Malik ne khud delete ki ho wo deleted list se hatti hai,
    warna delete ki hui key/memory wapis aa jati thi.
    """
    if not isinstance(items, dict):
        items = {}
    # Threading server hai: do save saath ayen to load-merge-write
    # ki race mein ek ki keys ur sakti thi — lock lazmi hai
    with _settings_backup_lock:
        clean = load_settings_backup(path)
        for k, v in items.items():
            k = str(k)
            # Bohat bari value kaat kar likhne se JSON (memory)
            # adhoora ho jata tha; kaatne ki bajaye wo value chhoro,
            # purani sahi value backup mein mehfooz rahegi
            from aronic_core.professional import is_secret_setting
            if (k.startswith(SETTINGS_BACKUP_KEYS_PREFIX)
                    and k not in SETTINGS_BACKUP_SKIP
                    and not is_secret_setting(k)
                    and isinstance(v, str) and len(v) <= 200000):
                clean[k] = v
        for key in (deleted or []):
            key = str(key)
            if key.startswith(SETTINGS_BACKUP_KEYS_PREFIX):
                clean.pop(key, None)
        target = path or settings_backup_path()
        os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target) or ".",
                                   suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "items": clean}, f,
                          ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, target)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return clean



def clear_settings_backup(path=None):
    """Reset: backup file khaali kar do (reinstall par purani
    settings isiliye wapis ati hain ke ye file rehti hai — Malik
    khud Reset dabaye tab hi saaf ho, warna hamesha mehfooz)."""
    with _settings_backup_lock:
        target = path or settings_backup_path()
        os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target) or ".",
                                   suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "items": {}}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, target)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return {}


# ------------------------------------------------- roz ke kaam (extra)
FILE_SEARCH_DIRS = ("Downloads", "Documents", "Desktop")


def _search_roots():
    home = os.path.expanduser("~")
    return [os.path.join(home, d) for d in FILE_SEARCH_DIRS]


def search_files(query, roots=None, limit=20):
    """Downloads/Documents/Desktop mein naam se file dhoondo.

    Sirf yehi teen folders — poora PC scan nahi hota.
    """
    q = _clean(query, 100).lower()
    if len(q) < 2:
        raise ValueError("file ka naam thora saaf batao")
    results = []
    for root in (roots if roots is not None else _search_roots()):
        if not os.path.isdir(root):
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            depth = dirpath[len(root):].count(os.sep)
            if depth > 3:
                dirnames[:] = []
                continue
            for name in filenames:
                if q in name.lower():
                    full = os.path.join(dirpath, name)
                    try:
                        size = os.path.getsize(full)
                    except OSError:
                        size = 0
                    results.append({"name": name, "path": full,
                                    "folder": os.path.basename(root),
                                    "size": size})
                    if len(results) >= limit:
                        return results
    return results


def open_file(path, opener=None, roots=None):
    """Sirf whitelist folders ke andar wali file kholo."""
    real = os.path.realpath(str(path or ""))
    allowed = [os.path.realpath(r) for r in
               (roots if roots is not None else _search_roots())]
    if not any(real == r or real.startswith(r + os.sep) for r in allowed):
        raise ValueError("ye file allowed folders se bahir hai")
    if not os.path.isfile(real):
        raise ValueError("file nahi mili")
    if opener is not None:
        opener(real)
    elif platform.system() == "Windows":
        os.startfile(real)  # noqa: S606 - whitelist check ho chuka
    else:
        subprocess.Popen(["xdg-open", real])
    return {"ok": True, "message": "%s khol di hai."
            % os.path.basename(real)}


def system_info():
    """Battery/CPU/RAM — psutil ho to asal numbers, warna bunyadi info."""
    info = {"ok": True, "system": platform.system(),
            "cpu_cores": os.cpu_count()}
    try:
        import psutil
        info["cpu_percent"] = psutil.cpu_percent(interval=0.2)
        info["ram_percent"] = psutil.virtual_memory().percent
        battery = psutil.sensors_battery()
        if battery is not None:
            info["battery_percent"] = round(battery.percent)
            info["charging"] = bool(battery.power_plugged)
    except Exception:
        info["note"] = "Asal battery/CPU numbers ke liye: pip install psutil"
    try:
        from aronic_core.operator import SystemController
        extra = SystemController().status()
        for key in ("disk_free_gb", "disk_total_gb", "disk_percent",
                    "wifi", "bluetooth"):
            if key in extra:
                info[key] = extra[key]
    except Exception:
        pass
    return info


NEWS_FEEDS = {
    "urdu": "https://feeds.bbci.co.uk/urdu/rss.xml",
    "world": "https://feeds.bbci.co.uk/news/world/rss.xml",
}


def fetch_news(feed="urdu", fetcher=None, limit=5):
    """BBC RSS headlines — sirf yehi do fixed feeds, koi arbitrary URL nahi."""
    if feed not in NEWS_FEEDS:
        raise ValueError("ye news feed allowed nahi hai")
    url = NEWS_FEEDS[feed]
    if fetcher is not None:
        raw = fetcher(url)
    else:
        req = urllib.request.Request(url, headers={"User-Agent": "ARONIC"})
        with urllib.request.urlopen(req, timeout=8) as res:
            raw = res.read()
    root = ET.fromstring(raw)
    titles = []
    for item in root.iter("item"):
        title = item.findtext("title")
        if title:
            titles.append(title.strip())
        if len(titles) >= limit:
            break
    return titles


POWER_ACTIONS = {"lock", "sleep", "hibernate", "signout",
                 "restart", "shutdown",
                 "cancel_shutdown"}


def perform_power(action, confirm=False, runner=None):
    """Lock/sleep/restart/shutdown — confirm ke baghair kabhi nahi."""
    if action not in POWER_ACTIONS:
        raise ValueError("ye power action allowed nahi hai")
    # Cancel khud ek wazeh hukm hai — us par dobara confirm nahi,
    # warna 3 second guzar jayenge. Baqi sab par confirm lazmi hai.
    if not confirm and action != "cancel_shutdown":
        raise ValueError("pehle confirm karo")
    system = platform.system()
    if system == "Windows":
        cmd = {
            "lock": ["rundll32.exe", "user32.dll,LockWorkStation"],
            "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState",
                      "0,1,0"],
            "hibernate": ["shutdown", "/h"],
            "signout": ["shutdown", "/l"],
            "restart": ["shutdown", "/r", "/f", "/t", "3"],
            "shutdown": ["shutdown", "/s", "/f", "/t", "3"],
            "cancel_shutdown": ["shutdown", "/a"],
        }[action]
    else:
        cmd = {
            "lock": ["loginctl", "lock-session"],
            "sleep": ["systemctl", "suspend"],
            "hibernate": ["systemctl", "hibernate"],
            "signout": ["loginctl", "terminate-session", "self"],
            "restart": ["systemctl", "reboot"],
            "shutdown": ["systemctl", "poweroff"],
            "cancel_shutdown": ["shutdown", "-c"],
        }[action]
    def _run(command):
        if runner is not None:
            return runner(command)
        if action in ("shutdown", "restart", "cancel_shutdown"):
            # shutdown.exe foran jawab deta hai — exit code check
            # karo, warna jhooti "ho gaya" khabar jati thi
            return subprocess.run(command, timeout=10,
                                  capture_output=True)
        return subprocess.Popen(command)

    _visual_log("Power action: %s cmd=%r" % (action, cmd))
    result = _run(cmd)
    if getattr(result, "returncode", 0) and \
            action in ("shutdown", "restart") and \
            system == "Windows":
        # Pehle se shutdown scheduled ho to naya hukm fail ho jata
        # tha aur laptop band hi nahi hota tha — purana cancel
        # karke foran dobara chalao
        _visual_log("Power fail (code %s), cancel karke dobara "
                    "try kar raha hon."
                    % getattr(result, "returncode", "?"))
        try:
            _run(["shutdown", "/a"])
        except Exception:
            pass
        result = _run(cmd)
    if getattr(result, "returncode", 0):
        _visual_log("Power action fail: %s code=%s"
                    % (action, result.returncode))
        raise ValueError(
            "Malik, ye power kaam nahi hua (code %s) — laptop "
            "band nahi hua. Dobara bolo, main phir koshish "
            "karunga. Tafseel visual.log mein hai."
            % result.returncode)
    label = {"lock": "PC lock kar diya hai.",
             "sleep": "PC sleep par ja raha hai.",
             "hibernate": "PC hibernate ho raha hai.",
             "signout": "Sign out ho raha hai Malik.",
             "restart": "Laptop 3 second mein restart ho raha hai. "
                        "Rokna ho to bolo: shutdown cancel karo.",
             "shutdown": "Laptop 3 second mein band ho raha hai. "
                         "Rokna ho to bolo: shutdown cancel karo.",
             "cancel_shutdown": "Shutdown cancel kar diya hai Malik, "
                                "laptop band nahi hoga."}[action]
    return {"ok": True, "message": label,
            "countdown": 3 if action in ("restart", "shutdown") else 0}

# Server config/security: aronic_core.server_security (re-export, compat)
from aronic_core.server_security import (  # noqa: F401,E402
    ServerConfig, _host_allowed, _origin_allowed, check_pin, lan_ip,
    qr_svg)

# ------------------------------------------------------------------
# ARONIC core (aronic_core package) — plan preview + adapter status.
# Preview executes NOTHING: it shows intent, steps and which steps
# need confirmation, so the dashboard (and tests) can inspect the
# planner/permissions without touching the desktop or any account.
# ------------------------------------------------------------------
def _core_audit_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "ARONIC AI") if os.environ.get("APPDATA") \
        else os.path.join(base, ".aronic-ai")
    return os.path.join(folder, "core-audit.jsonl")


def core_plan(command):
    """Command ka plan banao — execute kuch nahi hota."""
    command = str(command or "").strip()
    if not command:
        raise ValueError("command khaali hai")
    if len(command) > 2000:
        raise ValueError("command bohat lamba hai")
    from aronic_core.planner import build_plan
    plan = build_plan(command)
    try:
        from aronic_core.audit import AuditLog
        AuditLog(_core_audit_path()).record(
            "plan_preview", command=command,
            steps=len(plan.steps),
            needs_confirmation=plan.needs_confirmation)
    except Exception:
        pass  # audit na likha jaye to plan phir bhi mile
    return {"ok": True, "executed": False, "plan": plan.to_dict()}


def core_status():
    """Adapters ki asal availability — jo nahi hai, saaf batao."""
    adapters = {}
    try:
        from aronic_core import __version__ as core_version
    except Exception:
        core_version = "unknown"
    try:
        from aronic_core.adapters import (
            BrowserAdapter, DesktopAdapter, ServicesAdapter,
            WhatsAppAdapter, YouTubeAdapter)
        desktop = DesktopAdapter()
        adapters = {
            "desktop": desktop.status().to_dict()
                if hasattr(desktop, "status") else {"status": "unknown"},
            "browser": {"status": "ok"},
            "youtube": {"status": "ok",
                        "note": "search khulta hai; play browser/visual "
                                "automation se hota hai"},
            "whatsapp": {"status": "needs_login",
                         "note": "WhatsApp login + contact tasdeeq lazmi; "
                                 "uncertain contact par message nahi jata"},
            "services": {"status": "needs_login",
                         "note": "Fiverr/Upwork/LinkedIn/Gmail/Drive/Docs/"
                                 "Sheets/Calendar official sites khultay "
                                 "hain; account ke andar ka kaam login ke "
                                 "baad hi hoga"},
        }
        _ = (BrowserAdapter, ServicesAdapter, WhatsAppAdapter,
             YouTubeAdapter)
    except Exception as exc:
        adapters = {"core": {"status": "error", "note": str(exc)}}
    history = []
    try:
        from aronic_core.audit import AuditLog
        history = AuditLog(_core_audit_path()).recent(20)
    except Exception:
        history = []
    return {"ok": True, "version": core_version, "platform": sys.platform,
            "adapters": adapters, "history": history,
            "permission_gates": ["whatsapp_send", "email_send",
                                 "file_delete", "purchase",
                                 "security_settings", "power"]}


# ------------------------------------------------------------------
# ARONIC AI: memory, plugins, tasks, stop, health (PIN protected)
# ------------------------------------------------------------------
_v4_state = {}

def _v4_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "ARONIC AI") if os.environ.get("APPDATA") \
        else os.path.join(base, ".aronic-ai")
    os.makedirs(folder, exist_ok=True)
    return folder

def _v4_memory():
    if "memory" not in _v4_state:
        from aronic_core.context_memory import ContextMemory
        _v4_state["memory"] = ContextMemory(os.path.join(_v4_dir(), "memory-v4.json"))
    return _v4_state["memory"]

def _v4_plugins():
    if "plugins" not in _v4_state:
        from aronic_core.plugin_loader import PluginManager
        mgr = PluginManager(os.path.join(HERE, "plugins"))
        mgr.load_all_enabled()
        _v4_state["plugins"] = mgr
    return _v4_state["plugins"]

def _v4_tasks():
    if "tasks" not in _v4_state:
        from aronic_core.tasks import TaskManager
        from aronic_core.permissions import PermissionManager
        from aronic_core.recovery import CheckpointStore
        from aronic_core.audit import AuditLog
        saved_tier = load_settings_backup().get("aronic-trust-tier")
        perms = PermissionManager(
            trust_tier=saved_tier if saved_tier else "workspace")
        _v4_state["permissions"] = perms
        def executor(step):
            # Brain adapters se asal kaam; plan step ko brain handle karta hai
            from aronic_core.brain import AronicBrain
            brain = _v4_state.setdefault("brain", AronicBrain(permissions=perms))
            return brain._run_step(step.description or step.action, step, False)
        _v4_state["tasks"] = TaskManager(
            executor, permissions=perms,
            checkpoints=CheckpointStore(os.path.join(_v4_dir(), "checkpoints.json")),
            audit=AuditLog(_core_audit_path()))
    return _v4_state["tasks"]

def _v4_permissions():
    _v4_tasks()
    return _v4_state["permissions"]

def _v4_approvals():
    if "approvals" not in _v4_state:
        from aronic_core.ultimate import ApprovalManager
        _v4_state["approvals"] = ApprovalManager()
    return _v4_state["approvals"]

def _v4_agent():
    if "agent" not in _v4_state:
        from aronic_core.ultimate import AgentManager
        from aronic_core.audit import AuditLog
        _v4_tasks()  # permissions + brain executor tayyar
        def executor(step):
            if getattr(step, "tool", "") == "connector":
                # AgentManager already consumed the per-action approval
                # token for sensitive steps before calling executor.
                return _v5_workstation().agent_execute(
                    step, approved=bool(
                        getattr(step, "requires_confirmation", False)))
            from aronic_core.brain import AronicBrain
            brain = _v4_state.setdefault(
                "brain", AronicBrain(permissions=_v4_permissions()))
            return brain._run_step(step.description or step.action,
                                   step, True)
        def plan_builder(goal):
            plan = _v5_workstation().agent_plan_steps(goal)
            if plan is not None:
                return plan
            from aronic_core.planner import build_plan
            return build_plan(goal)
        _v4_state["agent"] = AgentManager(
            executor, state_dir=_v4_dir(), plan_builder=plan_builder,
            permissions=_v4_permissions(), approvals=_v4_approvals(),
            audit=AuditLog(_core_audit_path()))
    return _v4_state["agent"]

def _v4_organizer():
    if "organizer" not in _v4_state:
        from aronic_core.ultimate import FileOrganizer
        _v4_state["organizer"] = FileOrganizer(
            _search_roots(),
            log_path=os.path.join(_v4_dir(), "organizer-log.json"))
    return _v4_state["organizer"]

def _v4_backup():
    if "backup" not in _v4_state:
        from aronic_core.ultimate import BackupManager
        _v4_state["backup"] = BackupManager(
            os.path.join(_v4_dir(), "backups"), {
                "memory-v4.json": os.path.join(_v4_dir(), "memory-v4.json"),
                "agent-history.json": os.path.join(
                    _v4_dir(), "agent-history.json"),
                "settings-backup.json": settings_backup_path(),
                "plugins-state.json": os.path.join(
                    HERE, "plugins", "plugins-state.json"),
            })
    return _v4_state["backup"]

def _v4_usage():
    if "usage" not in _v4_state:
        from aronic_core.ultimate import UsageTracker
        _v4_state["usage"] = UsageTracker(
            os.path.join(_v4_dir(), "usage.json"))
    return _v4_state["usage"]

def _v5_workstation():
    if "workstation" not in _v4_state:
        from aronic_core.workstation import Workstation
        _v4_state["workstation"] = Workstation(_v4_dir())
    return _v4_state["workstation"]


def _beta_vision():
    if "vision" not in _v4_state:
        from aronic_core.beta import VisionService
        _v4_state["vision"] = VisionService(
            provider_mode=_provider_registry().config.get("mode", "local"))
    _v4_state["vision"].provider_mode = \
        _provider_registry().config.get("mode", "local")
    return _v4_state["vision"]

def _beta_operator():
    if "operator" not in _v4_state:
        from aronic_core.beta import ComputerOperator
        from aronic_core.audit import AuditLog
        _v4_state["operator"] = ComputerOperator(
            state_dir=_v4_dir(), roots=_search_roots(),
            executor=lambda action, args: perform_action(action, args),
            approvals=_v4_approvals(),
            audit=AuditLog(_core_audit_path()),
            file_search=lambda q: search_files(q))
    return _v4_state["operator"]

def _beta_marketplace():
    if "marketplace" not in _v4_state:
        from aronic_core.beta import LocalMarketplace
        _v4_state["marketplace"] = LocalMarketplace(
            _v4_plugins(), os.path.join(HERE, "marketplace"),
            approvals=_v4_approvals())
    return _v4_state["marketplace"]

def _final_services():
    if "final" not in _v4_state:
        from aronic_core.final import (DocumentSuite, ResearchEngine,
                                       WorkflowBuilder, TaskEngine,
                                       MemoryVault, ReminderCenter)
        _v4_state["final"] = {
            "documents": DocumentSuite(), "research": ResearchEngine(),
            "workflows": WorkflowBuilder(_v4_dir()),
            "tasks": TaskEngine(_v4_dir()),
            "memory": MemoryVault(_v4_dir()),
            "reminders": ReminderCenter(_v4_dir())}
    return _v4_state["final"]

def _credential_store():
    if "credentials" not in _v4_state:
        from aronic_core.credentials import CredentialStore
        _v4_state["credentials"] = CredentialStore(
            vault_dir=_v4_dir())
    return _v4_state["credentials"]


def _remote_sessions():
    if "sessions" not in _v4_state:
        from aronic_core.professional import RemoteSessions
        _v4_state["sessions"] = RemoteSessions()
    return _v4_state["sessions"]


def _professional(action, data, config):
    """Professional edition endpoint logic (PIN protected by caller).

    Secret values are only returned for action=get_gemini_keys to the
    already PIN/local-authorized dashboard, which needs them in
    memory to call Gemini; they are never logged or backed up.
    """
    from aronic_core import professional as pro
    store = _credential_store()
    if action == "status":
        return pro.readiness(
            lan=config.lan, tls=getattr(config, "tls", False),
            keyring_available=store.available(),
            sessions_active=_remote_sessions().active())
    if action == "migrate_credentials":
        items = data.get("items") or {}
        if not isinstance(items, dict):
            raise ValueError("items object chahiye")
        report = pro.migrate_secret_settings(items, store)
        # Purani plaintext backup file mein bhi key ho to wahan se
        # migrate karke file saaf karo (keyring ho tab hi delete).
        try:
            with open(settings_backup_path(), encoding="utf-8") as fh:
                raw = (json.load(fh) or {}).get("items") or {}
        except Exception:
            raw = {}
        old = {k: v for k, v in raw.items()
               if k in pro.SECRET_SETTING_KEYS and isinstance(v, str)}
        if old and store.persistent_available():
            pro.migrate_secret_settings(old, store)
            save_settings_backup({}, deleted=list(old))
            report["backup_cleaned"] = len(old)
        return {"ok": report["ok"], **report}
    if action == "get_gemini_keys":
        keys = store.get("gemini_api_keys") or ""
        return {"ok": True, "keys": keys,
                "saved": bool(keys),
                "masked": ("••••" + keys[-4:]) if len(keys) >= 4 else "",
                "keyring_available": store.available(),
                "stored": store.storage_backend()}
    if action == "set_gemini_keys":
        keys = str(data.get("keys") or "").strip()
        if not keys:
            raise ValueError("key khaali hai")
        if not store.persistent_available():
            return {"ok": False, "pending": 1,
                    "keyring_available": False,
                    "note": "Mehfooz jagah nahi mili; key sirf is "
                            "session ki memory mein rahegi."}
        store.set("gemini_api_keys", keys)
        # Likh kar wapis parho — save ka dawa tab hi jab asal mein ho
        if store.get("gemini_api_keys") != keys:
            return {"ok": False, "pending": 1,
                    "note": "Key save verify nahi hui."}
        return {"ok": True, "stored": store.storage_backend(),
                "saved": True, "masked": "••••" + keys[-4:]}
    if action == "clear_gemini_keys":
        try:
            store.delete("gemini_api_keys")
        except Exception:
            pass
        return {"ok": True, "cleared": True}
    if action == "set_cloud_key":
        key = str(data.get("key") or "").strip()
        if not key:
            raise ValueError("key khaali hai")
        store.set("cloud_api_key", key)
        return {"ok": store.get("cloud_api_key") == key,
                "stored": store.storage_backend(), "saved": True,
                "masked": "••••" + key[-4:]}
    if action == "clear_cloud_key":
        try:
            store.delete("cloud_api_key")
        except Exception:
            pass
        return {"ok": True, "cleared": True}
    if action == "persistence_status":
        return {"ok": True,
                "settings_path": settings_backup_path(),
                "settings_saved": bool(load_settings_backup()),
                "gemini_saved": bool(store.get("gemini_api_keys")),
                "cloud_saved": bool(store.get("cloud_api_key")),
                "stored": store.storage_backend(),
                "keyring_available": store.available()}
    if action == "memory_summary":
        mem = _v4_memory()
        return {"ok": True, **mem.summarize(),
                "dedup": mem.dedup()}
    if action == "conversation_summary":
        return pro.summarize_conversation(data.get("messages") or [])
    if action == "revoke_sessions":
        return {"ok": True,
                "revoked": _remote_sessions().revoke_all()}
    raise ValueError("professional action theek nahi: %s" % action)


def _csrf_tokens():
    if "csrf" not in _v4_state:
        from aronic_core.ultimate_pro import CsrfTokens
        _v4_state["csrf"] = CsrfTokens()
    return _v4_state["csrf"]


def _pairing():
    if "pairing" not in _v4_state:
        from aronic_core.ultimate_pro import PairingManager
        _v4_state["pairing"] = PairingManager()
    return _v4_state["pairing"]


def _tool_registry():
    if "tools" not in _v4_state:
        from aronic_core.ultimate_pro import ToolRegistry
        reg = ToolRegistry()
        reg.register(
            "memory_search", "Yaad mein maloomat dhoondo",
            lambda q="": _v4_memory().search(q, limit=8),
            schema={"q": {"type": "string", "required": True,
                          "max_length": 500}},
            permission="safe", keywords=("yaad", "memory", "dhoondo",
                                         "search", "remember"))
        reg.register(
            "memory_remember", "Nayi baat yaad rakho",
            lambda text="", category="general": _v4_memory().remember(
                text, category=category),
            schema={"text": {"type": "string", "required": True,
                             "max_length": 2000},
                    "category": {"type": "string", "max_length": 60}},
            permission="normal", keywords=("yaad rakho", "remember",
                                           "note kar"))
        reg.register(
            "system_status", "System aur memory ki halat",
            lambda: {"memory": _v4_memory().stats(),
                     "plugins": len(_v4_plugins().list())},
            schema={}, permission="safe",
            keywords=("status", "system", "halat", "health"))
        reg.register(
            "plugin_list", "Plugins ki list aur halat",
            lambda: _v4_plugins().list(), schema={},
            permission="safe", keywords=("plugin", "marketplace"))
        _v4_state["tools"] = reg
    return _v4_state["tools"]


def _parallel_workflows():
    if "parallel_workflows" not in _v4_state:
        from aronic_core.ultimate_pro import ParallelWorkflowRunner
        _v4_state["parallel_workflows"] = ParallelWorkflowRunner(
            os.path.join(_v4_dir(), "parallel-workflows.json"))
    return _v4_state["parallel_workflows"]


def _operator_checkpoints():
    if "operator_checkpoints" not in _v4_state:
        from aronic_core.ultimate_pro import CheckpointStore
        _v4_state["operator_checkpoints"] = CheckpointStore(
            os.path.join(_v4_dir(), "operator-checkpoints.json"))
    return _v4_state["operator_checkpoints"]


def _ultimate_pro(action, data, config, client_ip):
    """Ultimate Professional endpoint (PIN + CSRF protected by caller)."""
    from aronic_core import ultimate_pro as up
    local = client_ip in ("127.0.0.1", "::1")
    if action == "status":
        return {"ok": True, **up.security_status(
            lan=config.lan, tls=getattr(config, "tls", False),
            keyring_available=_credential_store().available()),
            "pairing": _pairing().status(),
            "tools": _tool_registry().describe()}
    if action == "pairing_create":
        if not local:
            raise PermissionError(
                "pairing code sirf PC wali screen se banta hai")
        return {"ok": True, **_pairing().create()}
    if action == "pairing_redeem":
        result = _pairing().redeem(data.get("code"))
        if result.get("ok"):
            result["_set_session"] = _remote_sessions().issue()
        return result
    if action == "tools":
        return {"ok": True, "tools": _tool_registry().describe()}
    if action == "tool_select":
        return {"ok": True, "candidates": _tool_registry().select(
            data.get("intent") or "")}
    if action == "tool_execute":
        return _tool_registry().execute(
            data.get("tool"), data.get("args") or {},
            approved=bool(data.get("approved")))
    if action == "uncertainty":
        return {"ok": True, **up.uncertainty_report(
            data.get("claims") or [], data.get("evidence") or [])}
    if action == "memory_export":
        return {"ok": True, "export": up.memory_export(
            _v4_memory().all())}
    if action == "memory_import":
        checked = up.memory_import(data.get("data"))
        imported = 0
        for item in checked["items"]:
            if item.get("injection_flag"):
                continue  # flagged lines kabhi yaad nahi banti
            _v4_memory().remember(item["text"],
                                  category=item["category"],
                                  importance=item["importance"])
            imported += 1
        return {"ok": True, "imported": imported,
                "flagged_skipped": checked["flagged"],
                "rejected": checked["rejected"]}
    if action == "memory_guard":
        items = _v4_memory().search(data.get("q") or "", limit=8)
        return {"ok": True, **up.guard_memory_for_prompt(items)}
    if action == "diagnostics_export":
        return {"ok": True, "diagnostics": up.diagnostics_export({
            "professional": _professional("status", {}, config),
            "security": up.security_status(
                lan=config.lan, tls=getattr(config, "tls", False),
                keyring_available=_credential_store().available()),
            "memory": _v4_memory().stats(),
            "plugins": _v4_plugins().list()})}
    if action == "workflow_create":
        return {"ok": True, "run": _parallel_workflows().create(
            data.get("name"), data.get("steps") or [])}
    if action == "workflow_run":
        return {"ok": True, "run": _parallel_workflows().run(
            data.get("run_id"), data.get("approved_steps") or ())}
    if action == "workflow_cancel":
        return {"ok": True, "run": _parallel_workflows().cancel(
            data.get("run_id"))}
    if action == "workflow_list":
        return {"ok": True, "runs": _parallel_workflows().list()}
    if action == "checkpoint_save":
        return _operator_checkpoints().save(
            data.get("key") or "operator", data.get("state") or {})
    if action == "checkpoint_load":
        return {"ok": True, "state": _operator_checkpoints().load(
            data.get("key") or "operator")}
    if action == "checkpoint_list":
        return {"ok": True, "keys": _operator_checkpoints().list()}
    if action == "screenshot_compare":
        import base64
        before = base64.b64decode(str(data.get("before") or ""),
                                  validate=False)
        after = base64.b64decode(str(data.get("after") or ""),
                                 validate=False)
        return {"ok": True, **up.screenshot_compare(before, after)}
    if action == "coord_normalize":
        return {"ok": True, **up.normalize_coord(
            float(data.get("x") or 0), float(data.get("y") or 0),
            float(data.get("width") or 0),
            float(data.get("height") or 0))}
    if action == "db_integrity":
        folder = _v4_dir()
        reports = {}
        for name in sorted(os.listdir(folder)):
            if name.endswith((".db", ".sqlite", ".sqlite3")):
                reports[name] = up.sqlite_integrity(
                    os.path.join(folder, name))
        return {"ok": True, "databases": reports,
                "note": "JSON state files alag se atomic likhi jati hain."
                if not reports else ""}
    if action == "backup_encrypt":
        payload = json.dumps(up.memory_export(_v4_memory().all()),
                             ensure_ascii=False).encode("utf-8")
        return {"ok": True, "backup": up.encrypt_backup(
            payload, data.get("passphrase") or "")}
    if action == "backup_decrypt":
        raw = up.decrypt_backup(data.get("backup") or {},
                                data.get("passphrase") or "")
        return {"ok": True, "data": json.loads(raw.decode("utf-8"))}
    if action == "plugin_integrity":
        mgr = _v4_plugins()
        mgr.discover()
        name = str(data.get("name") or "").lower()
        if name not in mgr.manifests:
            raise KeyError("Unknown plugin: %s" % name)
        return {"ok": True, "plugin": name,
                "sha256": up.plugin_integrity_hash(
                    mgr.manifests[name]["_folder"])}
    raise ValueError("ultimate-pro action theek nahi: %s" % action)


def _provider_registry():
    if "providers" not in _v4_state:
        from aronic_core.providers import ProviderRegistry
        cfg={}
        for cand in (os.path.join(_v4_dir(), "provider.json"),
                     os.path.join(os.path.expanduser("~"),
                                  ".aronic-ai", "provider.json"),
                     os.path.join(HERE, "provider.json")):
            try:
                with open(cand) as fh:
                    cfg = json.load(fh)
                break
            except Exception:
                continue
        _v4_state["providers"]=ProviderRegistry(
            cfg, credential_store=_credential_store())
    return _v4_state["providers"]

def _workflow_library():
    if "workflows" not in _v4_state:
        from aronic_core.alpha import WorkflowLibrary
        _v4_state["workflows"]=WorkflowLibrary(os.path.join(_v4_dir(),"workflows.json"))
    return _v4_state["workflows"]
def _memory_settings():
    if "memory_settings" not in _v4_state:
        from aronic_core.alpha import MemorySettings
        _v4_state["memory_settings"]=MemorySettings(
            os.path.join(_v4_dir(),"memory-settings.json"),_v4_memory())
    return _v4_state["memory_settings"]
def _save_provider_config():
    reg = _provider_registry()
    target = os.path.join(_v4_dir(), "provider.json")
    fd, tmp = tempfile.mkstemp(dir=_v4_dir(), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(reg.config, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

_rate_limiter=None
def _rate_ok(key):
    global _rate_limiter
    if _rate_limiter is None:
        from aronic_core.ratelimit import RateLimiter
        _rate_limiter=RateLimiter(limit=180,window=60)
    return _rate_limiter.allow(key)

def _nextgen(action, data):
    """Next-gen UI backend: conversations/notifications/system metrics."""
    from aronic_core.nextgen import (ConversationStore, NotificationStore,
                                     system_metrics)
    if "conversations" not in _v4_state:
        _v4_state["conversations"] = ConversationStore(
            os.path.join(_v4_dir(), "conversations.json"))
        _v4_state["notifications"] = NotificationStore(
            os.path.join(_v4_dir(), "notifications.json"))
    conv, notes = _v4_state["conversations"], _v4_state["notifications"]
    cid = str(data.get("id") or "")
    if action == "conv_create":
        return {"ok": True, "conversation": conv.create(data.get("title"))}
    if action == "conv_list":
        return {"ok": True, "conversations": conv.list(
            data.get("q") or "", bool(data.get("include_archived")))}
    if action == "conv_get":
        return {"ok": True, "conversation": conv.get(cid)}
    if action == "conv_append":
        return {"ok": True, "conversation": conv.append(
            cid, str(data.get("role") or ""), data.get("text"))}
    if action == "conv_rename":
        return {"ok": True, "conversation": conv.rename(
            cid, data.get("title"))}
    if action == "conv_pin":
        return {"ok": True, "conversation": conv.set_flag(
            cid, "pinned", data.get("value", True))}
    if action == "conv_archive":
        return {"ok": True, "conversation": conv.set_flag(
            cid, "archived", data.get("value", True))}
    if action == "conv_delete":
        return {"ok": True, **conv.delete(cid)}
    if action == "conv_export":
        return {"ok": True, **conv.export(cid)}
    if action == "notify_add":
        return {"ok": True, "notification": notes.add(
            str(data.get("kind") or "info"), data.get("text"))}
    if action == "notify_list":
        return {"ok": True, **notes.list(bool(data.get("unread_only")))}
    if action == "notify_read":
        return {"ok": True, **notes.mark_read(cid or None)}
    if action == "notify_clear":
        return {"ok": True, **notes.clear()}
    if action == "system":
        return {"ok": True, "system": system_metrics(HERE)}
    raise ValueError("nextgen action theek nahi: %s" % action)



def v4_status():
    import shutil
    mem = _v4_memory()
    from aronic_core.ultimate import system_health
    health = system_health(HERE)
    health["disk_free_gb"] = (health.get("storage") or {}).get("free_gb")
    health["whisper"] = whisper_available()
    try:
        _v4_backup().run_scheduled_if_due()
    except Exception:
        pass
    return {"ok": True, "version": "4.0.0", "name": "ARONIC AI",
            "preferred_model": OLLAMA_PREFERRED_MODEL,
            "memory": mem.stats(),
            "plugins": _v4_plugins().list(),
            "tasks": _v4_tasks().list()[-5:],
            "agent_tasks": _v4_agent().list(5),
            "stopped": _v4_agent().stopped,
            "pending_approvals": _v4_approvals().pending(),
            "trust_tier": _v4_permissions().trust_tier,
            "usage": _v4_usage().status(),
            "backups": _v4_backup().list()[:5],
            "provider": _provider_registry().public_config(),
            "platform": __import__("aronic_core.platform_info",
                fromlist=["platform_info"]).platform_info(),
            "health": health}


class AronicHandler(http.server.SimpleHTTPRequestHandler):
    """Static files + voice/action/remote endpoints.

    Responses carry defensive browser headers.  The dashboard intentionally
    uses inline scripts, so we avoid shipping a CSP that would silently break
    its current UI; framing, MIME sniffing and referrer leakage are still
    restricted here.
    """

    # Do not disclose the Python/http.server version in the Server header.
    server_version = "ARONIC"
    sys_version = ""

    config = ServerConfig()
    _pin_failures = {}  # ip -> [count, locked_until]
    _pin_lock = threading.Lock()

    def end_headers(self):
        """Apply security headers consistently to API and static responses."""
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        clean_path = self.path.split("?", 1)[0]
        if clean_path.startswith("/api/") or clean_path in ("/", "/index.html", "/ui-settings.css",
                                "/ui-settings.js"):
            # API ke saath UI bhi kabhi cache nahi: WebView2 ka
            # persistent profile purana index.html pakad leta tha,
            # nayi exe ke baad bhi purani screen (safed button)
            # dikhti rehti thi. Yehi asal wajah thi.
            self.send_header("Cache-Control",
                             "no-store, no-cache, must-revalidate, max-age=0")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
        self.send_header("X-Aronic-Build", BUILD_ID)
        super().end_headers()

    # -- helpers ------------------------------------------------------
    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self, limit):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > limit:
            return None
        return self.rfile.read(length)

    def _request_allowed(self):
        if not _host_allowed(self.headers.get("Host"), self.config.lan):
            self._send_json(403, {"error": "host allowed nahi hai"})
            return False
        origin = self.headers.get("Origin")
        if origin and not _origin_allowed(
                origin, self.headers.get("Host"),
                self.client_address[0]):
            self._send_json(403, {"error": "origin allowed nahi hai"})
            return False
        return True

    def _pin_ok(self):
        import time
        ip = self.client_address[0]
        if self.config.lan and ip not in ("127.0.0.1", "::1"):
            with AronicHandler._pin_lock:
                count, until = self._pin_failures.get(ip, (0, 0))
                if time.time() < until:
                    return False
            cookie = self.headers.get("Cookie") or ""
            session = ""
            for part in cookie.split(";"):
                part = part.strip()
                if part.startswith("aronic_session="):
                    session = part.split("=", 1)[1]
            ok = _remote_sessions().valid(session) or check_pin(
                self.config, ip, self.headers.get("X-Aronic-Pin"))
            with AronicHandler._pin_lock:
                if ok:
                    self._pin_failures.pop(ip, None)
                else:
                    count, until = self._pin_failures.get(ip, (0, 0))
                    count += 1
                    # 6-digit PIN par brute force: 5 ghalti = 60s band
                    if count >= 5:
                        count, until = 0, time.time() + 60
                    self._pin_failures[ip] = (count, until)
            return ok
        return check_pin(self.config, ip,
                         self.headers.get("X-Aronic-Pin"))

    def do_HEAD(self):
        # SimpleHTTPRequestHandler ka HEAD har file ki maloomat de
        # deta tha — sirf GET wala whitelist rasta hi chalega
        self.send_response(404)
        self.end_headers()

    def do_OPTIONS(self):
        # CORS: sirf same-origin/loopback, wildcard kabhi nahi.
        from aronic_core.ultimate_pro import cors_decision
        decision = cors_decision(self.headers.get("Origin"),
                                 self.headers.get("Host"),
                                 self.client_address[0])
        if not decision["allowed"]:
            self.send_response(403)
            self.end_headers()
            return
        self.send_response(204)
        for key, value in decision["headers"].items():
            self.send_header(key, value)
        self.end_headers()

    def _require_pin(self):
        if self._pin_ok():
            return True
        self._send_json(401, {
            "error": "PIN chahiye",
            "hint": "PC wali screen par dikha PIN mobile par lagao.",
        })
        return False

    # -- GET ----------------------------------------------------------
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/webhooks/whatsapp":
            q = {k: v[0] for k, v in urllib.parse.parse_qs(
                urllib.parse.urlparse(self.path).query).items()}
            try:
                challenge = _v5_workstation(
                ).whatsapp_verify_challenge(q)
            except PermissionError as exc:
                self._send_json(403, {"error": str(exc)})
                return
            body = challenge.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
            return
        if path.startswith("/oauth/callback/"):
            platform = path.rsplit("/", 1)[-1]
            q = {k: v[0] for k, v in urllib.parse.parse_qs(
                urllib.parse.urlparse(self.path).query).items()}
            try:
                if q.get("error"):
                    raise PermissionError("OAuth consent reject: "
                                          + q["error"])
                result = _v5_workstation().oauth_callback(
                    platform, q.get("code"), q.get("state"))
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            body = ("ARONIC AI: %s connect ho gaya. Ye tab band "
                    "kar do." % platform).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
            return
        if not self._request_allowed():
            return
        if path == "/api/status":
            local = self.client_address[0] in ("127.0.0.1", "::1")
            payload = {
                "ok": True,
                "build": BUILD_ID,
                "lan": self.config.lan,
                "pin_required": bool(self.config.lan and not local),
                "whisper_available": whisper_available(),
                "silero_vad_available": silero_vad_available(),
                "openwakeword_available": openwakeword_available(),
                "whisper_model": WHISPER_MODEL,
                "whisper_models": list(WHISPER_MODELS),
                "actions": sorted(ALLOWED_ACTIONS),
                "ollama": ollama_status(),
                "csrf_token": _csrf_tokens().issue(),
            }
            if local and self.config.lan:
                # URL/PIN sirf PC wali screen ko — mobile ko kabhi nahi
                payload["mobile_url"] = self.config.mobile_url()
                payload["pin"] = self.config.pin
            self._send_json(200, payload)
            return
        if path == "/api/core/status":
            if not self._require_pin():
                return
            self._send_json(200, core_status())
            return
        if path == "/api/v4/status":
            if not self._require_pin():
                return
            self._send_json(200, v4_status())
            return
        if path == "/api/v5/status":
            if not self._require_pin():
                return
            q = urllib.parse.parse_qs(
                urllib.parse.urlparse(self.path).query)
            self._send_json(200, _v5_workstation().status(
                probe=q.get("probe", ["0"])[0] == "1"))
            return
        if path == "/api/v4/memory":
            if not self._require_pin():
                return
            q = urllib.parse.parse_qs(
                urllib.parse.urlparse(self.path).query).get("q", [""])[0]
            self._send_json(200, {"ok": True,
                                  "items": _v4_memory().search(q, limit=20),
                                  "stats": _v4_memory().stats()})
            return
        if path == "/api/v4/plugins":
            if not self._require_pin():
                return
            self._send_json(200, {"ok": True, "plugins": _v4_plugins().list()})
            return
        if path in ("/api/v4/agent", "/api/v4/approvals",
                    "/api/v4/backup", "/api/v4/health",
                    "/api/v4/usage", "/api/v4/organizer"):
            if not self._require_pin():
                return
            if path == "/api/v4/agent":
                self._send_json(200, {"ok": True,
                    "tasks": _v4_agent().list(20),
                    "history": _v4_agent().history(20),
                    "stopped": _v4_agent().stopped})
            elif path == "/api/v4/approvals":
                self._send_json(200, {"ok": True,
                    "pending": _v4_approvals().pending(),
                    "history": _v4_approvals().history(50)})
            elif path == "/api/v4/backup":
                self._send_json(200, {"ok": True,
                    "backups": _v4_backup().list(),
                    "schedule": _v4_backup().schedule_status()})
            elif path == "/api/v4/health":
                from aronic_core.ultimate import system_health
                self._send_json(200, {"ok": True,
                                      "health": system_health(HERE),
                                      "usage": _v4_usage().status(),
                                      "stopped": _v4_agent().stopped})
            elif path == "/api/v4/usage":
                self._send_json(200, {"ok": True,
                                      **_v4_usage().status()})
            else:
                q = urllib.parse.parse_qs(
                    urllib.parse.urlparse(self.path).query).get(
                        "q", [""])[0]
                self._send_json(200, {"ok": True, "files":
                    _v4_organizer().search(q) if q else []})
            return
        if path == "/api/chrome-profiles":
            if not self._require_pin():
                return
            # Sirf profile naam — password/account data kabhi nahi
            self._send_json(200, {"ok": True,
                                  "profiles": scan_chrome_profiles()})
            return
        if path == "/api/settings-backup":
            if not self._require_pin():
                return
            self._send_json(200, {"ok": True,
                                  "items": load_settings_backup()})
            return
        if path == "/api/qr.svg":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                self._send_json(403, {"error": "QR sirf PC par dikhta hai"})
                return
            svg = qr_svg(self.config.mobile_url())
            if svg is None:
                self._send_json(501, {
                    "error": "qrcode package nahi hai",
                    "hint": "pip install qrcode — ya URL haath se likho",
                })
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml")
            self.send_header("Content-Length", str(len(svg)))
            self.end_headers()
            self.wfile.write(svg)
            return
        if path == "/api/system":
            if not self._require_pin():
                return
            self._send_json(200, system_info())
            return
        if path == "/api/operator/status":
            if not self._require_pin():
                return
            try:
                from aronic_core.operator import (
                    AppController, SystemController)
                try:
                    running = AppController().running_apps()
                except Exception:
                    running = []
                from aronic_core import winaccess
                self._send_json(200, {
                    "ok": True, "running_apps": running,
                    "system": SystemController().status(),
                    "access": {
                        "pc": winaccess.SystemAccess().pc_info(),
                        "tray": winaccess.tray_status()},
                    "history": _operator_history[-20:]})
            except Exception as exc:
                self._send_json(502, {"ok": False, "error": str(exc)})
            return
        if path == "/api/news":
            if not self._require_pin():
                return
            feed = urllib.parse.parse_qs(
                urllib.parse.urlparse(self.path).query).get(
                    "feed", ["urdu"])[0]
            try:
                self._send_json(200, {"ok": True,
                                      "headlines": fetch_news(feed)})
            except ValueError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            except Exception as exc:
                self._send_json(502, {"ok": False,
                                      "error": "khabrain nahi ayin: %s" % exc})
            return
        if path == "/api/files/search":
            if not self._require_pin():
                return
            q = urllib.parse.parse_qs(
                urllib.parse.urlparse(self.path).query).get("q", [""])[0]
            try:
                self._send_json(200, {"ok": True,
                                      "files": search_files(q)})
            except ValueError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/ollama/tags":
            if not self._require_pin():
                return
            st = ollama_status(force=True)
            self._send_json(200, {
                "ok": st["ok"], "error": st["error"],
                "selected": st["selected"],
                "models": [{"name": n} for n in st["models"]]})
            return
        # Sirf interface files serve karo — LAN par poora folder
        # (code/bat files) download nahi hona chahiye.
        clean = urllib.parse.unquote(path)
        if clean in ("/", "/index.html", "/aronic.ico",
                        "/ui-settings.css", "/ui-settings.js") or \
                (clean.startswith("/docs/") and ".." not in clean):
            super().do_GET()
            return
        self._send_json(404, {"error": "not found"})

    # -- POST ---------------------------------------------------------
    def do_POST(self):
        path = self.path.split("?")[0]
        if path == "/webhooks/whatsapp":
            body = self._read_body(1048576)
            if body is None:
                self._send_json(400, {"error": "bad webhook body"})
                return
            try:
                result = _v5_workstation().whatsapp_webhook_signed(
                    body, self.headers.get("X-Hub-Signature-256"))
            except PermissionError as exc:
                self._send_json(403, {"error": str(exc)})
                return
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            self._send_json(200, {"ok": True, **result})
            return
        if not self._request_allowed():
            return
        if path.startswith("/api/"):
            # Voice pipeline (speak/transcribe/wake) tez chalti hai;
            # rate limit baqi API par hai.
            if path not in ("/api/speak", "/api/transcribe",
                            "/api/wake-check") and not _rate_ok(
                    self.client_address[0]):
                self._send_json(429, {"ok": False,
                    "error": "bohat zyada requests; thoda ruk kar try karo"})
                return
            # Browser se ane wali POST (Origin header) par CSRF token
            # lazmi hai; cross-site form ke paas token nahi hota.
            # Non-browser local clients PIN/local rule se chalte hain.
            if self.headers.get("Origin") and not _csrf_tokens().valid(
                    self.headers.get("X-Aronic-CSRF")):
                self._send_json(403, {"ok": False,
                    "error": "CSRF token theek nahi; page refresh karo"})
                return
        if path == "/api/speak":
            self._handle_speak()
        elif path == "/api/transcribe":
            self._handle_transcribe()
        elif path == "/api/wake-check":
            self._handle_wake_check()
        elif path == "/api/action":
            self._handle_action()
        elif path in ("/api/diag", "/api/voice-command"):
            self._handle_voice_diag(path)
        elif path == "/api/core/plan":
            if not self._require_pin():
                return
            body = self._read_body(65536)
            if body is None:
                self._send_json(400, {"error": "bad request body"})
                return
            try:
                data = json.loads(body.decode("utf-8"))
                result = core_plan(data.get("command"))
            except ValueError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            except Exception as exc:
                self._send_json(502, {"ok": False, "error": str(exc)})
                return
            self._send_json(200, result)
        elif path.startswith(("/api/v4/", "/api/v5/", "/api/agent",
                                  "/api/providers", "/api/setup",
                                  "/api/workflows", "/api/beta/", "/api/stable",
                                  "/api/final/", "/api/ultimate-pro", "/api/nextgen")):
            if not self._require_pin():
                return
            body = self._read_body(12582912 if path.startswith(
                ("/api/beta/", "/api/final/")) else 262144)
            if body is None:
                self._send_json(400, {"error": "bad request body"})
                return
            try:
                data = json.loads(body.decode("utf-8")) if body else {}
                if path == "/api/agent":
                    result = self._handle_unified_agent(data)
                elif path == "/api/providers":
                    result = self._handle_providers(data)
                elif path == "/api/setup":
                    from aronic_core.alpha import setup_status
                    result = {"ok": True, "setup": setup_status(_provider_registry())}
                elif path == "/api/workflows":
                    result = self._handle_workflows(data)
                elif path == "/api/stable":
                    from aronic_core.stable import readiness
                    result = readiness()
                elif path.startswith("/api/beta/"):
                    result = self._handle_beta(path, data)
                elif path.startswith("/api/final/"):
                    result = self._handle_final(path, data)
                elif path == "/api/nextgen":
                    result = _nextgen(str(data.get("action") or ""), data)
                elif path == "/api/ultimate-pro":
                    result = _ultimate_pro(
                        str(data.get("action") or "status"), data,
                        self.config, self.client_address[0])
                else:
                    result = (self._handle_v5(path, data)
                              if path.startswith("/api/v5/")
                              else self._handle_v4(path, data))
                try:
                    from aronic_core.audit import AuditLog
                    AuditLog(_core_audit_path()).record(
                        "api", path=path,
                        action=str(data.get("action") or ""),
                        ok=bool(result.get("ok", True))
                        if isinstance(result, dict) else True)
                except Exception:
                    pass
            except (ValueError, KeyError, PermissionError) as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            except Exception as exc:
                self._send_json(502, {"ok": False, "error": str(exc)})
                return
            _session_token = result.pop("_set_session", None) \
                if isinstance(result, dict) else None
            if _session_token:
                token = _session_token
                payload = json.dumps(result).encode()
                self.send_response(200)
                self.send_header(
                    "Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                secure = "; Secure" if getattr(
                    self.config, "tls", False) else ""
                self.send_header(
                    "Set-Cookie",
                    "aronic_session=%s; HttpOnly; SameSite=Strict; "
                    "Path=/api/%s" % (token, secure))
                self.end_headers()
                self.wfile.write(payload)
                return
            self._send_json(200, result)
        elif path in ("/api/professional", "/api/professional/session"):
            if not self._require_pin():
                return
            body = self._read_body(262144)
            if body is None:
                self._send_json(400, {"error": "bad request body"})
                return
            try:
                data = json.loads(body.decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("body object chahiye")
                if path.endswith("/session"):
                    token = _remote_sessions().issue()
                    payload = json.dumps(
                        {"ok": True, "session": "issued"}).encode()
                    self.send_response(200)
                    self.send_header(
                        "Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(payload)))
                    secure = "; Secure" if getattr(
                        self.config, "tls", False) else ""
                    self.send_header(
                        "Set-Cookie",
                        "aronic_session=%s; HttpOnly; SameSite=Strict; "
                        "Path=/api/%s" % (token, secure))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                result = _professional(
                    str(data.get("action") or "status"), data,
                    self.config)
            except (ValueError, KeyError, PermissionError) as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            except Exception as exc:
                self._send_json(502, {"ok": False, "error": str(exc)})
                return
            self._send_json(200, result)
        elif path == "/api/settings-backup":
            if not self._require_pin():
                return
            body = self._read_body(1048576)
            if body is None:
                self._send_json(400, {"error": "bad request body"})
                return
            try:
                data = json.loads(body.decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("body object chahiye")
                if data.get("reset") is True:
                    clear_settings_backup()
                    try:
                        _credential_store().delete("gemini_api_keys")
                        _credential_store().delete("cloud_api_key")
                    except Exception:
                        pass
                    _remote_sessions().revoke_all()
                    self._send_json(200, {"ok": True, "saved": 0,
                                          "reset": True})
                    return
                saved = save_settings_backup(
                    data.get("items") or {},
                    deleted=data.get("deleted") or [])
            except Exception as exc:
                self._send_json(502, {"ok": False,
                                      "error": "settings save nahi "
                                               "huin: %s" % exc})
                return
            self._send_json(200, {"ok": True, "saved": len(saved)})
        elif path == "/api/signature":
            if not self._require_pin():
                return
            body = self._read_body(65536)
            if body is None:
                self._send_json(400, {"error": "bad request body"})
                return
            try:
                data = json.loads(body.decode("utf-8"))
                from aronic_core.signature import SignatureAssistant
                sig = _v4_state.setdefault("signature", SignatureAssistant(
                    os.path.join(_v4_dir(), "signature.json")))
                result = sig.handle(str(data.get("command") or ""))
                self._send_json(200, result or {
                    "ok": False, "message": "ye signature command nahi hai"})
            except Exception as exc:
                self._send_json(502, {"ok": False, "error": str(exc)})
        elif path in ("/api/files/open", "/api/power"):
            if not self._require_pin():
                return
            body = self._read_body(65536)
            if body is None:
                self._send_json(400, {"error": "bad request body"})
                return
            try:
                data = json.loads(body.decode("utf-8"))
                if path == "/api/files/open":
                    result = open_file(data.get("path"))
                else:
                    result = perform_power(str(data.get("action") or ""),
                                           bool(data.get("confirm")))
            except ValueError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            except Exception as exc:
                self._send_json(502, {"ok": False, "error": str(exc)})
                return
            self._send_json(200, result)
        elif path in ("/api/ollama/chat", "/api/ollama/generate"):
            body = self._read_body(12582912 if path.startswith("/api/beta/") else 262144)
            if body is None:
                self._send_json(400, {"error": "bad request body"})
                return
            self._proxy_ollama(path.replace("/api/ollama", "/api"), body)
        else:
            self._send_json(404, {"error": "not found"})


    def _handle_v4(self, path, data):
        if path == "/api/v4/permissions":
            perms = _v4_permissions()
            if str(data.get("action") or "") == "set_trust_tier":
                if not data.get("confirm"):
                    raise PermissionError(
                        "trust tier badalne ke liye confirm chahiye")
                tier = perms.set_trust_tier(data.get("tier"))
                save_settings_backup({"aronic-trust-tier": tier})
                return {"ok": True, "trust_tier": tier}
            from aronic_core.permissions import TRUST_TIERS
            return {"ok": True, "trust_tier": perms.trust_tier,
                    "tiers": list(TRUST_TIERS),
                    "stopped": perms.is_stopped}
        if path == "/api/v4/stop":
            if str(data.get("action") or "") == "reset":
                _v4_agent().reset_stop()
                return {"ok": True, "stopped": False,
                        "message": "STOP reset ho gaya; ab kaam chal sakta hai"}
            stopped = _v4_tasks().stop_all()
            agent = _v4_agent().emergency_stop()
            try:
                _beta_operator().stop(); _beta_vision().camera_stop()
            except Exception:
                pass
            return {"ok": True, "stopped_tasks": stopped,
                    "stopped": True, "agent": agent,
                    "message": "Aroni Stop: sab ruk gaya. Dobara chalane ke liye STOP reset dabao."}
        if path == "/api/v4/memory":
            action = str(data.get("action") or "search")
            mem = _v4_memory()
            if action == "settings":
                return {"ok": True, **_memory_settings().status()}
            if action == "enable":
                return {"ok": True, **_memory_settings().set_enabled(True)}
            if action == "disable":
                return {"ok": True, **_memory_settings().set_enabled(False)}
            if action == "retention":
                return {"ok": True, **_memory_settings().set_retention(data.get("days",0))}
            if action == "remember":
                return {"ok": True, "item": _memory_settings().remember(
                    data.get("text"), category=data.get("category", "general"),
                    importance=data.get("importance", 3),
                    ttl_days=data.get("ttl_days"))}
            if action == "forget":
                return {"ok": True, "forgotten": mem.forget(data.get("text", ""))}
            if action == "update":
                return {"ok": True, "item": mem.update(
                    data.get("old_text", ""), data.get("text", ""),
                    category=data.get("category"),
                    importance=data.get("importance"),
                    ttl_days=data.get("ttl_days"))}
            if action == "list":
                return {"ok": True, "items": mem.all(),
                        "stats": mem.stats()}
            if action == "clear":
                if not data.get("confirm"):
                    raise PermissionError("memory clear ke liye confirm chahiye")
                return {"ok": True, "cleared": mem.clear()}
            if action == "export":
                return {"ok": True, "data": mem.export_data()}
            if action == "import":
                return {"ok": True, "imported": mem.import_data(
                    data.get("data"), replace=bool(data.get("replace")))}
            return {"ok": True, "items": _memory_settings().search(data.get("q", ""), limit=20)}
        if path == "/api/v4/plugins":
            mgr = _v4_plugins()
            action = str(data.get("action") or "list")
            if action == "enable":
                return {"ok": True, "plugin": mgr.set_enabled(data.get("name"), True)}
            if action == "disable":
                return {"ok": True, "plugin": mgr.set_enabled(data.get("name"), False)}
            if action == "invoke":
                from aronic_core.ultimate import invoke_plugin_isolated
                return {"ok": True, "result": invoke_plugin_isolated(
                    mgr, data.get("name"), data.get("plugin_action"),
                    data.get("args") or {},
                    timeout=data.get("timeout", 10),
                    approved=bool(data.get("confirm")),
                    approval_token=data.get("approval_token"),
                    approvals=_v4_approvals(),
                    config=mgr._state.get(
                        str(data.get("name")).lower(), {}).get("config"))}
            if action == "config":
                mgr.set_config(data.get("name"), data.get("config") or {})
                return {"ok": True, "plugin": mgr.health(data.get("name"))}
            if action == "install":
                if not data.get("confirm"):
                    raise PermissionError("plugin install ke liye confirm chahiye")
                from aronic_core.ultimate import install_plugin
                return {"ok": True, "plugin": install_plugin(
                    mgr, data.get("source_dir", ""))}
            if action == "remove":
                if not data.get("confirm"):
                    raise PermissionError("plugin remove ke liye confirm chahiye")
                from aronic_core.ultimate import remove_plugin
                return {"ok": True, **remove_plugin(mgr, data.get("name"))}
            if action == "logs":
                from aronic_core.audit import AuditLog
                return {"ok": True, "logs":
                        AuditLog(_core_audit_path()).recent(50),
                        "errors": mgr.errors}
            return {"ok": True, "plugins": mgr.list()}
        if path == "/api/v4/task":
            action = str(data.get("action") or "start")
            tasks = _v4_tasks()
            if action == "cancel":
                return {"ok": tasks.cancel(data.get("id"))}
            if action == "get":
                return {"ok": True, "task": tasks.get(data.get("id"))}
            command = str(data.get("command") or "").strip()
            if not command:
                raise ValueError("command khaali hai")
            from aronic_core.planner import build_plan
            plan = build_plan(command)
            confirmed = bool(data.get("confirm"))
            task_id = tasks.start(
                plan.steps, name=command[:80],
                confirm=(lambda step: confirmed))
            return {"ok": True, "task_id": task_id,
                    "plan": plan.to_dict()}
        if path == "/api/v4/agent":
            agent = _v4_agent()
            action = str(data.get("action") or "plan")
            if action == "plan":
                return {"ok": True, "task": agent.plan_goal(
                    data.get("goal") or data.get("command"),
                    priority=data.get("priority", 0),
                    timeout=data.get("timeout", 120),
                    retries=data.get("retries", 1))}
            if action == "edit_draft":
                return {"ok": True, "draft": ws.edit_draft(
                    data.get("id"), text=data.get("text"),
                    recipient=data.get("recipient"),
                    subject=data.get("subject"))}
            if action == "delivery_log":
                return {"ok": True, "items": ws.delivery_log(
                    int(data.get("limit", 50)))}
            if action == "decide":
                return {"ok": True, "task": agent.decide(
                    data.get("id"), data.get("step", 0),
                    bool(data.get("approve")))}
            if action == "start":
                return {"ok": True, "task": agent.start(data.get("id"))}
            if action == "cancel":
                return {"ok": True, "task": agent.cancel(data.get("id"))}
            if action == "get":
                return {"ok": True, "task": agent.get(data.get("id"))}
            if action == "history":
                return {"ok": True, "history": agent.history(50)}
            return {"ok": True, "tasks": agent.list(20),
                    "stopped": agent.stopped}
        if path == "/api/v4/approvals":
            mgr = _v4_approvals()
            action = str(data.get("action") or "list")
            if action == "approve":
                return {"ok": True, "approval": mgr.approve(data.get("token"))}
            if action == "reject":
                return {"ok": True, "approval": mgr.reject(data.get("token"))}
            if action == "revoke":
                return {"ok": True, "approval": mgr.revoke(data.get("token"))}
            return {"ok": True, "pending": mgr.pending(),
                    "history": mgr.history(50)}
        if path == "/api/v4/organizer":
            org = _v4_organizer()
            action = str(data.get("action") or "preview")
            if action == "preview":
                folder = data.get("folder") or os.path.join(
                    os.path.expanduser("~"), "Downloads")
                return {"ok": True, "preview": org.preview(
                    folder, recursive=bool(data.get("recursive")))}
            if action == "apply":
                return {"ok": True, **org.apply(
                    data.get("preview") or {},
                    approved=bool(data.get("confirm")))}
            if action == "undo":
                return {"ok": True, **org.undo(data.get("batch"))}
            if action == "search":
                return {"ok": True, "files": org.search(data.get("q", ""))}
            raise ValueError("organizer action theek nahi")
        if path == "/api/v4/backup":
            mgr = _v4_backup()
            action = str(data.get("action") or "list")
            if action == "create":
                return {"ok": True, "backup": mgr.create(
                    data.get("label", "manual"))}
            if action == "validate":
                return {"ok": True, **mgr.validate(data.get("name"))}
            if action == "preview":
                return {"ok": True, **mgr.restore_preview(data.get("name"))}
            if action == "restore":
                return {"ok": True, **mgr.restore(
                    data.get("name"), approved=bool(data.get("confirm")))}
            if action == "schedule":
                return {"ok": True, **mgr.set_schedule(
                    data.get("hours", 0))}
            return {"ok": True, "backups": mgr.list(),
                    "schedule": mgr.schedule_status()}
        if path == "/api/v4/usage":
            usage = _v4_usage()
            if str(data.get("action") or "") == "set_limit":
                return {"ok": True, **usage.set_limit(
                    data.get("provider", "gemini"),
                    max_requests=data.get("max_requests"),
                    max_cost=data.get("max_cost"))}
            return {"ok": True, **usage.status()}
        if path == "/api/v4/health":
            from aronic_core.ultimate import system_health
            return {"ok": True, "health": system_health(HERE),
                    "usage": _v4_usage().status(),
                    "stopped": _v4_agent().stopped}
        raise ValueError("unknown v4 endpoint")

    def _handle_unified_agent(self, data):
        """Chat, voice and dashboard all use the same AgentManager."""
        source = str(data.get("source") or "dashboard")
        if source not in ("chat", "voice", "dashboard"):
            raise ValueError("source chat/voice/dashboard ho")
        agent = _v4_agent()
        action = str(data.get("action") or "plan")
        if action == "plan":
            return {"ok": True, "source": source, "task": agent.plan_goal(
                data.get("goal") or data.get("command") or data.get("text"),
                priority=data.get("priority", 0),
                timeout=data.get("timeout", 120),
                retries=data.get("retries", 1))}
        if action == "decide":
            return {"ok": True, "source": source, "task": agent.decide(
                data.get("id"), data.get("step", 0),
                bool(data.get("approve")))}
        if action == "start":
            return {"ok": True, "source": source,
                    "task": agent.start(data.get("id"))}
        if action == "cancel":
            return {"ok": True, "source": source,
                    "task": agent.cancel(data.get("id"))}
        if action == "stop":
            return {"ok": True, "source": source, **agent.emergency_stop()}
        if action == "history":
            return {"ok": True, "source": source,
                    "history": agent.history(50)}
        return {"ok": True, "source": source, "tasks": agent.list(20),
                "stopped": agent.stopped}

    def _handle_providers(self, data):
        reg = _provider_registry()
        action = str(data.get("action") or "status")
        if action == "test":
            return {"ok": True, "test": reg.test_connection(),
                    "config": reg.public_config()}
        if action == "switch":
            cfg = reg.switch(mode=data.get("mode"),
                             provider=data.get("provider"),
                             model=data.get("model"),
                             timeout=data.get("timeout"),
                             cloud_url=data.get("cloud_url"),
                             ollama_url=data.get("ollama_url"),
                             retries=data.get("retries"))
            _save_provider_config()
            return {"ok": True, "config": cfg}
        if action == "models":
            return {"ok": True, "models": reg.models(),
                    "config": reg.public_config()}
        if action == "diagnostics":
            return {"ok": True, "diagnostics": reg.diagnostics()}
        if action == "ask":
            return {"ok": True, "answer": reg.ask(
                data.get("prompt") or data.get("text"),
                cloud_consent=bool(data.get("cloud_consent")))}
        return {"ok": True, "config": reg.public_config()}
    def _handle_workflows(self, data):
        lib=_workflow_library(); action=str(data.get("action") or "list")
        if action=="save": return {"ok":True,"workflow":lib.save(data.get("workflow") or {})}
        if action=="delete": return {"ok":True,"deleted":lib.delete(data.get("id"))}
        if action=="export": return {"ok":True,"data":lib.export_data()}
        if action=="import": return {"ok":True,"imported":lib.import_data(data.get("data"))}
        if action=="schedule": return {"ok":True,"scheduled":lib.schedule(data.get("id"),data.get("run_at"))}
        if action=="due": return {"ok":True,"due":lib.due()}
        if action=="plan":
            steps=lib.plan_steps(data.get("id"),data.get("context") or {})
            goal="Workflow "+str(data.get("id"))
            task=_v4_agent().plan_goal(goal) if False else None
            return {"ok":True,"steps":steps,
                    "note":"Steps agent plan mein approval ke saath chalenge."}
        return {"ok":True,"workflows":lib.list()}

    def _handle_v5(self, path, data):
        """ARONIC AI communication center: connectors/projects/workflows."""
        ws = _v5_workstation()
        action = str(data.get("action") or "status")
        if path == "/api/v5/status":
            return ws.status(probe=bool(data.get("probe")))
        if path == "/api/v5/connectors":
            if action == "enable":
                return {"ok": True, "platform": ws.set_enabled(
                    data.get("platform"), True)}
            if action == "disable":
                return {"ok": True, "platform": ws.set_enabled(
                    data.get("platform"), False)}
            if action == "disconnect":
                if not data.get("confirm"):
                    raise PermissionError(
                        "disconnect ke liye confirm chahiye")
                return {"ok": True, **ws.disconnect(
                    data.get("platform"))}
            if action == "messages":
                return {"ok": True, **ws.messages(
                    data.get("platform"), data.get("q", ""),
                    int(data.get("limit", 10)))}
            if action == "search":
                return {"ok": True, **ws.search(data.get("q", ""))}
            if action == "draft":
                return {"ok": True, "draft": ws.draft(
                    data.get("platform"), data.get("recipient"),
                    data.get("text"), data.get("subject"))}
            if action == "drafts":
                return {"ok": True, "drafts": ws.drafts(
                    data.get("status"))}
            if action == "edit_draft":
                return {"ok": True, "draft": ws.edit_draft(
                    data.get("id"), text=data.get("text"),
                    recipient=data.get("recipient"),
                    subject=data.get("subject"))}
            if action == "delivery_log":
                return {"ok": True, "items": ws.delivery_log(
                    int(data.get("limit", 50)))}
            if action == "decide":
                return ws.decide_draft(data.get("id"),
                                       bool(data.get("approve")))
            if action == "send":
                return ws.send(data.get("platform"),
                               data.get("recipient"), data.get("text"),
                               approved=bool(data.get("confirm")),
                               subject=data.get("subject"))
            if action == "oauth_start":
                return {"ok": True, **ws.oauth_start(
                    data.get("platform"), data.get("redirect_uri"))}
            if action == "oauth_revoke":
                if not data.get("confirm"):
                    raise PermissionError("revoke ke liye confirm chahiye")
                return {"ok": True, **ws.disconnect(
                    data.get("platform"))}
            return ws.status(probe=bool(data.get("probe")))
        if path == "/api/v5/projects":
            if action == "create":
                return {"ok": True, "project": ws.projects.create(
                    data.get("title"), data.get("priority", "normal"),
                    data.get("deadline"), data.get("notes", ""))}
            if action == "update":
                return {"ok": True, "project": ws.projects.update(
                    data.get("id"), title=data.get("title"),
                    priority=data.get("priority"),
                    deadline=data.get("deadline"),
                    notes=data.get("notes"), status=data.get("status"))}
            if action == "delete":
                if not data.get("confirm"):
                    raise PermissionError(
                        "project delete ke liye confirm chahiye")
                return {"ok": True,
                        "deleted": ws.projects.delete(data.get("id"))}
            if action == "add_task":
                return {"ok": True, "task": ws.projects.add_task(
                    data.get("id"), data.get("title"),
                    data.get("deadline"))}
            if action == "toggle_task":
                return {"ok": True, "task": ws.projects.toggle_task(
                    data.get("id"), data.get("task_id"),
                    bool(data.get("done", True)))}
            return {"ok": True, "projects": ws.projects.list(),
                    "summary": ws.projects.summary()}
        if path == "/api/v5/notifications":
            if action == "prefs":
                return {"ok": True, "prefs": ws.notifications.prefs(
                    data.get("prefs") or {})}
            if action == "read":
                return {"ok": True, "read": ws.notifications.mark_read(
                    data.get("id"))}
            return {"ok": True,
                    "items": ws.notifications.list(
                        bool(data.get("unread"))),
                    "prefs": ws.notifications.prefs()}
        if path == "/api/v5/workflows":
            if action == "summary":
                return {"ok": True, **ws.workflow_summary()}
            if action == "meetings":
                return {"ok": True, **ws.workflow_meetings(
                    int(data.get("days", 2)))}
            if action == "pending_replies":
                return {"ok": True, **ws.workflow_pending_replies()}
            if action == "project_update":
                return {"ok": True, **ws.workflow_project_update(
                    data.get("project_id"), data.get("platform"),
                    data.get("recipient"))}
            if action == "voice":
                return {"ok": True,
                        **ws.voice_command(data.get("text", ""))}
            if action == "prefs":
                return {"ok": True, "prefs": ws.set_prefs(
                    data.get("prefs") or {})}
            raise ValueError("workflow action theek nahi")
        raise ValueError("unknown communication endpoint")

    def _handle_beta(self, path, data):
        """Vision / Computer Operator / local Marketplace (PIN protected)."""
        action = str(data.get("action") or "status")
        if path == "/api/beta/vision":
            vis = _beta_vision()
            if action == "camera_start":
                return {"ok": True, **vis.camera_start(
                    bool(data.get("consent")))}
            if action == "camera_stop":
                return {"ok": True, **vis.camera_stop()}
            if action == "capture":
                return vis.capture_screen(
                    bool(data.get("consent")), data.get("question", ""),
                    data.get("region"),
                    cloud_consent=bool(data.get("cloud_consent")))
            if action == "analyze":
                return vis.analyze(
                    data.get("image"), data.get("question", ""),
                    data.get("region"),
                    cloud_consent=bool(data.get("cloud_consent")),
                    source=str(data.get("source") or "upload"))
            return {"ok": True, **vis.status()}
        if path == "/api/beta/operator":
            op = _beta_operator()
            if action == "enable":
                return {"ok": True, **op.set_enabled(True)}
            if action == "disable":
                return {"ok": True, **op.set_enabled(False)}
            if action == "preview":
                return op.preview(data.get("operator_action"),
                                  data.get("args") or {})
            if action == "execute":
                return op.execute(
                    data.get("operator_action"), data.get("args") or {},
                    approval_token=data.get("approval_token"))
            if action == "stop":
                _v4_agent().emergency_stop()
                return op.stop()
            if action == "reset":
                return {"ok": True, **op.reset_stop()}
            return {"ok": True, **op.status()}
        if path == "/api/beta/marketplace":
            market = _beta_marketplace()
            if action == "details":
                return market.details(data.get("name"))
            if action == "preview_install":
                return market.preview_install(data.get("name"))
            if action == "install":
                return market.install(
                    data.get("name"),
                    approval_token=data.get("approval_token"))
            if action == "uninstall":
                return market.uninstall(
                    data.get("name"), confirm=bool(data.get("confirm")))
            if action == "enable":
                return market.set_enabled(data.get("name"), True)
            if action == "disable":
                return market.set_enabled(data.get("name"), False)
            if action == "config":
                return market.configure(data.get("name"),
                                        data.get("config") or {})
            if action == "invoke":
                return market.invoke(
                    data.get("name"), data.get("plugin_action"),
                    data.get("args") or {},
                    approved=bool(data.get("confirm")),
                    approval_token=data.get("approval_token"),
                    timeout=data.get("timeout", 10))
            return market.list()
        raise ValueError("unknown beta endpoint")

    def _handle_final(self, path, data):
        """Research/documents/workflow-builder/tasks/memory/reminders."""
        svc = _final_services()
        action = str(data.get("action") or "status")
        if path == "/api/final/documents":
            docs = svc["documents"]
            if action == "analyze":
                return docs.analyze(data.get("name"), data.get("data"))
            if action == "create":
                return docs.create(data.get("format"), data.get("title"),
                                   data.get("body"))
            return {"ok": True, "formats": list(docs.FORMATS)}
        if path == "/api/final/research":
            eng = svc["research"]
            if action == "fetch":
                return {"ok": True, "source": eng.fetch(
                    data.get("url"), consent=bool(data.get("consent")))}
            if action == "report":
                sources = list(data.get("sources") or [])
                if data.get("url"):
                    sources.append(eng.fetch(
                        data.get("url"),
                        consent=bool(data.get("consent"))))
                return eng.report(data.get("question"), sources)
            return {"ok": True, "note": "source do ya consent se URL fetch"}
        if path == "/api/final/workflows":
            wf = svc["workflows"]
            if action == "create":
                return wf.create(data.get("name"), data.get("steps"),
                                 data.get("schedule", ""))
            if action == "edit":
                return wf.edit(data.get("id"), data.get("name"),
                               data.get("steps"), data.get("schedule"))
            if action == "delete":
                return wf.delete(data.get("id"),
                                 confirm=bool(data.get("confirm")))
            if action == "export":
                return wf.export(data.get("id"))
            if action == "import":
                return wf.import_(data.get("payload"))
            return wf.list()
        if path == "/api/final/tasks":
            tasks = svc["tasks"]
            if action == "create":
                return tasks.create(data.get("title"), data.get("steps"))
            if action == "run":
                return tasks.run(data.get("id"),
                                 data.get("approved_steps") or ())
            if action == "pause":
                return tasks.pause(data.get("id"))
            if action == "resume":
                return tasks.resume(data.get("id"),
                                    data.get("approved_steps") or ())
            if action == "cancel":
                return tasks.cancel(data.get("id"))
            if action == "report":
                return {"ok": True, "report": tasks.report(data.get("id"))}
            return tasks.list()
        if path == "/api/final/memory":
            vault = svc["memory"]
            if action == "save_encrypted":
                return vault.save_encrypted(data.get("items") or {},
                                            data.get("passphrase"))
            if action == "load_encrypted":
                return vault.load_encrypted(data.get("passphrase"))
            return {"ok": True, "encryption": "optional passphrase"}
        if path == "/api/final/reminders":
            rem = svc["reminders"]
            if action == "add":
                return rem.add(data.get("title"), data.get("run_at"),
                               data.get("note", ""))
            if action == "pause":
                return rem.set_paused(data.get("id"), True)
            if action == "resume":
                return rem.set_paused(data.get("id"), False)
            if action == "delete":
                return rem.delete(data.get("id"),
                                  confirm=bool(data.get("confirm")))
            if action == "due":
                return rem.due()
            return rem.list()
        if path == "/api/final/diagnostics":
            from aronic_core.final import diagnostics
            try:
                with open(os.path.join(HERE, "index.html"),
                          encoding="utf-8") as fh:
                    html = fh.read()
            except OSError:
                html = ""
            out = diagnostics(
                html, _provider_registry().config.get("mode", "local"))
            out["pending_approvals"] = svc["tasks"].list()[
                "pending_approvals"]
            return out
        raise ValueError("unknown final endpoint")

    def _handle_speak(self):
        if not self._require_pin():
            return
        body = self._read_body(65536)
        if body is None:
            self._send_json(400, {"error": "bad request body"})
            return
        try:
            data = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "body must be JSON"})
            return
        try:
            audio = synthesize(str(data.get("text") or ""),
                               str(data.get("voice") or DEFAULT_VOICE))
        except ImportError:
            self._send_json(501, {"error": "edge-tts not installed",
                                  "hint": "pip install edge-tts"})
            return
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        except Exception as exc:
            self._send_json(502, {"error": "neural voice failed: %s" % exc})
            return
        if not audio:
            self._send_json(502, {"error": "neural voice returned no audio"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Content-Length", str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)

    def _handle_transcribe(self):
        if not self._require_pin():
            return
        body = self._read_body(MAX_AUDIO_BYTES)
        if body is None:
            self._send_json(400, {"error": "audio khaali ya bohat bara hai"})
            return
        ctype = (self.headers.get("Content-Type") or "").lower()
        suffix = ".wav" if "wav" in ctype else \
            ".mp3" if "mpeg" in ctype or "mp3" in ctype else \
            ".ogg" if "ogg" in ctype else ".webm"
        model = urllib.parse.parse_qs(
            urllib.parse.urlparse(self.path).query).get(
                "model", [WHISPER_MODEL])[0]
        try:
            text = transcribe_audio(body, suffix, model)
        except ImportError:
            self._send_json(501, {
                "error": "faster-whisper install nahi hai",
                "hint": "pip install faster-whisper (pehli dafa model "
                        "download hoga, phir offline chalega)",
            })
            return
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return
        except Exception as exc:
            self._send_json(502, {"error": "Whisper fail: %s" % exc})
            return
        self._send_json(200, {"ok": True, "text": text})

    def _handle_wake_check(self):
        """openWakeWord wake check — optional, na ho to browser wake."""
        if not self._require_pin():
            return
        body = self._read_body(MAX_AUDIO_BYTES)
        if body is None:
            self._send_json(400, {"error": "audio khaali ya bohat bara hai"})
            return
        if not openwakeword_available():
            self._send_json(200, {"ok": True, "available": False,
                                  "wake": False, "engine": "browser"})
            return
        try:
            samples = decode_wav_to_array(body)
        except Exception:
            self._send_json(400, {"error": "WAV audio chahiye"})
            return
        result = detect_wake_word(samples)
        if result is None:
            self._send_json(200, {"ok": True, "available": False,
                                  "wake": False, "engine": "browser"})
            return
        self._send_json(200, {"ok": True, "available": True,
                              "engine": "openwakeword", **result})

    def _handle_voice_diag(self, path):
        if not self._require_pin():
            return
        body = self._read_body(65536)
        if body is None:
            self._send_json(400, {"error": "bad request body"})
            return
        try:
            data = json.loads(body.decode("utf-8")) if body else {}
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "body must be JSON"})
            return
        if path == "/api/diag":
            diag = data.get("diag") or {}
            if isinstance(diag, dict):
                write_diag_log({"event": data.get("event", "voice"),
                                **diag})
            self._send_json(200, {"ok": True,
                                  "log": diag_log_path()})
            return
        command = str(data.get("command") or "")[:500]
        try:
            result = voice_command_fallback(
                command, confirm=bool(data.get("confirm")))
        except ValueError as exc:
            write_diag_log({"event": "voice-command",
                            "heard": command, "error": str(exc)})
            self._send_json(400, {"ok": False, "handled": True,
                                  "error": str(exc)})
            return
        except Exception as exc:
            write_diag_log({"event": "voice-command",
                            "heard": command, "error": str(exc)})
            self._send_json(502, {"ok": False, "handled": True,
                                  "error": "action fail: %s" % exc})
            return
        write_diag_log({"event": "voice-command", "heard": command,
                        "action": result.get("action", ""),
                        "result": result.get("message", "")})
        self._send_json(200, {"ok": True, **result})

    def _handle_action(self):
        if not self._require_pin():
            return
        body = self._read_body(65536)
        if body is None:
            self._send_json(400, {"error": "bad request body"})
            return
        try:
            data = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "body must be JSON"})
            return
        try:
            result = perform_action(str(data.get("action") or ""),
                                    data.get("params") or {})
        except ImportError:
            self._send_json(501, {
                "ok": False,
                "error": "Malik, screen par kaam karne wala hissa "
                         "(pyautogui) install nahi hai, is liye "
                         "search/type nahi ho sakta. BUILD-APP.bat "
                         "dobara chalao ya pip install pyautogui karo.",
                "hint": "pip install pyautogui",
            })
            return
        except VisualActionError as exc:
            _visual_log("Action ruka: " + str(exc))
            self._send_json(400, {"ok": False, "error": str(exc),
                                  "steps": exc.steps})
            return
        except ValueError as exc:
            self._send_json(400, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._send_json(502, {"ok": False,
                                  "error": "action fail: %s" % exc})
            return
        self._send_json(200, result)

    def _proxy_ollama(self, ollama_path, body):
        """Mobile chat ke liye Ollama tak pul — phone ka localhost PC nahi.
        Body mein purana/ghalat model ho to installed model se badal
        do, taake 'model not found' kabhi na aye."""
        if not self._require_pin():
            return
        if body:
            try:
                payload = json.loads(body.decode("utf-8"))
            except Exception:
                payload = None
            if isinstance(payload, dict) and "model" in payload:
                st = ollama_status()
                if not st["models"]:
                    self._send_json(503, {"ok": False,
                                          "error": st["error"]})
                    return
                payload["model"] = pick_ollama_model(
                    st["models"], payload.get("model") or "")
                body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            OLLAMA_URL + ollama_path,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST" if body is not None else "GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as res:
                self.send_response(res.status)
                self.send_header(
                    "Content-Type",
                    res.headers.get("Content-Type", "application/json"))
                self.end_headers()
                while True:
                    chunk = res.read(8192)
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                        self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError):
                        return
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = json.loads(
                    exc.read().decode("utf-8")).get("error", "")
            except Exception:
                pass
            self._send_json(exc.code, {"ok": False, "error":
                "Local model masla: " + (detail or exc.reason)})
        except Exception:
            _ollama_cache.update(at=0.0, data=None)
            self._send_json(502, {"ok": False, "error":
                "Ollama band hai — Ollama app kholo, phir dobara "
                "koshish karo."})

    def log_message(self, fmt, *args):  # console saaf rakho
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def find_free_port(start=DEFAULT_PORT):
    """Return the first free TCP port at or after ``start``."""
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            # SO_REUSEADDR Windows par busy port ko bhi khaali dikha
            # sakta hai — probe baghair is ke karo
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("No free port found near %d" % start)


class _AronicHTTPServer(http.server.ThreadingHTTPServer):
    # HTTPServer ka default SO_REUSEADDR Windows par do ARONIC ko
    # ek hi port par bandh sakta hai — phir kabhi purani build,
    # kabhi nayi jawab deti hai aur settings ghayab lagti hain
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET,
                                   socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def warm_caches_async():
    """App/profile scan peeche pehle se garam rakho — pehla hukm
    PowerShell scan (kai second) par na rukay."""
    def warm():
        try:
            scan_installed_apps()
        except Exception:
            pass
        try:
            scan_chrome_profiles()
        except Exception:
            pass
    threading.Thread(target=warm, daemon=True).start()


def make_server(port, directory=HERE, lan=False, pin=None,
                tls_cert=None, tls_key=None):
    config = ServerConfig(lan=lan, pin=pin, port=port,
                          tls_cert=tls_cert, tls_key=tls_key)
    handler_cls = type("BoundAronicHandler", (AronicHandler,),
                       {"config": config})
    handler = functools.partial(handler_cls, directory=directory)
    host = "0.0.0.0" if lan else "127.0.0.1"
    server = _AronicHTTPServer((host, port), handler)
    if config.tls:
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(tls_cert, tls_key)
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
    config.port = server.server_address[1]
    server.aronic_config = config
    write_runtime_file(config.port, tls=bool(config.tls))
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run ARONIC AI locally")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help="port to serve on (default: %(default)s)")
    parser.add_argument("--no-browser", action="store_true",
                        help="do not open the browser automatically")
    parser.add_argument("--tls-cert", default=os.environ.get(
        "ARONIC_TLS_CERT"), help="LAN HTTPS certificate file (PEM)")
    parser.add_argument("--tls-key", default=os.environ.get(
        "ARONIC_TLS_KEY"), help="LAN HTTPS private key file (PEM)")
    parser.add_argument("--lan", action="store_true",
                        help="mobile remote: same WiFi par phone se kholo "
                             "(PIN ke saath)")
    args = parser.parse_args(argv)

    index = os.path.join(HERE, "index.html")
    if not os.path.isfile(index):
        print("index.html not found next to aronic.py — keep both files together.")
        return 1

    port = args.port
    try:
        server = make_server(port, lan=args.lan, tls_cert=args.tls_cert, tls_key=args.tls_key)
    except OSError:
        port = find_free_port(args.port + 1)
        server = make_server(port, lan=args.lan, tls_cert=args.tls_cert, tls_key=args.tls_key)

    config = server.aronic_config
    url = "%s://127.0.0.1:%d/" % (
        "https" if config.tls else "http", config.port)
    print("ARONIC AI is running at", url)
    if args.lan:
        print("Mobile remote ON hai. Phone ko usi WiFi par rakho aur ye kholo:")
        print("  ", config.mobile_url())
        print("   PIN:", config.pin, "(phone par ye PIN lagana hoga)")
        print("   Ghar se bahir ke liye Tailscale lagao, phir Tailscale "
              "wala IP istemal karo.")
        if not config.tls:
            print("   Note: LAN abhi HTTP hai. HTTPS ke liye "
                  "--tls-cert/--tls-key do.")
    print("For the real brain, keep Ollama running (ollama serve) with a model pulled.")
    print("Press Ctrl+C to stop.")
    preload_ollama_async()  # local model garam rakho, pehla jawab fori
    warm_caches_async()  # app/profile scan bhi pehle se tayyar

    if not args.no_browser:
        threading.Timer(0.6, webbrowser.open, args=(url,)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nARONIC band ho gaya. Allah Hafiz.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
