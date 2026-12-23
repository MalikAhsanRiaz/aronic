"""Pure text helpers extracted from aronic.py (first monolith extraction).

Everything here is stdlib-only, stateless and side-effect free: TTS text
preparation, Whisper transcript cleanup, and the small string normalisers
the launcher uses for action params and Ollama model names. Bodies were
moved verbatim from aronic.py; aronic.py re-imports every name below so
existing ``aronic.<name>`` callers and tests keep working unchanged.
See docs/AUDIT.md for the extraction/deprecation plan.
"""
from __future__ import annotations

import re

__all__ = [
    "_TTS_EXPANSIONS",
    "prepare_tts_text",
    "_WHISPER_PROMPT_ECHOES",
    "_clean_transcript",
    "normalize_model_name",
    "_clean",
    "_phone_digits",
]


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
    text = re.sub(r"https?://\S+", " ", text or "")
    text = re.sub(r"[\U0001F300-\U0001FAFF☀-➿✅⏰•]", " ", text)
    for pattern, repl in _TTS_EXPANSIONS:
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
    text = text.replace(";", ", ").replace(":", ", ")
    text = re.sub(r"\.{3,}", "... ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


# ----------------------------------------------------------------- voice in
# Whisper kabhi prompt khud dohra deta hai — ye tukray transcript se hatao.
_WHISPER_PROMPT_ECHOES = (
    "assalam o alaikum malik, main aronic hoon",
    "roman urdu mein baat karo",
    "roman urdu aur urdu mein baat ho rahi hai",
)


def _clean_transcript(text):
    """Prompt ki goonj aur fazool khaali jagah transcript se hatao."""
    text = " ".join((text or "").split()).strip()
    for echo in _WHISPER_PROMPT_ECHOES:
        idx = text.lower().find(echo)
        while idx >= 0:
            text = (text[:idx] + " " +
                    text[idx + len(echo):]).strip(" .,!?")
            text = " ".join(text.split())
            idx = text.lower().find(echo)
    return text.strip()


# ------------------------------------------------------------- normalisers
def normalize_model_name(name):
    """Model naam compare ke liye: chhota harf, :latest hatao.
    'qwen3' aur 'qwen3:latest' aik hi hain; 'qwen3:8b' alag tag hai."""
    n = str(name or "").strip().lower()
    if n.endswith(":latest"):
        n = n[:-len(":latest")]
    return n


def _clean(value, limit=300):
    return str(value or "").strip()[:limit]


def _phone_digits(value):
    digits = re.sub(r"\D", "", str(value or ""))
    return digits if 7 <= len(digits) <= 15 else ""
