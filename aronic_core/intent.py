"""Intent recognition for English / Urdu-script / Roman-Urdu commands.

``parse_intents`` handles compound commands split on ``aur`` / ``and`` /
``;`` (and Urdu ``اور``), *except* inside a WhatsApp/email message body:
in "Ali ko message bhejo ke main aa raha hoon aur khana kha liya hai"
everything after ``ke`` is the message, not a second command.

Slot conventions (all values are plain strings/ints/bools):
  open_app/browser_open : app
  browser_search/youtube_search/youtube_play/service_search/file_search:
                          query (+ service for service_search)
  youtube_control       : action (pause|resume|volume_up|volume_down|volume_set), level?
  whatsapp_send         : contact, message
  whatsapp_read         : contact?, unread?, summarize?
  service_open/inbox    : service
  draft_reply/proposal  : service?, tone?, topic?
  email_send            : to, body, message (=body), subject?
  file_create           : name, path
  file_rename           : old, new, path, destination
  file_move/file_copy   : source, path, destination
  file_delete/file_open : path, name
  volume/brightness     : direction (up|down|set), level?
  window_control        : action (minimize|maximize|close|restore), target?
  close_app             : app
  type_text             : text
  scroll                : direction (up|down)
  click                 : target
Unknown input yields ``Intent('unknown', confidence=0.3)``; greetings and
plain questions yield ``chat``.
"""
from __future__ import annotations

import re

from .language import detect_language, normalize
from .models import Intent
from .voice import is_stop_command

SERVICES = {
    "fiverr": "fiverr", "upwork": "upwork", "linkedin": "linkedin",
    "gmail": "gmail", "drive": "drive", "docs": "docs",
    "sheets": "sheets", "calendar": "calendar",
    "google drive": "drive", "google docs": "docs",
    "google sheets": "sheets", "google calendar": "calendar",
    "google mail": "gmail",
}
_BROWSERS = {"chrome", "browser", "google chrome", "edge", "firefox"}
# Social sites: app installed ho to wo, warna browser URL (aronic.py
# open_site). Pehle ye generic open_app mein girte thay aur installed
# na hon to kuch khulta hi nahi tha.
SOCIAL_SITES = {
    "facebook": "https://www.facebook.com", "fb": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "insta": "https://www.instagram.com", "ig": "https://www.instagram.com",
    "tiktok": "https://www.tiktok.com", "tik tok": "https://www.tiktok.com",
}
_OPEN_WORDS = ("open", "launch", "start", "kholo", "khol", "kholna",
               "chalao", "chala do", "کھولو", "کھول")
_STT_FIXES = [
    (r"\bwhats\s+app\b|\bwatsap\b|\bwhatsap\b", "whatsapp"),
    (r"\byou\s+tube\b|\byutube\b|\byoutub\b", "youtube"),
    (r"\bface\s+book\b|\bfeisbuk\b", "facebook"),
    (r"\binsta\s+gram\b|\binstagaram\b", "instagram"),
    (r"\btik\s+tok\b", "tiktok"),
    (r"\bkrom\b", "chrome"), (r"\bnotpad\b", "notepad"),
    (r"\bkalkulator\b", "calculator"),
]
# Urdu-script keyword -> latin concept, used for substring checks.
_UR = {
    "chrome": "کروم", "youtube": "یوٹیوب", "whatsapp": "واٹس",
    "open": "کھول", "play": "چلاؤ", "play2": "چلاو", "search": "تلاش",
    "google": "گوگل", "screen": "اسکرین", "volume": "آواز",
    "close": "بند", "send": "بھیجو", "message": "پیغام",
    "file": "فائل", "delete": "حذف", "create": "بناؤ", "on": "پر",
    "what": "کیا", "stop": "رک",
}


def _clean(text: str) -> str:
    """Trim punctuation/articles from a slot value, keep original case."""
    text = re.sub(r"\s+", " ", str(text or "")).strip(" \t\r\n.,!?;:\"'()[]")
    text = re.sub(r"^(the|a|an|please|zara|jaldi)\s+", "", text,
                  flags=re.I)
    return text.strip(" \t\r\n.,!?;:\"'()[]")


