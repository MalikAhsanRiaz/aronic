"""Voice: wake-word detection, session state machine, STT/TTS adapters.

Wake-word detection works on transcripts (the microphone/audio side lives
in the existing app).  STT/TTS backends are optional and lazy: when
faster-whisper / edge-tts are not installed, ``transcribe``/``synthesize``
raise :class:`NotAvailableError` with an install hint instead of faking
output.  Injected backend callables make everything unit-testable.
"""
from __future__ import annotations

import importlib.util
import inspect
import math
import re
import threading
from typing import Any, Callable, Optional

# Language detection lives in the sibling language module; fall back to a
# minimal local detector so this module works standalone.
try:  # pragma: no cover - depends on sibling module presence
    from .language import detect_language  # type: ignore
except Exception:  # ImportError or a broken sibling must not break voice
    _URDU_SCRIPT = re.compile(r"[\u0600-\u06FF]")
    _ROMAN_URDU = {
        "karo", "kholo", "bhejo", "chalao", "lagao", "batao", "hai",
        "mera", "meri", "mujhe", "aur", "par", "kya", "nahi", "haan",
        "ruk", "jao", "band", "shuru", "awaz", "tez", "kam",
    }

    def detect_language(text: str) -> str:
        """Minimal fallback: 'ur' (Urdu script), 'roman_ur' or 'en'."""
        text = text or ""
        if _URDU_SCRIPT.search(text):
            return "ur"
        words = set(re.findall(r"[a-z]+", text.lower()))
        if words & _ROMAN_URDU:
            return "roman_ur"
        return "en"


class NotAvailableError(RuntimeError):
    """Raised when an optional voice backend is not installed/connected."""


# --------------------------------------------------------------------------
# Wake word
# --------------------------------------------------------------------------
class WakeWordDetector:
    """Detect/strip the wake phrase in a transcript (EN, Roman, Urdu)."""

    URDU_PHRASES = ("اے ایرونی", "ایرونی", "ارونی", "اے ایرونک", "ایرونک",
                    "اے ارونک", "ارونک")
    # Aam STT ghalat-sunai (mishearings). Ye alfaaz aam English nahi
    # hain, is liye false trigger ka khatra kam hai; "electronic"
    # jaisay alfaaz whole-word match ki wajah se kabhi nahi phanstay.
    MISHEARD = ("hey aaronic", "aaronic", "aronik")

    def __init__(self, phrases: tuple[str, ...] = ("hey aroni", "aroni",
                                                   "hey aronic", "aronic",
                                                   "hey aronik")):
        phrases = tuple(phrases) + tuple(
            p for p in self.MISHEARD if p not in phrases)
        merged = list(phrases)
        for phrase in self.URDU_PHRASES:
            if phrase not in merged:
                merged.append(phrase)
        # Longest first so "hey aronic" wins over bare "aronic".
        self.phrases = tuple(sorted(merged, key=len, reverse=True))

    @staticmethod
    def _normalize(text: str) -> str:
        text = (text or "").lower()
        text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text, flags=re.UNICODE)
        return re.sub(r"\s+", " ", text).strip()

    def _match(self, transcript: str) -> Optional[str]:
        """Return the wake phrase found as whole words, or None."""
        normalized = self._normalize(transcript)
        if not normalized:
            return None
        padded = f" {normalized} "
        for phrase in self.phrases:
            if f" {self._normalize(phrase)} " in padded:
                return phrase
        return None

    def detect(self, transcript: str) -> bool:
        return self._match(transcript) is not None

    def _match_at_start(self, transcript: str) -> Optional[str]:
        """Wake phrase sirf jumlay ke shuru mein ho to wo phrase."""
        normalized = self._normalize(transcript)
        for phrase in self.phrases:  # longest first
            p = self._normalize(phrase)
            if normalized == p or normalized.startswith(p + " "):
                return phrase
        return None

    def detect_at_start(self, transcript: str) -> bool:
        """Room-Mode wake check: naam shuru mein ho tab hi jago.

        ``detect`` kahin bhi naam milne par True deta hai, is liye
        "main aronic ke baare mein soch raha tha" jaisi aam guftagu
        bhi jaga deti thi (false trigger). Room/continuous listening
        ke liye ye wala istemal karo; naam ke baad command bhi chalegi
        ("aronic chrome kholo").
        """
        return self._match_at_start(transcript) is not None

    def wake_command(self, transcript: str) -> Optional[str]:
        """Start-wake ke baad wala command, warna None.

        Wake naam akela ho to "" (sirf jagna hai, command abhi nahi);
        naam shuru mein na ho to None (soye raho).
        """
        if not self.detect_at_start(transcript):
            return None
        return self.strip_wake(transcript, require_start=True)

    def strip_wake(self, transcript: str,
                   require_start: bool = False) -> str:
        """Return the command text with the wake phrase removed.

        Case of the remaining command is preserved.  If no wake phrase is
        present the transcript is returned stripped but otherwise intact.
        With ``require_start`` a mid-sentence mention is left untouched.
        """
        text = (transcript or "").strip()
        phrase = (self._match_at_start(text) if require_start
                  else self._match(text))
        if phrase is None:
            return text
        pattern = re.compile(
            r"(?<!\w)" + re.escape(phrase) + r"(?!\w)",
            flags=re.IGNORECASE | re.UNICODE)
        cleaned = pattern.sub(" ", text, count=1)
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned.strip(" ,.!?;:-").strip()


