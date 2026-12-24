"""Signature features inspired by Malik-shared Jarvis/GRONI archives.

Clean-room implementation for Aronic (no copied code): robust command
cleanup, spoken calculator, unit/currency conversion, to-do, focus
timer, prayer times, weather, clipboard summary, repeat/do-again and
language detection.  Network calls only to fixed public endpoints and
are injectable for tests; failures are reported honestly.
"""
from __future__ import annotations

import ast
import json
import math
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

_FILLER_LEAD = ("i said", "can you", "could you", "please", "okay", "ok",
                "so", "i want you to", "zara", "jaldi se", "bhai")
_FILLER_TAIL = ("please", "for me", "now", "again", "bro", "sir",
                "zara", "jaldi")


def normalize_command(raw: str) -> str:
    """Punctuation/filler saaf karo, decimals aur sites bachao."""
    text = " " + str(raw or "").strip().lower() + " "
    text = re.sub(r"(?<!\d)[.,!?;:]+(?!\d)", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    changed = True
    while changed:
        changed = False
        for lead in _FILLER_LEAD:
            if text == lead or text.startswith(lead + " "):
                text = text[len(lead):].strip(); changed = True
        for tail in _FILLER_TAIL:
            if text.endswith(" " + tail):
                text = text[:-(len(tail) + 1)].strip(); changed = True
    text = re.sub(r"\bopen up\b", "open", text)
    text = re.sub(r"\b(chrome|edge|firefox) browser\b", r"\1", text)
    return text


def detect_language(text: str) -> str:
    s = str(text or "")
    if re.search(r"[\u0600-\u06ff]", s):
        return "ur"
    roman = {"kholo", "karo", "batao", "kitne", "mera", "meri", "hai",
             "nahi", "aur", "mein", "par", "bolo", "sunao", "chahiye"}
    words = set(re.findall(r"[a-z]+", s.lower()))
    return "roman_ur" if words & roman else "en"


# --------------------------------------------------------------- calculator
_WORD_NUM = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
             "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
             "ten": 10, "eleven": 11, "twelve": 12, "twenty": 20,
             "fifty": 50, "hundred": 100, "ek": 1, "do": 2, "teen": 3,
             "char": 4, "paanch": 5, "das": 10, "bees": 20,
             "pachaas": 50, "so": 100, "hazaar": 1000}


def _safe_eval(expr: str) -> float:
    tree = ast.parse(expr, mode="eval")
    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(
                node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(
                node.op, (ast.UAdd, ast.USub)):
            v = ev(node.operand)
            return v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp) and isinstance(node.op, (
                ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow)):
            a, b = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(b) > 12:
                raise ValueError("power bohat bari hai")
            return {ast.Add: a + b, ast.Sub: a - b, ast.Mult: a * b,
                    ast.Div: a / b, ast.Mod: a % b,
                    ast.Pow: a ** b}[type(node.op)]
        raise ValueError("ye hisaab samajh nahi aya")
    return ev(tree)


def calculate(text: str):
    t = normalize_command(text)
    m = re.search(r"([\d.]+)\s*(?:percent|%)\s*(?:of|ka|ke)\s*([\d.]+)", t)
    if m:
        return float(m.group(1)) / 100.0 * float(m.group(2))
    expr = t
    for word, val in sorted(_WORD_NUM.items(), key=lambda x: -len(x[0])):
        expr = re.sub(r"\b" + word + r"\b", str(val), expr)
    expr = re.sub(r"\b(guna|times|multiplied by|into|x)\b", "*", expr)
    expr = re.sub(r"\b(jama|plus|add)\b", "+", expr)
    expr = re.sub(r"\b(minus|ghata|subtract)\b", "-", expr)
    expr = re.sub(r"\b(taqseem|divided by|divide)\b", "/", expr)
    expr = re.sub(r"\b(calculate|compute|solve|kitne hue|kitna hua|"
                  r"kitne hain|what is|how much is|batao)\b", "", expr)
    expr = expr.strip(" =?")
    if not re.fullmatch(r"[\d\s.+\-*/%()^]+", expr or "") or \
            not re.search(r"\d", expr):
        return None
    return _safe_eval(expr.replace("^", "**"))


def _fmt_num(v: float) -> str:
    if abs(v - round(v)) < 1e-9:
        return f"{int(round(v)):,}"
    return f"{v:,.2f}".rstrip("0").rstrip(".")


