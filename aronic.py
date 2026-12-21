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

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PORT = 8765
OLLAMA_URL = "http://127.0.0.1:11434"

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
    "timer lagao, screen dekho, file kholo, shukriya, Allah Hafiz.")
# Whisper kabhi prompt khud dohra deta hai — ye tukray transcript se hatao.
_WHISPER_PROMPT_ECHOES = (
    "assalam o alaikum malik, main aronic hoon",
    "roman urdu mein baat karo",
    "roman urdu aur urdu mein baat ho rahi hai",
)
OLLAMA_FAST_MODELS = ("llama3.2:1b", "qwen2.5:1.5b",
                      "llama3.2:latest", "qwen2.5:3b")
OLLAMA_KEEP_ALIVE = "30m"


# ---------------------------------------------------------------- voice out
_TTS_EXPANSIONS = (
    (r"\bARONIC\b", "Aronic"), (r"\bWhatsApp\b", "Whats App"),
    (r"\bYouTube\b", "You Tube"), (r"\bAPI\b", "A P I"),
    (r"\bPIN\b", "pin"), (r"\bPC\b", "P C"),
    (r"\bGB\b", "giga byte"), (r"\bMB\b", "mega byte"),
    (r"\bRs\.?\s*", "rupees "), (r"\bDr\.?\s+", "Doctor "),
    (r"\bMr\.?\s+", "Mister "), (r"\bhon\b", "hoon"),
    (r"\bnhi\b", "nahi"), (r"\bkia\b", "kya"),
)


def prepare_tts_text(text):
    """Roman Urdu ko awaz ke liye tayyar karo: mukhaffaf kholo,
    punctuation par saans (pause) do, emoji/URL hatao."""
    import re
    text = re.sub(r"https?://\S+", " ", text or "")
    text = re.sub(r"[\U0001F300-\U0001FAFF☀-➿✅⏰•]", " ", text)
    for pattern, repl in _TTS_EXPANSIONS:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
    text = text.replace(";", ", ").replace(":", ", ")
    text = re.sub(r"\.{3,}", "... ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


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
    import edge_tts  # optional dependency; ImportError -> 501

    async def _collect():
        chunks = []
        communicate = edge_tts.Communicate(text, voice)
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        return b"".join(chunks)

    return asyncio.run(_collect())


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
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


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


def _clean_transcript(text):
    """Prompt ki goonj aur fazool khaali jagah transcript se hatao."""
    text = " ".join((text or "").split()).strip()
    low = text.lower()
    for echo in _WHISPER_PROMPT_ECHOES:
        if low.startswith(echo):
            text = text[len(echo):].lstrip(" .,!?")
            low = text.lower()
    return text.strip()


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


def transcribe_audio(data, suffix=".webm", model_name=None):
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
            if best_text and best_score > -1.6:
                break
        return best_text
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


# ------------------------------------------------------------ local brain
def preload_ollama():
    """Ollama ka tez model pehle se garam rakho (keep_alive 30m).

    ARONIC khulte hi background mein chalta hai taake pehla jawab
    model load honay par na atke. Ollama band ho ya model na ho to
    khamoshi se wapis — demo mode waisa hi chalega. Model ka naam
    wapis karta hai, na mile to None.
    """
    try:
        with urllib.request.urlopen(
                OLLAMA_URL + "/api/tags", timeout=5) as res:
            data = json.loads(res.read().decode("utf-8"))
    except Exception:
        return None
    names = [m.get("name") for m in data.get("models", []) if m.get("name")]
    if not names:
        return None
    model = next((m for m in OLLAMA_FAST_MODELS if m in names), names[0])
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
}
ALLOWED_APPS = {"notepad", "calculator", "explorer", "chrome", "spotify"}


def _clean(value, limit=300):
    return str(value or "").strip()[:limit]