# --------------------------------------------------------------------------
# Stop / barge-in words
# --------------------------------------------------------------------------
# Sirf POORA jumla in mein se ho tab stop hai. "chrome band karo" ya
# "youtube roko" mein cheez ka naam hai, wo close/pause hai, emergency
# stop nahi; "Ali ko message bhejo ke ruko" bhi message hai, stop nahi.
STOP_PHRASES = frozenset({
    "stop", "stop karo", "stop kar do", "stop please", "please stop",
    "ruko", "ruk", "ruk jao", "ruk ja", "roko", "rok do",
    "band karo", "band kar do", "awaz band karo", "awaaz band karo",
    "bolna band karo", "chup karo", "chup ho jao", "bas karo",
    "khamosh ho jao", "emergency stop",
    "رکو", "رک جاؤ", "رک جاو", "بند کرو", "بس کرو", "چپ کرو",
    "آواز بند کرو", "خاموش ہو جاؤ",
})
_WAKE_PREFIX = re.compile(
    r"^(?:hey\s+)?(?:aroni|aronic|aronik|aaronic)\s+", re.IGNORECASE)


def is_stop_command(transcript: str) -> bool:
    """True jab poora jumla sirf rukne ka hukm ho (barge-in ke liye).

    Wake naam, "please"/"zara" aagay peechay ho to bhi chalega:
    "aronic ruko", "zara band karo please". Cheez ke saath wala
    "band karo" (chrome/gana) False hai.
    """
    text = WakeWordDetector._normalize(transcript)
    text = _WAKE_PREFIX.sub("", text)
    text = re.sub(r"^(?:please|zara|jaldi)\s+", "", text)
    text = re.sub(r"\s+(?:please|zara)$", "", text)
    return text in STOP_PHRASES


# --------------------------------------------------------------------------
# Voice activity detection (energy VAD, pure stdlib)
# --------------------------------------------------------------------------
# Browser/Silero VAD na ho to ye fallback hai: adaptive noise floor
# (pankha/AC ka shor khud seekhta hai), hysteresis, pre-roll (pehla
# harf na kate) aur hangover (jumlay ke beech ki chhoti khamoshi par
# recording band na ho — Roman Urdu mein ruk ruk kar bolna aam hai).
# Bohat zyada shor mein energy VAD speech/shor alag nahi kar sakta;
# wahan Silero VAD (aronic.py) hi behtar hai.
from dataclasses import dataclass