# --------------------------------------------------------------- units
_UNITS = {  # base: metre / kg / litre
    "km": ("length", 1000), "kilometer": ("length", 1000),
    "kilometers": ("length", 1000), "mile": ("length", 1609.344),
    "miles": ("length", 1609.344), "meter": ("length", 1),
    "meters": ("length", 1), "metre": ("length", 1),
    "feet": ("length", 0.3048), "foot": ("length", 0.3048),
    "inch": ("length", 0.0254), "inches": ("length", 0.0254),
    "cm": ("length", 0.01), "kg": ("mass", 1), "kilo": ("mass", 1),
    "gram": ("mass", 0.001), "grams": ("mass", 0.001),
    "pound": ("mass", 0.453592), "pounds": ("mass", 0.453592),
    "litre": ("volume", 1), "liter": ("volume", 1),
    "liters": ("volume", 1), "ml": ("volume", 0.001),
    "gallon": ("volume", 3.78541), "gallons": ("volume", 3.78541),
}


def convert_unit(amount, src, dst):
    src, dst = src.lower(), dst.lower()
    if src in ("celsius", "centigrade") and dst == "fahrenheit":
        return amount * 9 / 5 + 32
    if src == "fahrenheit" and dst in ("celsius", "centigrade"):
        return (amount - 32) * 5 / 9
    if src not in _UNITS or dst not in _UNITS:
        raise ValueError("ye unit nahi pehchana")
    kind_s, f_s = _UNITS[src]; kind_d, f_d = _UNITS[dst]
    if kind_s != kind_d:
        raise ValueError("ye dono alag qisam ki units hain")
    return amount * f_s / f_d


