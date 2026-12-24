"""Aronic mind: samajh, context, planning, self-check, seekhna.

Deterministic pehle (tez, pakka), LLM (qwen3:8b local) sirf tab jab
command wazeh na ho. Ye module koi action khud nahi chalata — samajh
kar plan/clarification deta hai, chalana brain/permissions ka kaam hai.
"""
from __future__ import annotations

import json
import os
import re

from .intent import parse_intents
from .language import normalize

# Urdu script aam alfaaz -> Roman, taake mixed command ek hi parser se jaye
_URDU_MAP = {
    "کھولو": "kholo", "کھول": "kholo", "بند": "band", "کرو": "karo",
    "بھیجو": "bhejo", "پیغام": "message", "تلاش": "search",
    "چلاؤ": "chalao", "چلاو": "chalao", "آواز": "awaz",
    "یوٹیوب": "youtube", "واٹس ایپ": "whatsapp", "واٹس": "whatsapp",
    "کروم": "chrome", "گوگل": "google", "فائل": "file",
    "حذف": "delete", "بناؤ": "banao", "رک": "ruko", "کیا": "kya",
    "مجھے": "mujhe", "میرا": "mera", "میری": "meri", "پر": "par",
    "اور": "aur", "پھر": "phir", "اب": "ab", "یہ": "ye",
    "فیس بک": "facebook", "انسٹاگرام": "instagram",
    "ٹک ٹاک": "tiktok", "نوٹ پیڈ": "notepad",
    "کیلکولیٹر": "calculator", "اسپوٹیفائی": "spotify",
    "سپاٹیفائی": "spotify", "کیمرہ": "camera",
    "براؤزر": "browser", "وی ایس کوڈ": "vs code",
    "کیپ کٹ": "capcut", "کھول دو": "kholo",
    "اوپن کرو": "kholo", "اوپن کر دو": "kholo",
    "بند کر دو": "band karo", "بند کرو": "band karo",
    "لیپ ٹاپ": "laptop", "کمپیوٹر": "computer",
}
# Bigri awaz / aam ghalti -> sahi lafz (sirf command alfaaz, naam nahi)
_MISHEARD = {
    "watsap": "whatsapp", "whatsap": "whatsapp", "feisbuk": "facebook",
    "instagaram": "instagram", "yutube": "youtube", "krom": "chrome",
    "gogle": "google", "kholoo": "kholo", "kolo": "kholo",
    "bejo": "bhejo", "bhejoo": "bhejo", "chalau": "chalao",
    "serch": "search", "sarch": "search", "awazz": "awaz",
    "bandd": "band", "ruku": "ruko", "shut down": "shutdown",
    "restar": "restart", "laptap": "laptop", "komputer": "computer",
}
_FILLERS = ("zara", "please", "plz", "jaldi", "bhai", "yaar", "acha",
            "theek hai", "sunno", "suno", "dekho")

TOOL_FOR_INTENT = {
    "open_app": "app_launcher", "browser_open": "browser",
    "browser_search": "browser", "youtube_search": "youtube",
    "youtube_play": "youtube", "youtube_control": "youtube",
    "whatsapp_send": "whatsapp", "whatsapp_read": "whatsapp",
    "email_send": "email", "file_search": "files",
    "file_create": "files", "file_delete": "files",
    "file_move": "files", "file_copy": "files",
    "file_rename": "files", "file_open": "files",
    "volume": "system", "brightness": "system",
    "window_control": "window", "close_app": "app_launcher",
    "service_open": "browser", "service_search": "browser",
    "emergency_stop": "stop", "chat": "llm", "unknown": "llm",
}
_DESTRUCTIVE = {"file_delete", "email_send", "whatsapp_send"}
_REQUIRED_SLOTS = {
    "open_app": ("app", "konsi app kholun Malik?"),
    "whatsapp_send": ("contact", "kis ko message bhejun Malik?"),
    "email_send": ("to", "email kis ko bhejun Malik?"),
    "youtube_search": ("query", "YouTube par kya chalaoon Malik?"),
    "browser_search": ("query", "kya search karun Malik?"),
    "file_delete": ("path", "konsi file delete karun Malik?"),
    "close_app": ("app", "konsi app band karun Malik?"),
}


def normalize_mixed(text):
    """Urdu script + Roman + English mixed command ek shakal mein."""
    out = " " + str(text or "") + " "
    for ur, roman in sorted(_URDU_MAP.items(), key=lambda kv: -len(kv[0])):
        out = out.replace(ur, " " + roman + " ")
    out = normalize(out)
    for bad, good in _MISHEARD.items():
        out = re.sub(r"\b" + re.escape(bad) + r"\b", good, out)
    for filler in _FILLERS:
        out = re.sub(r"^\s*" + re.escape(filler) + r"\b[,\s]*", "", out)
    return re.sub(r"\s+", " ", out).strip()