@dataclass
class VADConfig:
    sample_rate: int = 16000
    frame_ms: int = 20
    hangover_ms: int = 800      # itni khamoshi ke baad jumla khatam
    min_speech_ms: int = 120    # is se chhoti awaz = click/khatka
    pre_roll_ms: int = 300      # shuru se pehle ka hissa mehfooz
    post_roll_ms: int = 200
    max_speech_ms: int = 30000  # zabardasti cut, recording phanse na
    abs_threshold: float = 0.012
    start_factor: float = 3.0   # noise floor se itna oopar = speech
    end_factor: float = 1.8     # hysteresis: band honay ki hadd neechi
    confirm_frames: int = 2     # lagataar frames, aik click na jagaye
    calibration_frames: int = 5  # shuru mein kamray ka shor naapo


def frame_rms(samples) -> float:
    """RMS of one frame of float samples in [-1, 1] (list ya array)."""
    total, count = 0.0, 0
    for s in samples:
        total += float(s) * float(s)
        count += 1
    return math.sqrt(total / count) if count else 0.0


class EnergyVAD:
    """Streaming VAD: har frame ``push_frame`` karo, events lo.

    Returns "speech_start" / "speech_end" / None. ``speech_end`` ke
    baad ``last_speech_ms`` bataata hai boli kitni lambi thi —
    ``min_speech_ms`` se chhoti ho to caller use phenk de (click tha).
    Shuru ke ``calibration_frames`` mein kamray ka shor naapta hai,
    is liye mic khulte hi aik pal ki khamoshi behtar hai.
    """

    def __init__(self, config: Optional[VADConfig] = None):
        self.cfg = config or VADConfig()
        self.noise_floor = 0.004
        self.in_speech = False
        self.speech_ms = 0.0
        self.silence_ms = 0.0
        self.last_speech_ms = 0.0
        self._confirm = 0
        self._calibrated = 0

    @property
    def start_threshold(self) -> float:
        return max(self.cfg.abs_threshold,
                   self.noise_floor * self.cfg.start_factor)

    @property
    def end_threshold(self) -> float:
        return max(self.cfg.abs_threshold * 0.7,
                   self.noise_floor * self.cfg.end_factor)

    def _adapt_floor(self, rms: float, rate: float = 0.05) -> None:
        # Floor ko speech jitna oopar na janay do, warna halki awaz
        # kabhi threshold paar hi nahi karegi.
        target = min(rms, 0.02)
        self.noise_floor = (1 - rate) * self.noise_floor + rate * target

    def push_frame(self, samples) -> Optional[str]:
        cfg = self.cfg
        duration = len(samples) * 1000.0 / cfg.sample_rate
        rms = frame_rms(samples)
        if self._calibrated < cfg.calibration_frames and not self.in_speech:
            self._calibrated += 1
            self._adapt_floor(rms, rate=0.4)
            return None
        if not self.in_speech:
            if rms > self.start_threshold:
                self._confirm += 1
                if self._confirm >= cfg.confirm_frames:
                    self.in_speech = True
                    self.speech_ms = self._confirm * duration
                    self.silence_ms = 0.0
                    self._confirm = 0
                    return "speech_start"
            else:
                self._confirm = 0
                self._adapt_floor(rms)
            return None
        # speech chal rahi hai
        if rms > self.end_threshold:
            self.speech_ms += duration
            self.silence_ms = 0.0
        else:
            self.silence_ms += duration
        if (self.silence_ms >= cfg.hangover_ms
                or self.speech_ms >= cfg.max_speech_ms):
            self.in_speech = False
            self.last_speech_ms = self.speech_ms
            self.speech_ms = 0.0
            self.silence_ms = 0.0
            return "speech_end"
        return None