def _fetch_json(url, timeout=6):
    req = urllib.request.Request(url, headers={"User-Agent": "Aronic"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(2_000_000).decode("utf-8", "replace"))


def read_clipboard(runner=None):
    runner = runner or (lambda cmd: subprocess.run(
        cmd, capture_output=True, text=True, timeout=8))
    if os.name == "nt":
        cmd = ["powershell", "-NoProfile", "-Command", "Get-Clipboard"]
    elif shutil_which("wl-paste"):
        cmd = ["wl-paste", "--no-newline"]
    elif shutil_which("xclip"):
        cmd = ["xclip", "-selection", "clipboard", "-o"]
    else:
        raise ValueError("clipboard parhne ka tareeqa is machine par "
                         "available nahi hai")
    out = runner(cmd)
    text = getattr(out, "stdout", "") or ""
    if getattr(out, "returncode", 0):
        raise ValueError("clipboard nahi parha gaya")
    return text.strip()


def shutil_which(name):
    import shutil
    return shutil.which(name)


def summarize_text(text, limit=3):
    parts = [p.strip() for p in re.split(r"(?<=[.!?۔])\s+|\n+",
                                         str(text or "")) if p.strip()]
    if not parts:
        return "Clipboard khaali hai Malik."
    return " ".join(parts[:limit])[:900]


class SignatureAssistant:
    """To-do, focus, repeat aur roz-marra sawalon ka signature hissa."""

    def __init__(self, state_path=None, fetcher=None,
                 clipboard_reader=None, clock=None):
        self.state_path = Path(state_path) if state_path else None
        self.fetcher = fetcher or _fetch_json
        self.clipboard_reader = clipboard_reader or read_clipboard
        self.clock = clock or time.time
        self.todos = []
        self.focus_until = 0.0
        self.focus_minutes = 0
        self.last_reply = ""
        self.last_command = ""
        self._load()

    def _load(self):
        if self.state_path and self.state_path.is_file() and \
                not self.state_path.is_symlink():
            try:
                data = json.loads(self.state_path.read_text("utf-8"))
                self.todos = [t for t in data.get("todos", [])
                              if isinstance(t, dict)][:200]
            except Exception:
                self.todos = []

    def _save(self):
        if not self.state_path:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"todos": self.todos},
                                  ensure_ascii=False), "utf-8")
        tmp.replace(self.state_path)

    def _reply(self, text, command="", **extra):
        self.last_reply = text
        if command:
            self.last_command = command
        return {"ok": True, "message": text, "reply": text, **extra}

    def handle(self, raw: str):
        """Signature command ho to dict, warna None (brain aage jaye)."""
        original = str(raw or "").strip()
        text = normalize_command(original)
        if not text:
            return None
        try:
            result = self._dispatch(text, original)
        except ValueError as exc:
            return {"ok": False, "message": str(exc), "reply": str(exc)}
        except Exception as exc:  # network waghera — sach batao
            msg = ("Ye maloomat abhi nahi mil sakin Malik "
                   f"({type(exc).__name__}). Internet check kar lo.")
            return {"ok": False, "message": msg, "reply": msg}
        if result is not None and text not in (
                "repeat", "dobara bolo", "phir se karo", "do that again"):
            self.last_command = original
        return result

    def _dispatch(self, text, original):
        # repeat / do again (Jarvis dialog idea)
        if text in ("repeat", "repeat that", "dobara bolo",
                    "phir bolo", "say that again"):
            return self._reply(self.last_reply or
                               "Abhi kuch bola hi nahi Malik.")
        if text in ("do that again", "phir se karo", "dobara karo",
                    "open it again", "wo phir kholo"):
            if not self.last_command:
                return self._reply("Pehla kaam yaad nahi Malik, "
                                   "dobara bata do.")
            return self._reply("Theek hai, phir se kar raha hoon: "
                               + self.last_command,
                               repeat_action=self.last_command)
        # focus / pomodoro
        m = re.search(r"(?:focus|pomodoro)(?: mode)?\s*(\d+)?\s*"
                      r"(?:minute|minutes|min)?", text)
        if "focus" in text or "pomodoro" in text:
            if re.search(r"\b(stop|band|khatam)\b", text):
                self.focus_until = 0
                return self._reply("Focus mode band kar diya Malik.")
            if re.search(r"\b(status|kitna|bacha)\b", text):
                left = max(0, int(self.focus_until - self.clock()))
                return self._reply(
                    f"Focus mein {left // 60} minute {left % 60} "
                    "second baqi hain." if left else
                    "Focus mode chal nahi raha Malik.")
            minutes = int(m.group(1)) if m and m.group(1) else 25
            minutes = max(1, min(240, minutes))
            self.focus_minutes = minutes
            self.focus_until = self.clock() + minutes * 60
            return self._reply(f"Focus mode shuru Malik — {minutes} "
                               "minute sirf kaam, main khamosh rahunga.",
                               focus_minutes=minutes)
        # to-do
        m = re.match(r"(?:add task|todo mein add karo|to-do mein add "
                     r"karo|task add karo)\s+(.+)$", original,
                     flags=re.I)
        if m:
            task = m.group(1).strip()[:200]
            self.todos.append({"text": task, "done": False})
            self._save()
            return self._reply(f"To-do mein add kar diya Malik: {task}",
                               todos=list(self.todos))
        if re.search(r"\b(todo|to-do|tasks? list|mere kaam)\b", text) and \
                re.search(r"\b(list|show|batao|dikhao|kya)\b", text):
            open_tasks = [t for t in self.todos if not t.get("done")]
            if not open_tasks:
                return self._reply("To-do list khaali hai Malik, "
                                   "sab kaam mukammal.")
            lines = [f"{i}. {t['text']}" for i, t in
                     enumerate(open_tasks, 1)]
            return self._reply("Tumharay baqi kaam:\n" + "\n".join(lines),
                               todos=list(self.todos))
        m = re.search(r"(?:mark task|task)\s+(\d+)\s+"
                      r"(?:done|complete|mukammal)", text)
        if m:
            open_tasks = [t for t in self.todos if not t.get("done")]
            idx = int(m.group(1)) - 1
            if not (0 <= idx < len(open_tasks)):
                raise ValueError("itna number ka task nahi hai Malik")
            open_tasks[idx]["done"] = True
            self._save()
            return self._reply("Task mukammal mark kar diya Malik: "
                               + open_tasks[idx]["text"])
        # clipboard
        if "clipboard" in text:
            clip = self.clipboard_reader()
            if re.search(r"summar|khulasa", text):
                return self._reply("Clipboard ka khulasa: "
                                   + summarize_text(clip))
            return self._reply("Clipboard mein ye hai Malik:\n"
                               + (clip[:1500] or "(khaali)"))
        # prayer times
        if re.search(r"\b(namaz|prayer|fajr|maghrib|isha|asr|zuhr|"
                     r"dhuhr)\b", text):
            city = "Kot Addu"
            m = re.search(r"\b(?:in|mein|main)\s+([a-z ]+)$", text)
            if m and "namaz" not in m.group(1):
                city = m.group(1).strip().title()
            url = ("https://api.aladhan.com/v1/timingsByCity?city="
                   + urllib.parse.quote(city)
                   + "&country=Pakistan&method=1")
            data = self.fetcher(url)
            timings = data["data"]["timings"]
            order = ["Fajr", "Sunrise", "Dhuhr", "Asr", "Maghrib", "Isha"]
            now = datetime.fromtimestamp(self.clock())
            nxt = None
            for name in order:
                hh, mm = timings[name].split(":")[:2]
                when = now.replace(hour=int(hh), minute=int(mm),
                                   second=0, microsecond=0)
                if when > now:
                    nxt = (name, timings[name]); break
            listed = ", ".join(f"{n} {timings[n]}" for n in order)
            head = (f"Agli namaz {nxt[0]} hai, {nxt[1]} par. "
                    if nxt else "Aaj ki namazein ho gayin Malik. ")
            return self._reply(head + f"{city} ke auqaat: {listed}",
                               timings={n: timings[n] for n in order})
        # weather
        if re.search(r"\b(weather|mausam|mosam)\b", text):
            m = re.search(r"(?:weather|mausam|mosam)(?:\s+(?:in|of|"
                          r"mein|main|ka))?\s*([a-z ]*)$", text)
            city = (m.group(1).strip().title() if m and
                    m.group(1).strip() else "Kot Addu")
            geo = self.fetcher(
                "https://geocoding-api.open-meteo.com/v1/search?name="
                + urllib.parse.quote(city) + "&count=1")
            results = geo.get("results") or []
            if not results:
                raise ValueError(f"{city} ka mausam nahi mila Malik")
            place = results[0]
            wx = self.fetcher(
                "https://api.open-meteo.com/v1/forecast?latitude="
                f"{place['latitude']}&longitude={place['longitude']}"
                "&current=temperature_2m,relative_humidity_2m,"
                "wind_speed_10m")
            cur = wx.get("current") or {}
            return self._reply(
                f"{place.get('name', city)} mein abhi "
                f"{cur.get('temperature_2m')}°C hai, nami "
                f"{cur.get('relative_humidity_2m')}%, hawa "
                f"{cur.get('wind_speed_10m')} km/h.", weather=cur)
        # currency
        m = re.search(r"([\d.]+)\s*(dollar|dollars|usd|euro|eur|pound|"
                      r"gbp|riyal|sar|dirham|aed)\b.*\b(rupees?|pkr|"
                      r"rupay)\b", text)
        if m:
            codes = {"dollar": "USD", "dollars": "USD", "usd": "USD",
                     "euro": "EUR", "eur": "EUR", "pound": "GBP",
                     "gbp": "GBP", "riyal": "SAR", "sar": "SAR",
                     "dirham": "AED", "aed": "AED"}
            code = codes[m.group(2)]
            data = self.fetcher(
                f"https://open.er-api.com/v6/latest/{code}")
            rate = (data.get("rates") or {}).get("PKR")
            if not rate:
                raise ValueError("currency rate nahi mila Malik")
            amount = float(m.group(1))
            return self._reply(
                f"{_fmt_num(amount)} {code} = "
                f"{_fmt_num(amount * rate)} rupees Malik "
                f"(rate 1 {code} = {_fmt_num(rate)} PKR).",
                rate=rate)
        # units
        m = re.search(r"(?:convert\s+)?([\d.]+)\s*([a-z]+)\s+"
                      r"(?:to|mein|main)\s+([a-z]+)", text)
        if m and (m.group(2) in _UNITS or
                  m.group(2) in ("celsius", "fahrenheit")):
            value = convert_unit(float(m.group(1)), m.group(2),
                                 m.group(3))
            return self._reply(f"{m.group(1)} {m.group(2)} = "
                               f"{_fmt_num(value)} {m.group(3)} Malik.")
        # calculator (aakhir mein, taake aam baat na phanse)
        if re.search(r"\b(calculate|compute|guna|jama|taqseem|percent|"
                     r"kitne hue|kitna hua)\b", text) or \
                re.fullmatch(r"[\d\s.+\-*/%()^]+", text):
            value = calculate(text)
            if value is not None:
                return self._reply(f"Jawab hai {_fmt_num(value)} Malik.",
                                   value=value)
        return None