def _phone_digits(value):
    digits = re.sub(r"\D", "", str(value or ""))
    return digits if 7 <= len(digits) <= 15 else ""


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
            with urllib.request.urlopen(req, timeout=6) as res:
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
            "chrome": ["cmd", "/c", "start", "", "chrome"],
            "spotify": ["cmd", "/c", "start", "", "spotify:"],
        }[app]
    return {
        "notepad": ["gedit"],
        "calculator": ["gnome-calculator"],
        "explorer": ["xdg-open", os.path.expanduser("~")],
        "chrome": ["google-chrome"],
        "spotify": ["xdg-open", "https://open.spotify.com"],
    }[app]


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
    import pyautogui  # ImportError -> 501, hint ke saath
    pyautogui.FAILSAFE = True  # mouse corner mein le jao to ruk jayega
    return pyautogui


def _auto_send_whatsapp(wait=6):
    """Khuli hui WhatsApp chat mein Enter daba kar message bhej do.

    Draft pehle se likha hota hai (wa.me text). Sirf Auto mode mein,
    jab Malik ne khud toggle on kiya ho.
    """
    import time
    gui = _pyautogui()
    time.sleep(wait)  # WhatsApp Web load honay do
    gui.press("enter")
    return True


def _auto_call_whatsapp(wait=6):
    """WhatsApp chat mein voice-call button click karne ki koshish.

    Pehle docs/whatsapp-call.png tasveer dhoondta hai, na mile to
    upar-dayein hisse par andaza click karta hai jahan call button
    hota hai. WhatsApp ka layout badle to ye miss ho sakta hai.
    """
    import time
    gui = _pyautogui()
    time.sleep(wait)
    img = os.path.join(HERE, "docs", "whatsapp-call.png")
    if os.path.isfile(img):
        try:
            pos = gui.locateCenterOnScreen(img, confidence=0.8)
            if pos:
                gui.click(pos)
                return "image"
        except Exception:
            pass
    width, _height = gui.size()
    gui.click(width - 190, 92)  # chat header, call icons wala hissa
    return "coordinate"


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
            capture_output=True, text=True, timeout=10)
        data = json.loads(out.stdout or "[]")
        if isinstance(data, dict):
            data = [data]
        return [{"name": str(a.get("Name") or ""),
                 "appid": str(a.get("AppID") or ""), "kind": "appid"}
                for a in data if a.get("Name") and a.get("AppID")]
    except Exception:
        return []


def scan_installed_apps(roots=None, use_cache=True):
    """Installed apps ki list: Start Menu/Desktop .lnk + AppsFolder."""
    import time
    if roots is None and use_cache and \
            time.time() - _apps_cache["at"] < 300 and _apps_cache["apps"]:
        return list(_apps_cache["apps"])
    apps, seen = [], set()
    for root in (roots if roots is not None else _start_menu_roots()):
        if not os.path.isdir(root):
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            for filename in filenames:
                if not filename.lower().endswith(".lnk"):
                    continue
                name = os.path.splitext(filename)[0]
                key = _norm_app_name(name)
                if key and key not in seen:
                    seen.add(key)
                    apps.append({"name": name, "kind": "lnk",
                                 "path": os.path.join(dirpath, filename)})
    if roots is None:
        for app in _windows_start_apps():
            key = _norm_app_name(app["name"])
            if key and key not in seen:
                seen.add(key)
                apps.append(app)
        _apps_cache.update(at=time.time(), apps=list(apps))
    return apps


def find_installed_app(name, apps=None):
    """Naam se installed app dhoondo — list se bahir kuch nahi khulta."""
    wanted = _norm_app_name(name)
    if not wanted or wanted in BLOCKED_APP_WORDS or \
            any(w in wanted.split() for w in ("uninstall", "setup")):
        return None
    candidates = []
    for app in (apps if apps is not None else scan_installed_apps()):
        key = _norm_app_name(app.get("name"))
        if not key or key in BLOCKED_APP_WORDS:
            continue
        if key == wanted:
            score = 0
        elif key.startswith(wanted) or wanted.startswith(key):
            score = 1
        elif wanted in key:
            score = 2
        elif all(word in key.split() for word in wanted.split()):
            score = 3
        else:
            continue
        candidates.append((score, len(key), app))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates[0][2]