def segment_speech(samples, config: Optional[VADConfig] = None
                   ) -> list[tuple[float, float]]:
    """Offline VAD: (start_s, end_s) hisay jahan boli hai.

    Hangover se chhoti khamoshi jumla nahi todti, min_speech se
    chhota khatka phenk diya jata hai, pre/post-roll se kinare
    mehfooz rehte hain. Khaali/shor-only audio par [].
    """
    cfg = config or VADConfig()
    samples = list(samples)
    frame = max(1, int(cfg.sample_rate * cfg.frame_ms / 1000))
    levels = [frame_rms(samples[i:i + frame])
              for i in range(0, len(samples), frame)]
    if not levels:
        return []
    ordered = sorted(levels)
    floor = ordered[min(len(ordered) - 1, int(len(ordered) * 0.2))]
    threshold = max(cfg.abs_threshold, min(floor, 0.02) * cfg.start_factor)
    voiced = [lvl > threshold for lvl in levels]
    # runs banao, hangover tak ke gap jodo
    gap_frames = max(0, round(cfg.hangover_ms / cfg.frame_ms))
    runs: list[list[int]] = []
    for i, is_voiced in enumerate(voiced):
        if not is_voiced:
            continue
        if runs and i - runs[-1][1] - 1 <= gap_frames:
            runs[-1][1] = i
            runs[-1][2] += 1
        else:
            runs.append([i, i, 1])
    min_frames = cfg.min_speech_ms / cfg.frame_ms
    total_s = len(samples) / cfg.sample_rate
    segments: list[tuple[float, float]] = []
    for start_f, end_f, voiced_frames in runs:
        if voiced_frames < min_frames:
            continue
        start = max(0.0, start_f * cfg.frame_ms / 1000
                    - cfg.pre_roll_ms / 1000)
        end = min(total_s, (end_f + 1) * cfg.frame_ms / 1000
                  + cfg.post_roll_ms / 1000)
        if segments and start <= segments[-1][1]:
            segments[-1] = (segments[-1][0], max(segments[-1][1], end))
        else:
            segments.append((round(start, 3), round(end, 3)))
    return segments


# --------------------------------------------------------------------------
# Microphone device selection
# --------------------------------------------------------------------------
def _device_field(device: Any, name: str) -> str:
    if isinstance(device, dict):
        return str(device.get(name) or "")
    return str(getattr(device, name, "") or "")


def select_microphone(devices, preferred_id: str = "",
                      preferred_label: str = "") -> Optional[Any]:
    """enumerateDevices ki list se sahi mic chuno, warna None.

    Saved deviceId Windows par badal jata hai (headset nikla, browser
    restart) — purani id na mile to exact constraint Overconstrained
    error deti thi aur mic khulta hi nahi tha. Tarteeeb: saved id,
    phir label ka hissa, phir asal (non-pseudo) device, phir pehla.
    "Default -"/"Communications -" pseudo devices sab se aakhir mein.
    """
    mics = [d for d in (devices or [])
            if _device_field(d, "kind") in ("", "audioinput")]
    if not mics:
        return None
    if preferred_id:
        for d in mics:
            if _device_field(d, "deviceId") == preferred_id:
                return d
    if preferred_label:
        needle = preferred_label.lower()
        for d in mics:
            if needle in _device_field(d, "label").lower():
                return d

    def pseudo(d) -> bool:
        label = _device_field(d, "label").lower()
        return (label.startswith(("default -", "communications -"))
                or _device_field(d, "deviceId") in ("default",
                                                    "communications"))

    for d in mics:
        if not pseudo(d):
            return d
    return mics[0]