class MindContext:
    """Multi-turn yaad: aakhri app/contact/topic, taake 'us ko',
    'wo wala', 'phir wahi' samajh aye."""

    def __init__(self, max_turns=12):
        self.turns = []
        self.max_turns = max_turns
        self.last_app = ""
        self.last_contact = ""
        self.last_topic = ""
        self.last_intent = ""

    def remember(self, text, intent_name="", slots=None):
        slots = slots or {}
        self.turns.append({"text": str(text)[:500],
                           "intent": intent_name})
        self.turns = self.turns[-self.max_turns:]
        if intent_name:
            self.last_intent = intent_name
        if slots.get("app"):
            self.last_app = str(slots["app"])
        if slots.get("contact"):
            self.last_contact = str(slots["contact"])
        if slots.get("query"):
            self.last_topic = str(slots["query"])

    def resolve_pronouns(self, text):
        """'us ko message bhejo' -> aakhri contact; 'wo kholo' -> app."""
        low = normalize_mixed(text)
        if self.last_contact and re.search(
                r"\b(us|uss|usay|use|un)\s+ko\b", low):
            low = re.sub(r"\b(us|uss|usay|use|un)\s+ko\b",
                         self.last_contact + " ko", low, count=1)
        if self.last_app and re.search(
                r"\b(wo|woh|wahi|usi|usey)\b.*\b(kholo|open|chalao)\b",
                low) and not re.search(
                r"\b(whatsapp|youtube|chrome|facebook|instagram|"
                r"tiktok)\b", low):
            low = re.sub(r"\b(wo|woh|wahi|usi|usey)\b",
                         self.last_app, low, count=1)
        if self.last_topic and re.search(
                r"\b(wahi|wohi|usi)\b.*\b(chalao|play|search)\b", low):
            low = low + " " + self.last_topic
        return low


class CorrectionLearner:
    """Malik ki correction/preference yaad rakho, agli dafa wahi karo.

    'nahi chrome nahi edge kholo' -> chrome ki jagah edge.
    'mujhe hamesha dark mode pasand hai' -> preference.
    Optional JSON file persistence (secrets kabhi nahi).
    """

    def __init__(self, path=None):
        self.path = path
        self.aliases = {}
        self.preferences = {}
        if path and os.path.isfile(path):
            try:
                data = json.loads(open(path, encoding="utf-8").read())
                if isinstance(data, dict):
                    self.aliases = {str(k): str(v) for k, v in
                                    (data.get("aliases") or {}).items()}
                    self.preferences = {str(k): str(v) for k, v in
                                        (data.get("preferences") or
                                         {}).items()}
            except Exception:
                pass

    def _save(self):
        if not self.path:
            return
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"aliases": self.aliases,
                           "preferences": self.preferences}, fh,
                          ensure_ascii=False)
            os.replace(tmp, self.path)
        except Exception:
            pass

    def learn(self, text):
        """Correction/preference ho to seekh kar dict wapis, warna None."""
        low = normalize_mixed(text)
        m = re.search(r"\bnahi\s+(.+?)\s+nahi\s+(.+?)(?:\s+kholo|\s+"
                      r"chalao|\s+karo|$)", low)
        if m:
            wrong, right = m.group(1).strip(), m.group(2).strip()
            if wrong and right and len(wrong) < 40 and len(right) < 40:
                self.aliases[wrong] = right
                self._save()
                return {"kind": "correction", "wrong": wrong,
                        "right": right,
                        "reply": "Samajh gaya Malik, agli dafa %s ki "
                                 "jagah %s." % (wrong, right)}
        m = re.search(r"\b(?:mujhe|meri pasand|hamesha)\s+(.+?)\s+"
                      r"(?:pasand hai|rakho|karo|chahiye)\b", low)
        if m:
            pref = m.group(1).strip()
            if pref and len(pref) < 80:
                self.preferences[pref] = "pasand"
                self._save()
                return {"kind": "preference", "preference": pref,
                        "reply": "Yaad kar liya Malik: %s." % pref}
        m = re.search(r"\bmeri?\s+(\w+)\s+(?:hai|ka naam)\s+(.+)$", low)
        if m and m.group(1) in ("pasand", "choice", "marzi"):
            self.preferences[m.group(1)] = m.group(2).strip()
            self._save()
            return {"kind": "preference", "preference": m.group(2),
                    "reply": "Yaad kar liya Malik."}
        return None

    def apply(self, text):
        low = normalize_mixed(text)
        for wrong, right in sorted(self.aliases.items(),
                                   key=lambda kv: -len(kv[0])):
            low = re.sub(r"\b" + re.escape(wrong) + r"\b", right, low)
        return low


def self_check(intent_name, slots=None, confirmed=False):
    """Action se pehle jaanch: missing slot, khatra, confirm chahiye?"""
    slots = slots or {}
    issues = []
    needs_confirm = False
    required = _REQUIRED_SLOTS.get(intent_name)
    if required and not str(slots.get(required[0]) or "").strip():
        issues.append(required[1])
    if intent_name in _DESTRUCTIVE and not confirmed:
        needs_confirm = True
    if intent_name == "whatsapp_send" and slots.get("contact") and \
            not str(slots.get("message") or "").strip():
        issues.append("message mein kya likhun Malik?")
    return {"ok": not issues, "issues": issues,
            "needs_confirm": needs_confirm,
            "risk": "high" if intent_name in _DESTRUCTIVE else "low",
            "verify_after": intent_name not in ("chat", "unknown")}