def find_installed_app_candidates(name, apps=None, limit=5):
    """Naam se milti julti installed apps — kai hon to Malik se poochho."""
    wanted = _norm_app_name(name)
    if not wanted or wanted in BLOCKED_APP_WORDS:
        return []
    out = []
    for app in (apps if apps is not None else scan_installed_apps()):
        key = _norm_app_name(app.get("name"))
        if not key or key in BLOCKED_APP_WORDS:
            continue
        if key == wanted:
            return [app]  # bilkul wahi naam — sawal ki zaroorat nahi
        if key.startswith(wanted) or wanted in key or \
                all(w in key.split() for w in wanted.split()):
            out.append(app)
    out.sort(key=lambda a: len(_norm_app_name(a["name"])))
    return out[:limit]


def _youtube_results(query, fetcher=None, limit=5):
    """Search ke pehle natayej ke naam — kai hon to Malik chunay ga."""
    url = ("https://www.youtube.com/results?search_query=" +
           urllib.parse.quote_plus(query))
    try:
        if fetcher is not None:
            html = fetcher(url)
        else:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=6) as res:
                html = res.read().decode("utf-8", "ignore")
    except Exception:
        return []
    results, seen = [], set()
    pattern = re.compile(
        r'"videoId":"([A-Za-z0-9_-]{11})".{0,400}?'
        r'"title":\{"runs":\[\{"text":"([^"]+)"', re.S)
    for video_id, title in pattern.findall(html):
        title = title.encode().decode("unicode_escape", "ignore") \
            if "\\u" in title else title
        if video_id in seen or not title.strip():
            continue
        seen.add(video_id)
        results.append({"id": video_id, "title": _clean(title, 90)})
        if len(results) >= limit:
            break
    return results


def launch_installed_app(name, apps=None, opener=None, runner=None):
    """Installed app asal desktop par kholo. Mili hui app wapis karo."""
    app = find_installed_app(name, apps)
    if app is None:
        raise ValueError("ye app laptop par installed nahi mili: %s"
                         % _clean(name, 60))
    if app["kind"] == "lnk":
        if opener is not None:
            opener(app["path"])
        elif platform.system() == "Windows":
            os.startfile(app["path"])  # noqa: S606 - installed shortcut
        else:
            subprocess.Popen(["xdg-open", app["path"]])
    else:  # AppsFolder (Store app)
        (runner or (lambda cmd: subprocess.Popen(cmd)))(
            ["explorer.exe", "shell:AppsFolder\\" + app["appid"]])
    return app


def _type_visible(gui, text, interval=0.045):
    """Aankhon ke saamne ahista type karo taake Malik dekh sakay."""
    text = str(text or "")
    if not text:
        return
    if all(ord(ch) < 128 for ch in text):
        gui.typewrite(text, interval=interval)
    else:
        # Urdu script waghera: harf harf typewrite nahi hota, is liye
        # chhote hisso mein paste jaisa likho (phir bhi saamne ayega)
        for ch in text:
            gui.typewrite(ch, interval=interval)


def _visual_open_whatsapp(launcher=None, apps=None, opener=None,
                          runner=None):
    """WhatsApp DESKTOP app kholo — web kabhi nahi."""
    if launcher is not None:
        return launcher("whatsapp")
    try:
        return launch_installed_app("whatsapp", apps=apps,
                                    opener=opener, runner=runner)
    except ValueError:
        if platform.system() == "Windows":
            # Desktop app ka protocol — browser/web nahi khulta
            (opener or webbrowser.open)("whatsapp://")
            return {"name": "WhatsApp", "kind": "protocol"}
        raise ValueError(
            "WhatsApp desktop app laptop par installed nahi mili Malik. "
            "Pehle wo install karke login kar lo, phir bolo.")


def _visual_whatsapp_chat(contact, gui, sleeper):
    """Desktop app mein naam search karke chat saamne kholo."""
    width, height = gui.size()
    try:
        gui.hotkey("win", "up")  # window bari karo, jagah saaf dikhe
    except Exception:
        pass
    sleeper(0.6)
    if contact:
        search_x = max(180, min(280, int(width * 0.17)))
        gui.click(search_x, 108)          # upar search wala khana
        sleeper(0.5)
        gui.hotkey("ctrl", "a")
        _type_visible(gui, contact)       # naam saamne type hoga
        sleeper(1.4)                      # natayej anay do
        gui.click(search_x, 195)          # pehli chat kholo
        sleeper(1.0)
    return width, height