# --------------------------------------------------------------------------
# Voice session state machine
# --------------------------------------------------------------------------
class VoiceSession:
    """Interruptible voice-session state machine.

    States: ``idle -> listening -> thinking -> speaking -> idle``, with
    ``interrupt()`` taking ``speaking -> listening`` (barge-in) and
    ``stop()`` as an emergency stop from any state to ``stopped``.

    Invalid transitions consistently return ``False`` and leave the state
    unchanged (they never raise).  ``stop()`` and ``reset()`` always
    succeed and return ``True``.
    """

    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    STOPPED = "stopped"

    def __init__(self):
        self.state = self.IDLE
        self.last_transcript = ""
        self.history: list[str] = [self.IDLE]

    def _go(self, state: str) -> bool:
        self.state = state
        self.history.append(state)
        return True

    def wake(self) -> bool:
        """Wake word heard: idle -> listening."""
        if self.state != self.IDLE:
            return False
        return self._go(self.LISTENING)

    def heard(self, text: str) -> bool:
        """Final transcript received: listening -> thinking."""
        if self.state != self.LISTENING or not (text or "").strip():
            return False
        self.last_transcript = text.strip()
        return self._go(self.THINKING)

    def respond_start(self) -> bool:
        """Response playback begins: thinking -> speaking."""
        if self.state != self.THINKING:
            return False
        return self._go(self.SPEAKING)

    def respond_done(self) -> bool:
        """Response finished: speaking -> idle."""
        if self.state != self.SPEAKING:
            return False
        return self._go(self.IDLE)

    def interrupt(self) -> bool:
        """Barge-in: speaking/thinking -> listening.

        Sochtay hue bhi "ruko" sunna chahiye — warna pending jawab
        bolna shuru kar deta hai jab user pehle hi rok chuka ho.
        Caller pending response cancel kare jab ye True de.
        """
        if self.state not in (self.SPEAKING, self.THINKING):
            return False
        return self._go(self.LISTENING)

    def stop(self) -> bool:
        """Emergency stop: any state -> stopped."""
        return self._go(self.STOPPED)

    def reset(self) -> bool:
        """Back to idle (also clears the emergency stop)."""
        self.last_transcript = ""
        return self._go(self.IDLE)