def _strip_tail_verbs(query: str) -> str:
    q = _clean(query)
    for _ in range(4):  # "python search karo" -> "python"
        new = re.sub(r"\s+(search|play|chalao|chala|karo|kar|do|please|"
                     r"کھولو|چلاؤ|تلاش)$", "", q, flags=re.I)
        if new == q:
            break
        q = _clean(new)
    return q


def _strip_wake(text: str) -> str:
    # "Aroni, ..." / "Hey Aroni ..." prefix (purana Aronic bhi), but never eat "Aroni Stop".
    m = re.match(r"^\s*(hey\s+)?(?:aroni|aronic)\b[\s,:\-]*", text, flags=re.I)
    if m and normalize(text[m.end():]) not in ("stop", ""):
        return text[m.end():]
    if m and normalize(text[m.end():]) == "":
        return text
    return text


def _split_compound(text: str) -> list[str]:
    """Split on aur/and/;/اور, protecting quoted text and message bodies."""
    text = text.strip()
    if not text:
        return []
    # --- protect a WhatsApp/email message body -------------------------
    # Body starts after a send verb + ke/that/saying/colon, e.g.
    # "Ali ko message bhejo ke ..." / "send email to Ali saying ...".
    body_tail = ""
    head = text
    m = re.search(
        r"\b(?:bhejo|bhej\s*do|bhej|send|likho|write)\b[^;]*?"
        r"(?:\b(?:ke|ki|that|saying)\b\s+|:\s*)",
        text, flags=re.I)
    if m and re.search(r"\b(whatsapp|message|msg|email|mail)\b",
                       text[:m.end()], flags=re.I):
        # Keep the introducer with the tail so the segment parser can
        # still see "ke <body>"; only split the head before it.
        intro = re.search(r"(?:\b(?:ke|ki|that|saying)\b\s+|:\s*)$",
                          text[:m.end()], flags=re.I)
        cut = m.end() - len(intro.group(0)) if intro else m.end()
        head, body_tail = text[:cut], text[cut:]
    # --- split head, respecting quotes ---------------------------------
    parts, buf, quote = [], [], None
    i = 0
    sep_re = re.compile(r"\s+(?:aur|and)\s+|\s*;\s*|\s+اور\s+", re.I)
    while i < len(head):
        ch = head[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            buf.append(ch)
            i += 1
            continue
        m2 = sep_re.match(head, i)
        if m2 and "".join(buf).strip():
            parts.append("".join(buf).strip())
            buf = []
            i = m2.end()
            continue
        buf.append(ch)
        i += 1
    if "".join(buf).strip():
        parts.append("".join(buf).strip())
    if body_tail:
        if parts:
            parts[-1] = (parts[-1] + " " + body_tail.strip()).strip()
        else:
            parts = [body_tail.strip()]
    return [p for p in parts if p.strip(" .,!?")]


def _service_in(low: str) -> str | None:
    for key in sorted(SERVICES, key=len, reverse=True):
        if re.search(r"\b" + re.escape(key) + r"\b", low):
            return SERVICES[key]
    return None


def _intent(name, text, lang, slots=None, confidence=0.95):
    return Intent(name=name, text=text, language=lang,
                  slots=slots or {}, confidence=confidence)


def _parse_segment(raw: str, lang: str) -> Intent:
    text = _strip_wake(raw.strip(" .,!?"))
    for pattern, replacement in _STT_FIXES:
        text = re.sub(pattern, replacement, text, flags=re.I)
    low = text.lower()
    norm = normalize(text)
    words = norm.split()

    def has(*phrases):
        return any(p in low or p in norm for p in phrases)

    # 1. Emergency stop -------------------------------------------------
    # Poora jumla sirf rukne ka hukm ho tab hi (is_stop_command):
    # stop/ruko/band karo/chup karo/bas karo + Urdu shaklain, wake
    # naam ke saath bhi. "chrome band karo" / "youtube roko" mein
    # cheez ka naam hai, wo close/pause hi rahega, stop nahi.
    if is_stop_command(text) or norm in ("stop aroni", "stop aronic",
                                         "rukjao"):
        return _intent("emergency_stop", text, lang, {}, 1.0)

    # 1b. Explicit window control har app section se pehle:
    # "switch to WhatsApp" whatsapp_open nahi, switch hai.
    m = re.search(r"^(?:switch\s+to|go\s+to)\s+(.+?)$", text, re.I) or \
        re.search(r"^(.+?)\s+(?:par|pe)\s+(?:switch\s+karo|jao|le\s+jao)$",
                  text, re.I)
    if m:
        return _intent("window_control", text, lang,
                       {"action": "switch",
                        "target": _clean(m.group(1)).lower()})
    m = re.search(r"^(?:current\s+window|ye\s+window|window)\s+"
                  r"(minimize|maximize|restore)\b", text, re.I)
    if m:
        return _intent("window_control", text, lang,
                       {"action": m.group(1).lower(),
                        "target": "current window"})

    # 2. Email send (before generic message/whatsapp) -------------------
    if has("email", "e-mail", "ای میل") and has(
            "send", "bhejo", "bhej", "likho", "بھیجو"):
        to, body, subject = "", "", ""
        m = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
        if m:
            to = m.group(0)
        else:
            m = re.search(r"\bto\s+([A-Za-z][\w ]*?)(?=\s+(?:saying|that|"
                          r"subject|ke)\b|$)", text, re.I)
            if not m:
                m = re.search(r"^(.+?)\s+ko\s+(?:email|mail)\b", text, re.I)
            if not m:
                m = re.search(r"\b(?:bhejo|bhej|send)\s+"
                              r"([A-Za-z][\w ]*?)\s+ko\b", text, re.I)
            if m:
                to = _clean(m.group(1))
        m = re.search(r"\bsubject[:\s]+(.+?)(?=\s+(?:ke|that|saying|body)\b"
                      r"|\s*[:;]|$)", text, re.I)
        if m:
            subject = _clean(m.group(1))
        m = re.search(r"(?:\bke\b|\bthat\b|\bsaying\b|\bbody\b)\s*[:\-]?\s*"
                      r"(.+)$", text, re.I)
        if m and _clean(m.group(1)).lower() not in ("email", "mail"):
            body = _clean(m.group(1))
        if not body:
            m = re.search(r":\s*(.+)$", text)
            body = _clean(m.group(1)) if m else ""
        slots = {"to": to, "body": body, "message": body}
        if subject:
            slots["subject"] = subject
        return _intent("email_send", text, lang, slots)

    # 3. WhatsApp send / generic "X ko message bhejo" -------------------
    is_wa = has("whatsapp", "whats app", _UR["whatsapp"])
    send_verb = has("bhejo", "bhej do", "bhej", "send", _UR["send"])
    if send_verb and (is_wa or has("message", "msg", _UR["message"])):
        contact, message = "", ""
        m = re.search(r"(?:\bke\b|\bthat\b|\bsaying\b)\s+(.+)$", text, re.I)
        if m:
            message = _clean(m.group(1))
        if not message:
            m = re.search(r":\s*(.+)$", text)
            if m:
                message = _clean(m.group(1))
        m = re.search(r"\bto\s+([A-Za-z][\w ]*?)(?=\s+(?:saying|that|ke)\b"
                      r"|\s*:|$)", text, re.I)
        if not m:
            m = re.search(r"(?:whatsapp\s+(?:par|pe|on)\s+)?"
                          r"([A-Za-z][\w ]*?)\s+ko\s+(?:message|msg)\b",
                          text, re.I)
        if not m:
            m = re.search(r"([A-Za-z][\w ]*?)\s+ko\s+(?:bhejo|bhej|send)\b",
                          text, re.I)
        if not m:
            m = re.search(r"\b(?:bhejo|bhej|send)\s+(?:message\s+)?"
                          r"([A-Za-z][\w ]*?)\s+ko\b", text, re.I)
        if m:
            contact = _clean(m.group(1))
            contact = re.sub(r"^(whatsapp\s+(par|pe|on)\s+)", "",
                             contact, flags=re.I)
        return _intent("whatsapp_send", text, lang,
                       {"contact": contact, "message": message})

    # 4. YouTube ---------------------------------------------------------
    is_yt = has("youtube", "you tube", _UR["youtube"]) or bool(re.search(r"\byt\b", low))
    if is_yt or (has("video", "gana", "song") and has("chalao", "play")):
        if has("pause", "roko", "rok do"):
            return _intent("youtube_control", text, lang,
                           {"action": "pause"})
        if has("resume", "continue", "phir chalao", "dobara chalao"):
            return _intent("youtube_control", text, lang,
                           {"action": "resume"})
        if has("volume", "awaz", "awaaz"):
            lvl = re.search(r"(\d{1,3})", text)
            if has("up", "barhao", "tez", "increase", "zyada"):
                act = "volume_up"
            elif has("down", "kam", "ghatao", "decrease"):
                act = "volume_down"
            else:
                act = "volume_set"
            slots = {"action": act}
            if lvl:
                slots["level"] = int(lvl.group(1))
            return _intent("youtube_control", text, lang, slots)
        # query: text between "youtube par/on" and the verb, or after verb
        query = ""
        m = re.search(r"(?:youtube|you\s*tube|یوٹیوب)\s+(?:par|pe|on|پر)\s+"
                      r"(.+?)(?:\s+(?:search|play|chalao|chala|karo|"
                      r"چلاؤ|تلاش)\b.*)?$", text, re.I)
        if m:
            query = _strip_tail_verbs(m.group(1))
        if not query:
            m = re.search(r"\b(?:search|play|chalao)\s+(?:for\s+)?(.+?)$",
                          text, re.I)
            if m:
                query = _strip_tail_verbs(re.sub(
                    r"\s+on\s+youtube$", "", m.group(1), flags=re.I))
        if not query:  # "motivational videos youtube par search karo"
            m = re.search(r"^(.+?)\s+(?:youtube|یوٹیوب)\b", text, re.I)
            if m and normalize(m.group(1)) not in ("", "open", "kholo"):
                query = _strip_tail_verbs(m.group(1))
        if has("search", "talash", _UR["search"]):
            return _intent("youtube_search", text, lang, {"query": query})
        if has("play", "chalao", "chala", _UR["play"], _UR["play2"]):
            if query:
                return _intent("youtube_play", text, lang, {"query": query})
            return _intent("youtube_control", text, lang,
                           {"action": "resume"})
        if has(*_OPEN_WORDS):
            return _intent("browser_open", text, lang,
                           {"app": "youtube",
                            "url": "https://www.youtube.com"})
        if query:
            return _intent("youtube_search", text, lang, {"query": query})

    # 5. WhatsApp open / read / summarize --------------------------------
    if is_wa:
        if has("summarize", "summarise", "summary", "khulasa"):
            return _intent("whatsapp_read", text, lang,
                           {"summarize": True, "unread": has("unread")})
        if has("unread", "parho", "read", "check", "dekho", "messages",
               "message", "chat"):
            slots = {"unread": has("unread", "na parhay", "na parhe")}
            m = re.search(r"(?:par|pe|on)\s+([A-Za-z][\w ]*?)(?:\s+ke\b|"
                          r"\s+ka\b|\s+ki\b|$)", text, re.I)
            if m and _clean(m.group(1)).lower() not in (
                    "unread messages", "messages", "message"):
                slots["contact"] = _clean(m.group(1))
            return _intent("whatsapp_read", text, lang, slots)
        return _intent("whatsapp_open", text, lang, {})

    # 5b. Facebook / Instagram / TikTok open -----------------------------
    for _alias, _url in SOCIAL_SITES.items():
        _hit = bool(re.search(r"\b" + re.escape(_alias) + r"\b", low)) \
            if len(_alias) <= 3 else has(_alias)
        if _hit and has(*_OPEN_WORDS, "chalao", "chala"):
            _site = {"fb": "facebook", "insta": "instagram",
                     "ig": "instagram", "tik tok": "tiktok"}.get(_alias, _alias)
            return _intent("browser_open", text, lang,
                           {"app": _site, "url": _url})

    # 6. Freelancing inbox / drafts --------------------------------------
    service = _service_in(low)
    if has("draft", "likh do", "likho") and has(
            "proposal", "bid", "cover letter"):
        topic = _clean(re.sub(
            r".*?(?:proposal|bid)\s*(?:for|ke liye)?\s*", "", text,
            flags=re.I))
        topic = _clean(re.sub(r"\b(draft|karo|kar do|likho)\b", " ",
                              topic, flags=re.I))
        slots = {"topic": topic}
        if service:
            slots["service"] = service
        return _intent("draft_proposal", text, lang, slots)
    if has("draft") and has("reply", "jawab", "response", "message"):
        slots = {}
        if service:
            slots["service"] = service
        if has("professional"):
            slots["tone"] = "professional"
        if has("unanswered", "unread"):
            slots["unanswered"] = True
        if has("client"):
            slots["audience"] = "clients"
        return _intent("draft_reply", text, lang, slots)
    if has("freelancing", "freelance") and has(
            "profile", "inbox", "messages", "check", "dekho"):
        return _intent("service_inbox", text, lang,
                       {"service": service or "freelancing",
                        "scope": "profile" if has("profile") else "inbox"})
    if has("unanswered", "unread") and has("message", "client", "inbox"):
        slots = {"service": service or "freelancing", "unanswered": True}
        return _intent("service_inbox", text, lang, slots)
    if service and has("inbox", "messages", "notifications") and has(
            "check", "dekho", "parho", "read", "open", "kholo", "show"):
        return _intent("service_inbox", text, lang, {"service": service})

    # 7. Services open / search ------------------------------------------
    if service:
        if has("search", "talash", "dhundo", "find", _UR["search"]):
            query = ""
            m = re.search(r"\b(?:search|find|talash|dhundo)\s+(?:for\s+)?"
                          r"(.+)$", text, re.I)
            if m:
                query = _strip_tail_verbs(m.group(1))
            if not query or normalize(query) in ("karo", "kar"):
                m = re.search(r"(?:par|pe|on|mein|men|in)\s+(.+?)\s+"
                              r"(?:search|talash|dhundo)\b", text, re.I)
                if m:
                    query = _strip_tail_verbs(m.group(1))
            if not query:
                m = re.search(r"^(.+?)\s+(?:search|talash)\b", text, re.I)
                if m:
                    q = _strip_tail_verbs(m.group(1))
                    q = re.sub(r"\b(fiverr|upwork|linkedin|gmail|drive|"
                               r"docs|sheets|calendar|par|pe|on|mein|in)\b",
                               " ", q, flags=re.I)
                    query = _clean(q)
            return _intent("service_search", text, lang,
                           {"service": service, "query": query})
        if has(*_OPEN_WORDS) or norm == service or \
                norm in ("google " + service,):
            return _intent("service_open", text, lang,
                           {"service": service})

    # 8. Screen read / screenshot (before generic search/open) -----------
    if has("screen par kya", "screen pe kya", "what is on", "what's on",
           "screen read", "screen parho", "اسکرین پر کیا",
           "screen par dekho", "screen dekho"):
        return _intent("screen_read", text, lang, {})
    if has("screenshot", "screen shot", "اسکرین شاٹ"):
        return _intent("screenshot", text, lang, {})

    # 9. File operations ---------------------------------------------------
    file_word = has("file", "folder", _UR["file"])
    fname = re.search(r"[\w\-]+\.[A-Za-z0-9]{1,8}\b", text)
    if has("delete", "remove", "mitao", "hatao", _UR["delete"]) and \
            (file_word or fname):
        m = re.search(r"(?:delete|remove|mitao|hatao)\s+(?:the\s+)?"
                      r"(?:file\s+|folder\s+)?(.+?)(?:\s+karo)?$", text, re.I)
        name = _clean(m.group(1)) if m else ""
        if not name or normalize(name) in ("karo", "file"):
            m = re.search(r"^(.+?)\s+(?:file\s+)?(?:delete|remove|mitao|"
                          r"hatao)\b", text, re.I)
            name = _clean(m.group(1)) if m else ""
        name = re.sub(r"\s+file$", "", name, flags=re.I)
        return _intent("file_delete", text, lang,
                       {"path": name, "name": name})
    if has("rename", "naam badlo", "name badlo"):
        m = re.search(r"(?:rename\s+)?(.+?)\s+(?:to|se|ka naam)\s+(.+?)$",
                      text, re.I)
        old = new = ""
        if m:
            old = _clean(re.sub(r"^(rename|file)\s+", "", m.group(1),
                                flags=re.I))
            new = _clean(re.sub(r"\s+(karo|kar do)$", "", m.group(2),
                                flags=re.I))
        names = re.findall(r"[\w\-]+\.[A-Za-z0-9]{1,8}\b", text)
        if len(names) >= 2:
            old, new = names[0], names[1]
        elif names and not old:
            old = names[0]
        return _intent("file_rename", text, lang,
                       {"old": old, "new": new, "path": old,
                        "destination": new})
    if has("move", "copy", "naqal") and (file_word or fname or
                                         has("move", "copy")):
        verb = "file_copy" if has("copy", "naqal") else "file_move"
        m = re.search(r"(?:move|copy)\s+(?:the\s+)?(?:file\s+)?(.+?)\s+"
                      r"(?:to|mein|men|par)\s+(.+?)(?:\s+karo)?$", text, re.I)
        src = dst = ""
        if m:
            src, dst = _clean(m.group(1)), _clean(m.group(2))
        names = re.findall(r"[\w\-]+\.[A-Za-z0-9]{1,8}\b", text)
        if names and (not src or normalize(src) in ("karo", "file")):
            src = names[0]
        if len(names) >= 2 and (not dst or dst == src):
            dst = names[1]
        if not dst:
            m2 = re.search(r"(.+?)\s+folder\s+mein\b", text, re.I)
            if m2:
                dst = _clean(m2.group(1)).split()[-1]
        src = re.sub(r"\s+(ko|file)$", "", src, flags=re.I)
        dst = re.sub(r"\s+(karo|kar do)$", "", dst, flags=re.I)
        return _intent(verb, text, lang,
                       {"source": src, "path": src, "destination": dst})
    if has("create", "banao", "bana do", "new file", _UR["create"]) and \
            (file_word or fname):
        m = re.search(r"(?:named|name|naam)\s+(.+?)(?:\s+karo)?$", text, re.I)
        if not m:
            m = re.search(r"(?:create|banao|bana do|بناؤ)\s+(?:a\s+|the\s+)?"
                          r"(?:new\s+)?(?:file\s+)?(.+?)(?:\s+karo)?$",
                          text, re.I)
        name = _clean(m.group(1)) if m else ""
        if not name or normalize(name) in ("file", "karo"):
            m = re.search(r"^(.+?)\s+(?:file\s+)?(?:banao|create)\b",
                          text, re.I)
            name = _clean(m.group(1)) if m else ""
        name = re.sub(r"\s+file$", "", name, flags=re.I)
        return _intent("file_create", text, lang,
                       {"name": name, "path": name})
    if has("search", "find", "dhundo", "talash") and file_word:
        m = re.search(r"(?:search|find|dhundo|talash)\s+(?:for\s+)?"
                      r"(?:files?\s+(?:for\s+)?)?(.+?)(?:\s+karo)?$",
                      text, re.I)
        query = _strip_tail_verbs(m.group(1)) if m else ""
        query = re.sub(r"\s+file$", "", query, flags=re.I)
        if normalize(query) in ("file", "files", "karo", "kar", ""):
            m = re.search(r"^(.+?)\s+file\s+(?:search|dhundo|talash)\b",
                          text, re.I)
            query = _clean(m.group(1)) if m else ""
        return _intent("file_search", text, lang, {"query": query})
    if fname and has(*_OPEN_WORDS):
        name = _clean(fname.group(0))
        return _intent("file_open", text, lang,
                       {"path": name, "name": name})
    if file_word and has(*_OPEN_WORDS):
        m = re.search(r"(?:open|kholo)\s+(?:the\s+)?(?:file\s+)?(.+?)$",
                      text, re.I)
        name = _clean(m.group(1)) if m else ""
        if not name:
            m = re.search(r"^(.+?)\s+file\s+(?:kholo|open)\b", text, re.I)
            name = _clean(m.group(1)) if m else ""
        return _intent("file_open", text, lang,
                       {"path": name, "name": name})

    # 10. Volume / brightness ---------------------------------------------
    for name, keys in (("volume", ("volume", "awaz", "awaaz", _UR["volume"])),
                       ("brightness", ("brightness", "roshni", "screen light"))):
        if has(*keys):
            lvl = re.search(r"(\d{1,3})\s*%?", text)
            if has("up", "barhao", "tez", "increase", "zyada", "badhao"):
                direction = "up"
            elif has("down", "kam", "ghatao", "decrease", "ghato"):
                direction = "down"
            elif lvl:
                direction = "set"
            else:
                direction = "set"
            slots = {"direction": direction, "action": direction}
            if lvl:
                slots["level"] = int(lvl.group(1))
                if direction != "set" and has("set", "kar do", "karo") \
                        and not has("up", "down", "barhao", "kam"):
                    slots["direction"] = slots["action"] = "set"
            return _intent(name, text, lang, slots)

    # 11. Window control / close app ---------------------------------------
    m = re.search(r"^(?:switch\s+to|go\s+to)\s+(.+?)$", text, re.I) or \
        re.search(r"^(.+?)\s+(?:par|pe)\s+(?:switch\s+karo|jao|le\s+jao)$",
                  text, re.I)
    if m:
        return _intent("window_control", text, lang,
                       {"action": "switch",
                        "target": _clean(m.group(1)).lower()})
    if has("minimize", "minimise", "chota karo", "chhota karo"):
        return _intent("window_control", text, lang,
                       {"action": "minimize",
                        "target": _window_target(text, "minimize")})
    if has("maximize", "maximise", "bara karo", "full screen"):
        return _intent("window_control", text, lang,
                       {"action": "maximize",
                        "target": _window_target(text, "maximize")})
    if has("restore window", "window restore", "wapis bara"):
        return _intent("window_control", text, lang,
                       {"action": "restore", "target": "window"})
    if has("close", "band karo", "band kar", _UR["close"]):
        if has("window", "tab"):
            return _intent("window_control", text, lang,
                           {"action": "close",
                            "target": "tab" if has("tab") else "window"})
        m = re.search(r"(?:close|band\s+karo?)\s+(?:the\s+)?(.+?)$",
                      text, re.I)
        app = _clean(m.group(1)) if m else ""
        if not app:
            m = re.search(r"^(.+?)\s+(?:band\s+karo?|close)\b", text, re.I)
            app = _clean(m.group(1)) if m else ""
        app = re.sub(r"\s+(karo|kar do)$", "", app, flags=re.I)
        if app:
            return _intent("close_app", text, lang, {"app": app.lower()})
        return _intent("window_control", text, lang,
                       {"action": "close", "target": "window"})

    # 12. Type / scroll / click --------------------------------------------
    if has("type", "likho", "likh do") and not has("draft", "proposal"):
        m = re.search(r"[\"'](.+?)[\"']", text)
        if m:
            typed = m.group(1)
        else:
            m = re.search(r"\b(?:type|likho|likh do)\s+(?:karo\s+)?(.+)$",
                          text, re.I)
            typed = _clean(m.group(1)) if m else ""
            if not typed:
                m = re.search(r"^(.+?)\s+(?:type|likho)\s*(?:karo)?$",
                              text, re.I)
                typed = _clean(m.group(1)) if m else ""
        if typed:
            return _intent("type_text", text, lang, {"text": typed})
    if has("scroll"):
        direction = "up" if has("up", "upar", "oopar") else "down"
        return _intent("scroll", text, lang, {"direction": direction})
    if has("neeche karo", "neechay karo", "upar karo"):
        return _intent("scroll", text, lang,
                       {"direction": "up" if has("upar") else "down"})
    if has("click", "dabao", "press"):
        m = re.search(r"(?:click|press|dabao)\s+(?:on\s+|par\s+)?"
                      r"(?:the\s+)?(.+?)(?:\s+(?:karo|button))?$", text, re.I)
        target = _clean(m.group(1)) if m else ""
        if normalize(target) in ("karo", "kar", ""):
            target = ""
        if not target:
            m = re.search(r"^(.+?)\s+(?:par\s+)?(?:click|dabao)\b",
                          text, re.I)
            target = _clean(m.group(1)) if m else ""
        return _intent("click", text, lang, {"target": target})

    # 13. Google / generic search ------------------------------------------
    if has("search", "talash", "dhundo", "google", _UR["search"]):
        query = ""
        m = re.search(r"(?:google\s+(?:par|pe|on)\s+|google\s+search\s+|"
                      r"search\s+(?:for\s+)?|talash\s+(?:karo\s+)?)(.+?)$",
                      text, re.I)
        if m:
            query = _strip_tail_verbs(re.sub(
                r"\s+on\s+google$", "", m.group(1), flags=re.I))
        if not query or normalize(query) in ("karo", "google"):
            m = re.search(r"^(?:google\s+(?:par|pe|on)\s+)?(.+?)\s+"
                          r"(?:search|talash|dhundo)\b", text, re.I)
            if m:
                query = _strip_tail_verbs(m.group(1))
        query = re.sub(r"^(google\s+(par|pe|on)\s+)", "", query, flags=re.I)
        if query and normalize(query) != "google":
            return _intent("browser_search", text, lang,
                           {"query": _clean(query), "engine": "google"})

    # 14. Open app / browser -------------------------------------------------
    if has(*_OPEN_WORDS) or _UR["chrome"] in text:
        app = ""
        # "facebook open karo" pehle app="karo" ban raha tha: X-verb
        # wali shakal pehle, verb-X baad mein.
        m = re.search(r"^(.+?)\s+(?:kholo|khol|open|launch|start|chalao|"
                      r"chala\s+do|کھولو|کھول)\b",
                      text, re.I)
        if m and _clean(m.group(1)).lower() not in ("open", "launch", "start"):
            app = _clean(m.group(1))
        if not app:
            m = re.search(r"\b(?:open|launch|start|kholo)\s+(?:the\s+|a\s+)?(.+?)$",
                          text, re.I)
            if m:
                app = _clean(m.group(1))
        if _UR["chrome"] in text:
            app = "chrome"
        app = re.sub(r"\s+(karo|kar do|please)$", "", app, flags=re.I)
        if app:
            if app.lower() in _BROWSERS:
                return _intent("browser_open", text, lang,
                               {"app": app.lower()})
            return _intent("open_app", text, lang, {"app": app.lower()})

    # 15. Chat vs unknown -----------------------------------------------------
    if norm in ("hi", "hello", "hey", "salam", "assalam o alaikum",
                "kaise ho", "kaisa hai", "thank you", "shukriya") or \
            re.match(r"^(what|who|when|where|why|how|kya|kaise|kab|"
                     r"kahan|kyun)\b", norm):
        return _intent("chat", text, lang, {"text": text}, 0.7)
    return _intent("unknown", text, lang, {}, 0.3)


def _window_target(text: str, verb: str) -> str:
    m = re.search(r"(?:%s)\s+(?:the\s+)?(.+?)(?:\s+karo)?$" % verb,
                  text, re.I)
    if m and _clean(m.group(1)).lower() not in ("karo", "window"):
        return _clean(m.group(1))
    m = re.search(r"^(.+?)\s+(?:window\s+)?(?:%s)\b" % verb, text, re.I)
    if m and _clean(m.group(1)).lower() not in ("window",):
        return _clean(m.group(1))
    return "window"


def parse_intents(text: str) -> list[Intent]:
    """Parse a (possibly compound) command into a list of Intents."""
    if not text or not str(text).strip():
        return [Intent("unknown", text=str(text or ""), confidence=0.0)]
    text = str(text).strip()
    lang = detect_language(text)
    # Whole-command emergency stop wins over compound splitting.
    # (Message body wala "ke ruko" poora jumla nahi, is liye safe hai.)
    if is_stop_command(text) or \
            normalize(text) in ("stop aroni", "stop aronic", "rukjao"):
        return [_intent("emergency_stop", text, lang, {}, 1.0)]
    segments = _split_compound(text)
    if not segments:
        return [_intent("unknown", text, lang, {}, 0.3)]
    intents = []
    for seg in segments:
        seg_lang = detect_language(seg)
        # A segment with no markers of its own inherits the command's
        # language when the whole command was Roman-Urdu/mixed.
        if seg_lang == "en" and lang in ("roman_ur", "mixed"):
            seg_lang = lang
        intents.append(_parse_segment(seg, seg_lang))
    return intents


def parse_intent(text: str) -> Intent:
    """Parse a command and return its first intent."""
    return parse_intents(text)[0]