def _visual_generic_app(app_name, search="", text="", gui=None,
                        launcher=None, apps=None, opener=None,
                        runner=None, sleeper=None):
    """Koi bhi installed app kholo, phir search/likhna saamne karo."""
    import time
    sleeper = sleeper or time.sleep
    if launcher is not None:
        app = launcher(app_name)
    elif _norm_app_name(app_name) in ALLOWED_APPS:
        (runner or (lambda cmd: subprocess.Popen(cmd)))(
            _app_command(_norm_app_name(app_name)))
        app = {"name": app_name.title(), "kind": "builtin"}
    else:
        app = launch_installed_app(app_name, apps=apps, opener=opener,
                                   runner=runner)
    steps = ["%s khol diya hai." % app["name"]]
    if search or text:
        gui = gui or _pyautogui()
        sleeper(2.5)  # app khulne do, Malik dekh raha hai
        width, height = gui.size()
        if search:
            gui.hotkey("ctrl", "f")
            sleeper(0.5)
            _type_visible(gui, search)
            sleeper(0.4)
            gui.press("enter")
            steps.append("“%s” search kar diya hai." % search)
        if text:
            gui.click(width // 2, height // 2)
            sleeper(0.4)
            _type_visible(gui, text)
            steps.append("Likh diya hai, saamne dekh lo.")
    return app, steps


# -------------------------------------- browser profiles (account chunna)
def _chrome_user_data_dir():
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return os.path.join(local, "Google", "Chrome", "User Data")
    return os.path.join(os.path.expanduser("~"), ".config",
                        "google-chrome")


def scan_chrome_profiles(user_data_dir=None):
    """Browser profiles ke sirf NAAM parho — password kabhi nahi.

    Local State file mein profile.info_cache hota hai: har profile
    folder (Default / Profile 1 ...) ke saath us ka dikhai dene wala
    naam. Wohi naam Malik ko bol kar poochha jata hai konsa account
    istemal karun.
    """
    base = user_data_dir or _chrome_user_data_dir()
    profiles = []
    try:
        with open(os.path.join(base, "Local State"),
                  encoding="utf-8") as f:
            state = json.load(f)
        cache = (state.get("profile") or {}).get("info_cache") or {}
        for folder, info in cache.items():
            name = _clean((info or {}).get("name"), 60)
            if name and re.fullmatch(r"Default|Profile \d+|Guest Profile",
                                     str(folder)):
                profiles.append({"id": str(folder), "name": name})
    except Exception:
        pass
    if not profiles and os.path.isdir(base):
        for folder in sorted(os.listdir(base)):
            if re.fullmatch(r"Default|Profile \d+", folder):
                profiles.append({"id": folder, "name": folder})
    profiles.sort(key=lambda p: (p["id"] != "Default", p["id"]))
    return profiles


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


def _launch_browser_profile(profile_id, profiles=None, runner=None):
    """Chuna hua profile kholo — ID scanned list se match lazmi hai."""
    known = profiles if profiles is not None else scan_chrome_profiles()
    match = next((p for p in known if p["id"] == profile_id), None)
    if match is None:
        raise ValueError("ye profile laptop par nahi mila")
    (runner or (lambda cmd: subprocess.Popen(cmd)))(
        [_chrome_exe(), "--profile-directory=" + match["id"]])
    return match


def _visual_browser(gui, sleeper, runner=None, opener=None,
                    profile=None, profiles=None):
    """Browser saamne kholo taake search type hoti dikhe.

    Profile chuna ho to wohi account khulta hai, warna aam browser.
    """
    if profile:
        _launch_browser_profile(profile, profiles=profiles,
                                runner=runner)
    else:
        try:
            launch_installed_app("chrome", opener=opener, runner=runner)
        except Exception:
            (runner or (lambda cmd: subprocess.Popen(cmd)))(
                _app_command("chrome"))
    sleeper(2.5)
    try:
        gui.hotkey("win", "up")
    except Exception:
        pass
    sleeper(0.5)


def _visual_youtube(query, gui, sleeper, runner=None, opener=None,
                    profile=None, profiles=None, choice_index=0):
    """Video wali site saamne kholo, search type karo, pehli video chalao."""
    _visual_browser(gui, sleeper, runner, opener, profile, profiles)
    gui.hotkey("ctrl", "l")
    sleeper(0.4)
    _type_visible(gui, "youtube.com", interval=0.03)
    gui.press("enter")
    sleeper(3.0)
    if not query:
        return ["Video wali site khol di hai."]
    gui.press("/")  # search khana focus
    sleeper(0.5)
    _type_visible(gui, query)
    sleeper(0.5)
    gui.press("enter")
    sleeper(2.5)
    width, height = gui.size()
    # Chuni hui video par click (pehli, doosri, ...)
    gui.click(int(width * 0.32),
              int(height * min(0.42 + choice_index * 0.16, 0.9)))
    sleeper(1.0)
    return ["“%s” search karke pehli video chala di hai." % query]


def _visual_search(query, gui, sleeper, runner=None, opener=None,
                   profile=None, profiles=None):
    """Search site saamne kholo aur lafz type karke dikhao."""
    _visual_browser(gui, sleeper, runner, opener, profile, profiles)
    gui.hotkey("ctrl", "l")
    sleeper(0.4)
    _type_visible(gui, "google.com", interval=0.03)
    gui.press("enter")
    sleeper(2.5)
    _type_visible(gui, query)
    sleeper(0.5)
    gui.press("enter")
    sleeper(1.5)
    return ["“%s” search kar diya hai, saamne dekh lo." % query]


def _visual_settings(topic, gui, sleeper, opener=None):
    """Windows Settings saamne kholo, topic search type karo."""
    (opener or webbrowser.open)("ms-settings:")
    sleeper(2.5)
    if topic:
        gui.hotkey("ctrl", "f")
        sleeper(0.5)
        _type_visible(gui, topic)
        sleeper(0.8)
        gui.press("enter")
        sleeper(1.0)
        return ["Settings khol kar “%s” search kar diya hai." % topic]
    return ["Settings khol di hai."]


def perform_action(action, params=None, opener=None, runner=None,
                   youtube_fetcher=None, automator=None, speaker=None,
                   gui=None, launcher=None, apps=None, sleeper=None,
                   profiles=None):
    """Whitelist PC action chalao. Dict wapis: ok/message/url.

    Har kaam screen par saamne hota hai: desktop app khulti hai, naam
    search hota hai, message type hota dikhta hai. Message default mein
    kabhi khud send nahi hota — type karke ruk jata hai, Send tum dabao
    ge. Auto mode on ho tabhi khud send/call hota hai.
    """
    params = params or {}
    opener = opener or webbrowser.open
    runner = runner or (lambda cmd: subprocess.Popen(cmd))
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

    if action in ("youtube_home", "youtube_search"):
        query = _clean(params.get("query"), 200)
        if action == "youtube_search" and not query:
            raise ValueError("video ke liye naam chahiye")
        if params.get("ask_choice") and \
                params.get("choice_index") is None and query:
            results = _youtube_results(query, youtube_fetcher)
            if len(results) > 1:
                return {"ok": True, "needs_choice": True,
                        "choice_kind": "song",
                        "choices": [r["title"] for r in results],
                        "message": "Malik, “%s” ke kai natayej mile "
                                   "hain. Konsa chalun?" % query}
        vgui = visual_gui()
        if vgui is not None:
            steps = _visual_youtube(
                query, vgui, sleeper, runner, opener,
                params.get("profile"), profiles,
                int(params.get("choice_index") or 0))
            return {"ok": True, "visual": True, "steps": steps,
                    "message": steps[-1]}
        # Visual mumkin na ho (pyautogui nahi) to purana rasta, sach ke saath
        if not query:
            opener("https://www.youtube.com")
            return {"ok": True, "message": "Video khol diya hai Malik."}
        url = _first_youtube_video(query, youtube_fetcher) \
            if params.get("play", True) else None
        if not url:
            url = ("https://www.youtube.com/results?search_query=" +
                   urllib.parse.quote_plus(query))
        opener(url)
        return {"ok": True, "url": url,
                "message": "“%s” ki video chala di hai." % query}

    if action == "whatsapp_open":
        _visual_open_whatsapp(launcher, apps, opener, runner)
        return {"ok": True, "visual": True,
                "steps": ["Desktop app khol di hai."],
                "message": "Desktop app khol di hai, saamne dekh lo."}

    if action == "whatsapp_message":
        contact = _clean(params.get("contact"), 80)
        message = _clean(params.get("message"), 1000)
        phone = _phone_digits(params.get("phone"))
        if not message:
            raise ValueError("message khaali hai")
        auto = bool(params.get("auto"))
        who = contact or phone
        _visual_open_whatsapp(launcher, apps, opener, runner)
        sleeper(4.0)  # desktop app khulne do
        vgui = gui or _pyautogui()
        width, height = _visual_whatsapp_chat(who, vgui, sleeper)
        vgui.click(int(width * 0.58), height - 52)  # message wala khana
        sleeper(0.5)
        _type_visible(vgui, message)  # saamne type hoga
        steps = ["Desktop app khol di hai.",
                 "%s search karke chat khol di hai." % who,
                 "Message type kar diya hai."]
        if auto:
            sleeper(0.5)
            vgui.press("enter")
            return {"ok": True, "visual": True, "auto_sent": True,
                    "steps": steps + ["Message bhej diya hai."],
                    "message": "Auto mode: %s ko message bhej diya hai."
                               % who}
        return {"ok": True, "visual": True, "needs_confirm": True,
                "steps": steps,
                "message": "Message type kar diya hai Malik — parh kar "
                           "khud Send dabao, main khud send nahi karta."}

    if action == "whatsapp_call":
        contact = _clean(params.get("contact"), 80)
        phone = _phone_digits(params.get("phone"))
        script = _clean(params.get("script"), 600)
        auto = bool(params.get("auto"))
        who = contact or phone or "us banday"
        _visual_open_whatsapp(launcher, apps, opener, runner)
        sleeper(4.0)
        vgui = gui or _pyautogui()
        width, _height = _visual_whatsapp_chat(who, vgui, sleeper)
        steps = ["Desktop app khol di hai.",
                 "%s search karke chat khol di hai." % who]
        if auto:
            vgui.click(width - 190, 92)  # call wala button
            steps.append("Call laga di hai.")
            spoken = False
            if script:
                sleeper(4.0)
                (speaker or _speak_on_call)(script)
                spoken = True
                steps.append("Tumhari baat bol di hai.")
            return {"ok": True, "visual": True, "auto_call": True,
                    "spoken": spoken, "steps": steps,
                    "message": "Auto mode: %s ko call lagane ki koshish "
                               "kar di hai%s. Doosri taraf awaz saaf "
                               "janay ke liye virtual cable wala tareeqa "
                               "README mein hai."
                               % (who, " aur tumhari baat bol di hai"
                                  if spoken else "")}
        return {"ok": True, "visual": True, "steps": steps,
                "message": "Chat khol di hai Malik. Upar call wala "
                           "button dabao — Auto mode on karo to main "
                           "khud click karunga."}

    if action in ("open_mail", "browser_home"):
        vgui = visual_gui()
        if vgui is not None:
            _visual_browser(vgui, sleeper, runner, opener,
                            params.get("profile"), profiles)
            vgui.hotkey("ctrl", "l")
            sleeper(0.4)
            _type_visible(vgui, "mail.google.com"
                          if action == "open_mail" else "google.com",
                          interval=0.03)
            vgui.press("enter")
            sleeper(2.5)
            label = "Mail" if action == "open_mail" else "Search"
            return {"ok": True, "visual": True,
                    "steps": ["Browser khol diya hai.",
                              label + " saamne khol diya hai."],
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
            steps = _visual_search(query, vgui, sleeper, runner, opener,
                                   params.get("profile"), profiles)
            return {"ok": True, "visual": True, "steps": steps,
                    "message": steps[-1]}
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
            vgui = gui or _pyautogui()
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
        app, steps = _visual_generic_app(
            params.get("app_id") or app_name,
            search=search, text=text, gui=gui,
            launcher=launcher, apps=apps, opener=opener, runner=runner,
            sleeper=sleeper)
        return {"ok": True, "visual": True, "app": app["name"],
                "steps": steps, "message": steps[-1]}

    if action == "volume":
        direction = _clean(params.get("direction"), 10).lower()
        if direction not in ("up", "down", "mute"):
            raise ValueError("volume direction ghalat hai")
        runner(_volume_command(direction))
        label = {"up": "Awaz barha di hai.", "down": "Awaz kam kar di hai.",
                 "mute": "Awaz band/on kar di hai."}[direction]
        return {"ok": True, "message": label}

    raise ValueError("action allowed nahi hai: %s" % action)  # unreachable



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


POWER_ACTIONS = {"lock", "sleep", "restart", "shutdown"}


def perform_power(action, confirm=False, runner=None):
    """Lock/sleep/restart/shutdown — confirm ke baghair kabhi nahi."""
    if action not in POWER_ACTIONS:
        raise ValueError("ye power action allowed nahi hai")
    if not confirm:
        raise ValueError("pehle confirm karo")
    runner = runner or (lambda cmd: subprocess.Popen(cmd))
    system = platform.system()
    if system == "Windows":
        cmd = {
            "lock": ["rundll32.exe", "user32.dll,LockWorkStation"],
            "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState",
                      "0,1,0"],
            "restart": ["shutdown", "/r", "/t", "5"],
            "shutdown": ["shutdown", "/s", "/t", "5"],
        }[action]
    else:
        cmd = {
            "lock": ["loginctl", "lock-session"],
            "sleep": ["systemctl", "suspend"],
            "restart": ["systemctl", "reboot"],
            "shutdown": ["systemctl", "poweroff"],
        }[action]
    runner(cmd)
    label = {"lock": "PC lock kar diya hai.",
             "sleep": "PC sleep par ja raha hai.",
             "restart": "PC 5 second mein restart ho raha hai.",
             "shutdown": "PC 5 second mein band ho raha hai."}[action]
    return {"ok": True, "message": label}

# ---------------------------------------------------------- mobile remote
def lan_ip():
    """Is PC ka WiFi/LAN wala IP (mobile URL ke liye)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


class ServerConfig:
    def __init__(self, lan=False, pin=None, port=DEFAULT_PORT):
        self.lan = bool(lan)
        self.port = port
        self.pin = pin or (("%06d" % secrets.randbelow(1000000))
                           if self.lan else None)

    def mobile_url(self):
        return "http://%s:%d/" % (lan_ip(), self.port)


def check_pin(config, client_ip, supplied):
    """LAN par doosray device ke liye PIN lazmi; apna PC hamesha allowed."""
    if not config.lan:
        return True
    if client_ip in ("127.0.0.1", "::1"):
        return True
    return bool(config.pin) and secrets.compare_digest(
        str(supplied or ""), config.pin)


def qr_svg(url):
    """QR code SVG bytes, ya None agar qrcode package nahi hai."""
    try:
        import io
        import qrcode
        import qrcode.image.svg
        img = qrcode.make(url, image_factory=qrcode.image.svg.SvgImage)
        buf = io.BytesIO()
        img.save(buf)
        return buf.getvalue()
    except Exception:
        return None


# ------------------------------------------------------------------ server
class AronicHandler(http.server.SimpleHTTPRequestHandler):
    """Static files + voice/action/remote endpoints."""

    config = ServerConfig()

    # -- helpers ------------------------------------------------------
    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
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

    def _pin_ok(self):
        return check_pin(self.config, self.client_address[0],
                         self.headers.get("X-Aronic-Pin"))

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
        if path == "/api/status":
            local = self.client_address[0] in ("127.0.0.1", "::1")
            payload = {
                "ok": True,
                "lan": self.config.lan,
                "pin_required": bool(self.config.lan and not local),
                "whisper_available": whisper_available(),
                "silero_vad_available": silero_vad_available(),
                "openwakeword_available": openwakeword_available(),
                "whisper_model": WHISPER_MODEL,
                "whisper_models": list(WHISPER_MODELS),
                "actions": sorted(ALLOWED_ACTIONS),
            }
            if local and self.config.lan:
                # URL/PIN sirf PC wali screen ko — mobile ko kabhi nahi
                payload["mobile_url"] = self.config.mobile_url()
                payload["pin"] = self.config.pin
            self._send_json(200, payload)
            return
        if path == "/api/chrome-profiles":
            if not self._require_pin():
                return
            # Sirf profile naam — password/account data kabhi nahi
            self._send_json(200, {"ok": True,
                                  "profiles": scan_chrome_profiles()})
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
            self._proxy_ollama("/api/tags", None)
            return
        # Sirf interface files serve karo — LAN par poora folder
        # (code/bat files) download nahi hona chahiye.
        clean = urllib.parse.unquote(path)
        if clean in ("/", "/index.html", "/aronic.ico") or \
                (clean.startswith("/docs/") and ".." not in clean):
            super().do_GET()
            return
        self._send_json(404, {"error": "not found"})

    # -- POST ---------------------------------------------------------
    def do_POST(self):
        path = self.path.split("?")[0]
        if path == "/api/speak":
            self._handle_speak()
        elif path == "/api/transcribe":
            self._handle_transcribe()
        elif path == "/api/wake-check":
            self._handle_wake_check()
        elif path == "/api/action":
            self._handle_action()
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
            body = self._read_body(262144)
            if body is None:
                self._send_json(400, {"error": "bad request body"})
                return
            self._proxy_ollama(path.replace("/api/ollama", "/api"), body)
        else:
            self._send_json(404, {"error": "not found"})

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
                "error": "pyautogui install nahi hai — Auto mode ke liye "
                         "chahiye",
                "hint": "pip install pyautogui",
            })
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
        """Mobile chat ke liye Ollama tak pul — phone ka localhost PC nahi."""
        if not self._require_pin():
            return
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
                    self.wfile.write(chunk)
                    self.wfile.flush()
        except urllib.error.HTTPError as exc:
            self._send_json(exc.code, {"error": "Local model: %s" % exc.reason})
        except Exception:
            self._send_json(502, {"error": "Local model nahi chal raha PC par"})

    def log_message(self, fmt, *args):  # console saaf rakho
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def find_free_port(start=DEFAULT_PORT):
    """Return the first free TCP port at or after ``start``."""
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("No free port found near %d" % start)


def make_server(port, directory=HERE, lan=False, pin=None):
    config = ServerConfig(lan=lan, pin=pin, port=port)
    handler_cls = type("BoundAronicHandler", (AronicHandler,),
                       {"config": config})
    handler = functools.partial(handler_cls, directory=directory)
    host = "0.0.0.0" if lan else "127.0.0.1"
    server = http.server.ThreadingHTTPServer((host, port), handler)
    config.port = server.server_address[1]
    server.aronic_config = config
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run ARONIC AI locally")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help="port to serve on (default: %(default)s)")
    parser.add_argument("--no-browser", action="store_true",
                        help="do not open the browser automatically")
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
        server = make_server(port, lan=args.lan)
    except OSError:
        port = find_free_port(args.port + 1)
        server = make_server(port, lan=args.lan)

    config = server.aronic_config
    url = "http://127.0.0.1:%d/" % config.port
    print("ARONIC AI is running at", url)
    if args.lan:
        print("Mobile remote ON hai. Phone ko usi WiFi par rakho aur ye kholo:")
        print("  ", config.mobile_url())
        print("   PIN:", config.pin, "(phone par ye PIN lagana hoga)")
        print("   Ghar se bahir ke liye Tailscale lagao, phir Tailscale "
              "wala IP istemal karo.")
    print("For the real brain, keep Ollama running (ollama serve) with a model pulled.")
    print("Press Ctrl+C to stop.")
    preload_ollama_async()  # local model garam rakho, pehla jawab fori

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