def plan_task(goal, intents=None):
    """Baray kaam ko chhotay steps mein todo, dependency + risk ke saath."""
    text = normalize_mixed(goal)
    steps = []

    def add(action, detail, risk="low", confirm=False):
        steps.append({"step": len(steps) + 1, "action": action,
                      "detail": detail, "risk": risk,
                      "needs_confirm": confirm,
                      "depends_on": len(steps) or None})

    if intents:
        for intent in intents:
            name = getattr(intent, "name", str(intent))
            add(name, "tool: " + TOOL_FOR_INTENT.get(name, "llm"),
                "high" if name in _DESTRUCTIVE else "low",
                name in _DESTRUCTIVE)
        return steps
    if re.search(r"\b(research|talash|maloomat|report)\b", text):
        add("browser_search", "asal sources se maloomat lao")
        add("summarize", "natayej ka khulasa Roman Urdu mein")
        add("verify", "har dawa source se mila kar check karo")
    elif re.search(r"\b(organize|saaf|safai|files?)\b", text):
        add("file_search", "files ki list banao, kuch delete nahi")
        add("plan", "tartib Malik ko dikhao")
        add("file_move", "confirm ke baad hi move/rename",
            "high", True)
    elif re.search(r"\b(message|bhejo|email)\b", text):
        add("find_contact", "sahi contact confirm karo")
        add("draft", "message likh kar Malik ko dikhao")
        add("send", "confirm ke baad bhejo", "high", True)
    else:
        add("understand", "kaam samjho, shak ho to poochho")
        add("execute", "sab se mehfooz tareeqay se karo")
        add("verify", "natija check karke batao")
    return steps


def llm_prompt(command, context=None, memory_lines=None,
               preferences=None):
    """qwen3:8b ke liye chhota, saaf prompt — Roman Urdu jawab."""
    lines = [
        "Tum Aronic ho, Malik ke personal assistant. Hamesha Roman "
        "Urdu mein mukhtasar jawab do. Jo nahi maloom, saaf kaho — "
        "jhoot ya andaza nahi. Khatarnak kaam se pehle confirm karo.",
    ]
    if preferences:
        lines.append("Malik ki pasand: " +
                     ", ".join(preferences)[:300])
    if memory_lines:
        lines.append("Yaad: " + " | ".join(memory_lines)[:600])
    if context is not None and getattr(context, "turns", None):
        lines.append("Pichli baat: " + " | ".join(
            t["text"] for t in context.turns[-4:])[:600])
    lines.append("Malik: " + str(command)[:1000])
    return "\n".join(lines)


class AronicMind:
    """Samajh ka markaz: deterministic pehle, LLM fallback baad mein."""

    def __init__(self, learner=None, memory=None):
        self.context = MindContext()
        self.learner = learner or CorrectionLearner()
        self.memory = memory

    def _memory_lines(self, query, limit=3):
        if not self.memory:
            return []
        try:
            hits = self.memory.search(query, limit=limit)
            return [str(h.get("text", ""))[:160] for h in hits
                    if h.get("text")]
        except Exception:
            return []

    def understand(self, text, confirmed=False):
        """Command samjho: intent, tool, plan, clarification, route."""
        learned = self.learner.learn(text)
        if learned:
            return {"route": "learned", "reply": learned["reply"],
                    "learned": learned, "intents": [], "plan": [],
                    "clarification": None, "confidence": 1.0}
        cleaned = self.learner.apply(
            self.context.resolve_pronouns(text))
        intents = parse_intents(cleaned)
        if not intents:
            intents = parse_intents(normalize_mixed(text))
        parsed = []
        clarification = None
        for intent in intents:
            check = self_check(intent.name, intent.slots, confirmed)
            if check["issues"] and clarification is None:
                clarification = check["issues"][0]
            parsed.append({
                "name": intent.name, "slots": dict(intent.slots),
                "confidence": intent.confidence,
                "tool": TOOL_FOR_INTENT.get(intent.name, "llm"),
                "check": check})
            self.context.remember(text, intent.name, intent.slots)
        confidence = min((p["confidence"] for p in parsed),
                         default=0.3)
        deterministic = bool(parsed) and confidence >= 0.8 and \
            all(p["name"] not in ("chat", "unknown") for p in parsed)
        route = "clarify" if clarification else (
            "deterministic" if deterministic else "llm")
        return {
            "route": route, "cleaned": cleaned, "intents": parsed,
            "plan": plan_task(cleaned, intents),
            "clarification": clarification, "confidence": confidence,
            "memory": self._memory_lines(cleaned),
            "llm_prompt": None if route != "llm" else llm_prompt(
                text, self.context, self._memory_lines(cleaned),
                list(self.learner.preferences)),
            "model": "qwen3:8b" if route == "llm" else None,
        }
