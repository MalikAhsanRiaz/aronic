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
import re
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

    URDU_PHRASES = ("اے ایرونی", "ایرونی", "ارونی", "اے ایرونک", "ایرونک")

    def __init__(self, phrases: tuple[str, ...] = ("hey aroni", "aroni",
                                                   "hey aronic", "aronic",
                                                   "hey aronik")):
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

    def strip_wake(self, transcript: str) -> str:
        """Return the command text with the wake phrase removed.

        Case of the remaining command is preserved.  If no wake phrase is
        present the transcript is returned stripped but otherwise intact.
        """
        text = (transcript or "").strip()
        phrase = self._match(text)
        if phrase is None:
            return text
        pattern = re.compile(
            r"(?<!\w)" + re.escape(phrase) + r"(?!\w)",
            flags=re.IGNORECASE | re.UNICODE)
        cleaned = pattern.sub(" ", text, count=1)
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned.strip(" ,.!?;:-").strip()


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
        """Barge-in: speaking -> listening. True only if it was speaking."""
        if self.state != self.SPEAKING:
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


class STTAdapter:
    """Speech-to-text via faster-whisper when installed, else honest error.

    ``backend`` may be a callable ``(audio_path[, language]) -> str|dict``
    or an object with a ``transcribe`` method (injected in tests).
    """

    def __init__(self, backend: Any = None, model_size: str = "small"):
        self.backend = backend
        self.model_size = model_size

    def availability(self) -> bool:
        return (self.backend is not None
                or importlib.util.find_spec("faster_whisper") is not None)

    def availability_info(self) -> dict[str, Any]:
        return {"available": self.availability(),
                "backend": "faster_whisper",
                "install_hint": "pip install faster-whisper"}

    def transcribe(self, audio_path: str,
                   language: Optional[str] = None) -> str:
        if self.backend is not None:
            fn = getattr(self.backend, "transcribe", self.backend)
            outcome = _call_backend(fn, audio_path, language)
            if isinstance(outcome, dict):
                return str(outcome.get("text", "")).strip()
            text = getattr(outcome, "text", outcome)
            return str(text).strip()
        if importlib.util.find_spec("faster_whisper") is None:
            raise NotAvailableError(
                "Speech-to-text is not available: faster-whisper is not "
                "installed. Install it with: pip install faster-whisper")
        # Real backend, lazy import (downloads/loads the model on first use).
        from faster_whisper import WhisperModel  # type: ignore
        model = WhisperModel(self.model_size)
        segments, _info = model.transcribe(audio_path, language=language)
        return "".join(seg.text for seg in segments).strip()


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


from dataclasses import dataclass, field as _field

@dataclass
class VoiceSettings:
    """User voice preferences; browser mic constraints banti hain inse."""
    wake_word: str = "hey aroni"
    continuous_listening: bool = False  # sirf user consent se ON
    noise_suppression: bool = True
    echo_cancellation: bool = True
    auto_gain: bool = True
    microphone_id: str = ""
    language: str = "roman_ur"
    interruptible: bool = True
    def mic_constraints(self):
        audio = {"echoCancellation": self.echo_cancellation,
                 "noiseSuppression": self.noise_suppression,
                 "autoGainControl": self.auto_gain, "channelCount": 1}
        if self.microphone_id:
            audio["deviceId"] = {"exact": self.microphone_id}
        return {"audio": audio}
    def to_dict(self):
        return dict(self.__dict__)
    @classmethod
    def from_dict(cls, data):
        data = data or {}
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
