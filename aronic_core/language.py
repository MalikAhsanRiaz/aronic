"""Language detection for ARONIC commands.

Three written forms are expected from the user:

* ``en``       -- plain English ("open Chrome and search Python")
* ``ur``       -- Urdu script ("کروم کھولو")
* ``roman_ur`` -- Roman Urdu ("Chrome kholo", "ruk jao")
* ``mixed``    -- Urdu script mixed with Latin text, or strong Roman-Urdu
  markers combined with English verbs ("YouTube par videos search karo")

Pure stdlib; no model, no network.
"""
from __future__ import annotations

import re
import unicodedata

# Arabic/Urdu script blocks (Urdu uses Arabic script plus extensions).
_URDU_RE = re.compile(
    "[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]"
)
_LATIN_RE = re.compile(r"[A-Za-z]")
_WORD_RE = re.compile(r"[a-z]+")

# Roman-Urdu marker words.  Deliberately excludes words that are also
# ordinary English ("main", "band", "kar" is fine, "to" is not a marker).
ROMAN_URDU_MARKERS = {
    "kholo", "khol", "khul", "bhejo", "bhej", "karo", "kar", "karke",
    "par", "aur", "mein", "men", "hai", "hain", "hoon", "hun", "tha",
    "thi", "chalao", "chala", "chalay", "ruk", "jao", "ja", "meri",
    "mera", "mere", "mujhe", "mujhay", "ko", "ke", "ka", "ki", "se",
    "ne", "nahi", "nahin", "kya", "raha", "rahi", "rahe", "dekho",
    "dikhao", "batao", "sunao", "likho", "parho", "awaz", "awaaz",
    "tez", "kam", "zyada", "zada", "upar", "neeche", "neechay",
    "barhao", "ghato", "ghatao", "lagao", "hatao", "banao", "bana",
    "badlo", "mitao", "rakho", "le", "lo", "do", "dedo", "kaisa",
    "kaise", "kaisi", "kab", "kahan", "kyun", "kyon", "abhi", "kal",
    "aaj", "phir", "bhi", "wala", "wali", "walay", "unanswered",
    "khatam", "shuru", "bandh", "khamosh", "suno", "bolo", "samjho",
    "chahiye", "chahta", "chahti", "sakta", "sakti", "hoga", "hogi",
    "karna", "karni", "dena", "lena", "aana", "jana", "aa", "gaya",
    "gayi", "liye", "liay", "sath", "saath", "baghair", "wala",
}
# "unanswered" is English; remove it from markers (kept out on purpose).
ROMAN_URDU_MARKERS.discard("unanswered")
ROMAN_URDU_MARKERS.discard("bandh")

# Markers strong enough that, together with an English verb, the command
# counts as mixed rather than plain Roman Urdu.
STRONG_MARKERS = {
    "kholo", "bhejo", "karo", "chalao", "ruk", "jao", "batao", "likho",
    "parho", "dekho", "banao", "barhao", "ghatao",
}

ENGLISH_VERBS = {
    "open", "close", "search", "play", "send", "check", "draft",
    "reply", "create", "delete", "move", "copy", "rename", "stop",
    "pause", "resume", "minimize", "maximize", "restore", "type",
    "scroll", "click", "read", "summarize", "summarise", "show",
    "find", "make", "write", "take", "set", "increase", "decrease",
    "turn", "launch", "start", "download", "upload", "share", "call",
    "look", "tell", "give", "bring",
}


def detect_language(text: str) -> str:
    """Return 'en' | 'ur' | 'roman_ur' | 'mixed' for *text*.

    Empty / symbol-only text is reported as English (the default).
    """
    if not text or not str(text).strip():
        return "en"
    text = str(text)
    has_urdu = bool(_URDU_RE.search(text))
    has_latin = bool(_LATIN_RE.search(text))
    if has_urdu and has_latin:
        return "mixed"
    if has_urdu:
        return "ur"

    words = _WORD_RE.findall(text.lower())
    if not words:
        return "en"
    markers = [w for w in words if w in ROMAN_URDU_MARKERS]
    if not markers:
        return "en"
    english = [w for w in words if w in ENGLISH_VERBS]
    strong = [w for w in markers if w in STRONG_MARKERS]
    # Strong Roman-Urdu command words + English verbs => mixed command,
    # e.g. "YouTube par motivational videos search karo".
    if english and strong:
        return "mixed"
    if english and len(markers) >= 2:
        return "mixed"
    return "roman_ur"


def normalize(text: str) -> str:
    """Lowercase, strip punctuation and collapse whitespace.

    A dot/hyphen/underscore *between* word characters is kept so file
    names such as ``notes.txt`` survive normalization.
    """
    if text is None:
        return ""
    text = unicodedata.normalize("NFKC", str(text)).lower()
    out: list[str] = []
    for i, ch in enumerate(text):
        if ch.isalnum() or _URDU_RE.match(ch):
            out.append(ch)
        elif ch in "._-" and 0 < i < len(text) - 1 \
                and text[i - 1].isalnum() and text[i + 1].isalnum():
            out.append(ch)
        else:
            out.append(" ")
    return re.sub(r"\s+", " ", "".join(out)).strip()