# --------------------------------------------------------------------------
# STT / TTS adapters
# --------------------------------------------------------------------------
def _call_backend(fn: Callable[..., Any], *args: Any) -> Any:
    """Call a backend with as many of ``args`` as it accepts."""
    try:
        params = [p for p in inspect.signature(fn).parameters.values()
                  if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        variadic = any(p.kind == p.VAR_POSITIONAL
                       for p in inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        return fn(*args)
    if variadic:
        return fn(*args)
    return fn(*args[:len(params)])


# Roman Urdu prompt: transcript Roman script mein aye (command parser
# Roman alfaaz pehchanta hai) aur aam naam/hukm pehle se maloom hon.
# aronic.py ka WHISPER_INITIAL_PROMPT bhi yehi hai — dono aik rakho.
WHISPER_INITIAL_PROMPT = (
    "Assalam o alaikum Malik, main ARONIC hoon. Roman Urdu mein baat karo. "
    "Aronic suno, kaisay ho, YouTube par gana chalao, WhatsApp kholo, "
    "message karo, call karo, Google par search karo, awaz kam karo, "
    "awaz zyada karo, briefing sunao, khabrain sunao, reminder lagao, "
    "timer lagao, screen dekho, file kholo, ruko, band karo, "
    "shukriya, Allah Hafiz.")
_PROMPT_ECHOES = (
    "assalam o alaikum malik, main aronic hoon",
    "roman urdu mein baat karo",
    "roman urdu aur urdu mein baat ho rahi hai",
)
# Khamoshi/shor par Whisper ki mashhoor hallucination — sirf poora
# transcript yehi ho tab phenko, jumlay ke andar ho to asli ho sakti hai.
_HALLUCINATIONS = frozenset({
    "thank you for watching", "thanks for watching",
    "subtitles by the amara.org community", "please subscribe",
})
# App ki zubaan ke naam -> Whisper language code. "roman_ur"/"mixed"
# seedha Whisper ko dena invalid-language error deta tha; Roman Urdu
# ke liye "ur" hint + Roman prompt sahi jodi hai. "auto" = khud pehchano.
STT_LANGUAGE_MAP = {"roman_ur": "ur", "mixed": "ur", "ur": "ur",
                    "urdu": "ur", "en": "en", "english": "en",
                    "hi": "hi", "auto": None, "": None}


def whisper_language(language: Optional[str]) -> Optional[str]:
    """App language naam ko Whisper code mein badlo (None = auto)."""
    if language is None:
        return None
    key = str(language).strip().lower()
    return STT_LANGUAGE_MAP.get(key, key or None)


def clean_transcript(text: str) -> str:
    """Prompt ki goonj aur khamoshi-wali hallucination hatao."""
    text = " ".join((text or "").split()).strip()
    for echo in _PROMPT_ECHOES:
        idx = text.lower().find(echo)
        while idx >= 0:
            text = " ".join((text[:idx] + " "
                             + text[idx + len(echo):]).split())
            text = text.strip(" .,!?")
            idx = text.lower().find(echo)
    if text.lower().strip(" .,!?") in _HALLUCINATIONS:
        return ""
    return text.strip()


class STTAdapter:
    """Speech-to-text via faster-whisper when installed, else honest error.

    ``backend`` may be a callable ``(audio_path[, language]) -> str|dict``
    or an object with a ``transcribe`` method (injected in tests); a
    backend accepting ``**kwargs`` also receives ``transcribe_kwargs``.

    Default zubaan ka ishara Roman Urdu hai (``language_hint``):
    Whisper ko "ur" + Roman-Urdu initial prompt milta hai, beam 5,
    temperature 0, naram VAD — mixed English/Urdu/Roman Urdu hukm
    saaf ate hain aur aadha jumla bhi best-guess wapis ata hai.
    ``transcribe(language="en")`` ya ``"auto"`` se badal sakte ho.
    """

    def __init__(self, backend: Any = None, model_size: str = "small",
                 language_hint: Optional[str] = "roman_ur",
                 beam_size: int = 5,
                 initial_prompt: str = WHISPER_INITIAL_PROMPT):
        self.backend = backend
        self.model_size = model_size
        self.language_hint = language_hint
        self.beam_size = beam_size
        self.initial_prompt = initial_prompt
        self._model = None
        self._model_lock = threading.Lock()

    def availability(self) -> bool:
        return (self.backend is not None
                or importlib.util.find_spec("faster_whisper") is not None)

    def availability_info(self) -> dict[str, Any]:
        return {"available": self.availability(),
                "backend": "faster_whisper",
                "install_hint": "pip install faster-whisper"}

    def transcribe_kwargs(self, language: Optional[str] = None
                          ) -> dict[str, Any]:
        """faster-whisper ko janay walay kwargs (test/inspect ke liye)."""
        hint = self.language_hint if language is None else language
        return {
            "language": whisper_language(hint),
            "beam_size": self.beam_size,
            "temperature": 0,
            "condition_on_previous_text": False,
            "without_timestamps": True,
            "vad_filter": True,
            "vad_parameters": {
                "threshold": 0.25,
                "min_speech_duration_ms": 50,
                "min_silence_duration_ms": 700,
                "speech_pad_ms": 500,
            },
            "no_speech_threshold": 0.7,
            "log_prob_threshold": -1.8,
            "compression_ratio_threshold": 2.4,
            "initial_prompt": self.initial_prompt,
        }

    def _load_model(self):
        # Model aik dafa load ho — har transcribe par dobara load
        # karna jawab ko seconds sust kar deta tha.
        if self._model is None:
            with self._model_lock:
                if self._model is None:
                    from faster_whisper import WhisperModel  # type: ignore
                    self._model = WhisperModel(
                        self.model_size, device="cpu", compute_type="int8")
        return self._model

    def transcribe(self, audio_path: str,
                   language: Optional[str] = None) -> str:
        kwargs = self.transcribe_kwargs(language)
        if self.backend is not None:
            fn = getattr(self.backend, "transcribe", self.backend)
            try:
                accepts_kwargs = any(
                    p.kind == p.VAR_KEYWORD
                    for p in inspect.signature(fn).parameters.values())
            except (TypeError, ValueError):
                accepts_kwargs = False
            if accepts_kwargs:
                outcome = fn(audio_path, **kwargs)
            else:
                outcome = _call_backend(fn, audio_path, kwargs["language"])
            if isinstance(outcome, dict):
                return clean_transcript(str(outcome.get("text", "")))
            text = getattr(outcome, "text", outcome)
            return clean_transcript(str(text))
        if importlib.util.find_spec("faster_whisper") is None:
            raise NotAvailableError(
                "Speech-to-text is not available: faster-whisper is not "
                "installed. Install it with: pip install faster-whisper")
        segments, _info = self._load_model().transcribe(audio_path,
                                                        **kwargs)
        return clean_transcript("".join(seg.text for seg in segments))


class TTSAdapter:
    """Text-to-speech via edge-tts when installed, else honest error.

    ``backend`` may be a callable ``(text[, output_path]) -> path`` or an
    object with a ``synthesize`` method (injected in tests).
    """

    def __init__(self, backend: Any = None,
                 voice: str = "en-US-AriaNeural"):
        self.backend = backend
        self.voice = voice

    def availability(self) -> bool:
        return (self.backend is not None
                or importlib.util.find_spec("edge_tts") is not None)

    def availability_info(self) -> dict[str, Any]:
        return {"available": self.availability(), "backend": "edge_tts",
                "install_hint": "pip install edge-tts"}

    def synthesize(self, text: str,
                   output_path: Optional[str] = None) -> Any:
        if not (text or "").strip():
            raise ValueError("Nothing to synthesize: text is empty")
        if self.backend is not None:
            fn = getattr(self.backend, "synthesize", self.backend)
            return _call_backend(fn, text, output_path)
        if importlib.util.find_spec("edge_tts") is None:
            raise NotAvailableError(
                "Text-to-speech is not available: edge-tts is not "
                "installed. Install it with: pip install edge-tts")
        if not output_path:
            raise ValueError("output_path is required for edge-tts")
        import asyncio

        import edge_tts  # type: ignore
        communicate = edge_tts.Communicate(text, self.voice)
        asyncio.run(communicate.save(output_path))
        return output_path


@dataclass
class VoiceSettings:
    """User voice preferences; browser mic constraints banti hain inse."""
    wake_word: str = "hey aroni"
    continuous_listening: bool = False  # sirf user consent se ON
    noise_suppression: bool = True
    echo_cancellation: bool = True
    auto_gain: bool = True
    microphone_id: str = ""
    microphone_label: str = ""  # id badal jaye to label se pehchano
    language: str = "roman_ur"
    interruptible: bool = True
    vad_hangover_ms: int = 800   # jumlay ke beech itni khamoshi bardasht
    vad_min_speech_ms: int = 120
    vad_pre_roll_ms: int = 300
    def vad_config(self) -> VADConfig:
        return VADConfig(hangover_ms=self.vad_hangover_ms,
                         min_speech_ms=self.vad_min_speech_ms,
                         pre_roll_ms=self.vad_pre_roll_ms)
    def mic_constraints(self, available_ids=None):
        """getUserMedia constraints.

        ``available_ids`` (enumerateDevices se) diya jaye aur saved
        mic us mein na ho to deviceId chhor do — warna browser
        OverconstrainedError de kar mic kholta hi nahi (saved id
        Windows par badal jati hai). Bina list ke purana rawaiya.
        """
        audio = {"echoCancellation": self.echo_cancellation,
                 "noiseSuppression": self.noise_suppression,
                 "autoGainControl": self.auto_gain, "channelCount": 1}
        if self.microphone_id and (available_ids is None
                                   or self.microphone_id in available_ids):
            audio["deviceId"] = {"exact": self.microphone_id}
        return {"audio": audio}
    def to_dict(self):
        return dict(self.__dict__)
    @classmethod
    def from_dict(cls, data):
        data = data or {}
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
