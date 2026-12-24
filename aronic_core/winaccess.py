"""Windows app/system access engine (clean-room, Jarvis-inspired ideas).

Jarvis ke winctl/pcinfo/browser/tray modules se sirf *khayal* liye hain
(SendInput keyboard, foreground window, uptime/IP, browser flags,
media keys) — code copy nahi, koi LICENSE maujood nahi tha.

Har action whitelist hai: arbitrary shell/Python kabhi nahi. Windows
na ho ya library na mile to sach wala jawab, fake success nahi.
Tests ke liye sender/runner/root inject ho sakte hain.
"""
import os
import platform
import re
import socket
import subprocess
import time

# ---------------------------------------------------------- keyboard
VK = {
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B,
    "tab": 0x09, "space": 0x20, "backspace": 0x08, "delete": 0x2E,
    "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21,
    "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25,
    "right": 0x27, "ctrl": 0x11, "control": 0x11, "alt": 0x12,
    "shift": 0x10, "win": 0x5B, "windows": 0x5B,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74,
    "f6": 0x75, "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79,
    "f11": 0x7A, "f12": 0x7B,
    "playpause": 0xB3, "nexttrack": 0xB0, "prevtrack": 0xB1,
    "volup": 0xAF, "voldown": 0xAE, "mute": 0xAD,
}
MEDIA = {"play": "playpause", "pause": "playpause",
         "playpause": "playpause", "next": "nexttrack",
         "agla": "nexttrack", "previous": "prevtrack",
         "prev": "prevtrack", "pichla": "prevtrack"}
HOTKEYS = {  # sirf ye mashhoor shortcuts — arbitrary combo nahi
    "new_tab": ("ctrl", "t"), "close_tab": ("ctrl", "w"),
    "address_bar": ("ctrl", "l"), "refresh": ("ctrl", "r"),
    "fullscreen": ("f11",), "task_view": ("win", "tab"),
    "show_desktop": ("win", "d"), "alt_tab": ("alt", "tab"),
    "copy": ("ctrl", "c"), "paste": ("ctrl", "v"),
    "cut": ("ctrl", "x"), "undo": ("ctrl", "z"),
    "save": ("ctrl", "s"), "find": ("ctrl", "f"),
    "select_all": ("ctrl", "a"), "zoom_in": ("ctrl", "plus"),
    "zoom_out": ("ctrl", "minus"),
}
VK["plus"] = 0xBB
VK["minus"] = 0xBD
for _c in "abcdefghijklmnopqrstuvwxyz0123456789":
    VK[_c] = ord(_c.upper())


class InputController:
    """SendInput keyboard/mouse — sender injectable (tests)."""

    def __init__(self, sender=None, system=None, abort=None):
        self.system = system or platform.system()
        self._sender = sender
        self.abort = abort or (lambda: False)

    def _send(self, events):
        """events: list of (kind, code, flags) kind key|unicode|wheel."""
        if self._sender is not None:
            self._sender(events)
            return True
        if self.system != "Windows":
            return False
        import ctypes

        class KI(ctypes.Structure):
            _fields_ = [("wVk", ctypes.c_ushort),
                        ("wScan", ctypes.c_ushort),
                        ("dwFlags", ctypes.c_ulong),
                        ("time", ctypes.c_ulong),
                        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

        class MI(ctypes.Structure):
            _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                        ("mouseData", ctypes.c_ulong),
                        ("dwFlags", ctypes.c_ulong),
                        ("time", ctypes.c_ulong),
                        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

        class U(ctypes.Union):
            _fields_ = [("ki", KI), ("mi", MI)]

        class INP(ctypes.Structure):
            _fields_ = [("type", ctypes.c_ulong), ("u", U)]

        arr = []
        for kind, code, flags in events:
            inp = INP()
            if kind == "wheel":
                inp.type = 0
                inp.u.mi = MI(0, 0, code & 0xFFFFFFFF, 0x0800, 0, None)
            elif kind == "unicode":
                inp.type = 1
                inp.u.ki = KI(0, code, 0x0004 | flags, 0, None)
            else:
                inp.type = 1
                inp.u.ki = KI(code, 0, flags, 0, None)
            arr.append(inp)
        buf = (INP * len(arr))(*arr)
        sent = ctypes.windll.user32.SendInput(
            len(arr), buf, ctypes.sizeof(INP))
        return sent == len(arr)

    def _unavailable(self):
        return {"ok": False, "message":
                "Malik, keyboard control sirf Windows par chalta hai."}

    def press(self, key):
        name = str(key or "").strip().lower()
        if name not in VK:
            return {"ok": False, "message":
                    "Ye key allowed nahi hai Malik: %s" % name}
        ok = self._send([("key", VK[name], 0), ("key", VK[name], 2)])
        if not ok:
            return self._unavailable()
        return {"ok": True, "key": name,
                "message": "%s dabaa diya Malik." % name.title()}

    def hotkey(self, name):
        combo = HOTKEYS.get(str(name or "").strip().lower())
        if not combo:
            return {"ok": False, "message":
                    "Ye shortcut allowed nahi hai Malik."}
        events = [("key", VK[k], 0) for k in combo] + \
                 [("key", VK[k], 2) for k in reversed(combo)]
        if not self._send(events):
            return self._unavailable()
        return {"ok": True, "hotkey": name, "combo": "+".join(combo),
                "message": "Shortcut chala diya Malik (%s)."
                           % "+".join(combo)}

    def media(self, action):
        key = MEDIA.get(str(action or "").strip().lower())
        if not key:
            return {"ok": False, "message": "Media command samajh "
                                             "nahi aya Malik."}
        return self.press(key)

    def type_text(self, text, delay=0.0, sleeper=None):
        text = str(text or "")[:2000]
        if not text:
            return {"ok": False, "message": "Type karne ke liye text "
                                             "chahiye Malik."}
        typed = 0
        for ch in text:
            if self.abort():  # mouse corner / STOP — foran ruk jao
                return {"ok": False, "typed": typed,
                        "message": "Typing rok di Malik (%d harf "
                                   "likhe gaye)." % typed}
            if ch == "\n":
                events = [("key", VK["enter"], 0),
                          ("key", VK["enter"], 2)]
            else:
                events = [("unicode", ord(ch), 0),
                          ("unicode", ord(ch), 2)]
            if not self._send(events):
                return self._unavailable()
            typed += 1
            if delay and sleeper:
                sleeper(delay)
        return {"ok": True, "typed": typed,
                "message": "Type kar diya Malik."}

    def scroll(self, direction="down", clicks=3):
        clicks = max(1, min(20, int(clicks or 3)))
        delta = -120 * clicks if str(direction).lower() in (
            "down", "neeche", "niche") else 120 * clicks
        if not self._send([("wheel", delta, 0)]):
            return self._unavailable()
        return {"ok": True, "message": "Scroll kar diya Malik."}

    def mouse_in_corner(self, pos=None, size=None):
        """Failsafe: mouse upar-left corner mein ho to typing rukti."""
        if pos is None:
            if self.system != "Windows":
                return False
            import ctypes

            class PT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
            pt = PT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            pos = (pt.x, pt.y)
        return pos[0] <= 2 and pos[1] <= 2


# ---------------------------------------------------------- UIA access
class UIAccess:
    """Foreground window ke elements dekho / naam se click / text set.

    root injectable: tests mein nakli element tree. Asal mein
    uiautomation (Windows) — na mile to sach wala jawab.
    """

    def __init__(self, root=None, system=None, clicker=None):
        self._root = root
        self.system = system or platform.system()
        self.clicker = clicker

    def _get_root(self):
        if self._root is not None:
            return self._root
        if self.system != "Windows":
            return None
        try:
            import uiautomation
            return uiautomation.GetForegroundControl()
        except Exception:
            return None

    @staticmethod
    def _children(el):
        try:
            return list(el.GetChildren())
        except Exception:
            return list(getattr(el, "children", []) or [])

    @staticmethod
    def _name(el):
        return str(getattr(el, "Name", "") or "").strip()

    @staticmethod
    def _ctype(el):
        return str(getattr(el, "ControlTypeName", "") or
                   getattr(el, "control_type", "") or "")

    def inspect(self, limit=60, depth=4):
        root = self._get_root()
        if root is None:
            return {"ok": False, "elements": [],
                    "message": "Malik, screen elements sirf Windows "
                               "par UIA se dikhte hain."}
        out, seen = [], [0]

        def walk(el, d):
            if d > depth or len(out) >= limit or seen[0] > 800:
                return
            seen[0] += 1
            name = self._name(el)
            if name:
                out.append({"name": name[:120],
                            "type": self._ctype(el)})
            for child in self._children(el):
                walk(child, d + 1)
        walk(root, 0)
        return {"ok": True, "window": self._name(root),
                "elements": out,
                "message": "Saamne wali window '%s' mein %d cheezain "
                           "dikh rahi hain Malik."
                           % (self._name(root) or "?", len(out))}

    def _find(self, root, target, depth=6):
        target = target.lower()
        best = [None]

        def walk(el, d):
            if best[0] is not None or d > depth:
                return
            if self._name(el).lower() == target:
                best[0] = el
                return
            for child in self._children(el):
                walk(child, d + 1)
                if best[0] is not None:
                    return
        walk(root, 0)
        if best[0] is None:  # exact na mile to contains
            def walk2(el, d):
                if best[0] is not None or d > depth:
                    return
                if target in self._name(el).lower():
                    best[0] = el
                    return
                for child in self._children(el):
                    walk2(child, d + 1)
                    if best[0] is not None:
                        return
            walk2(root, 0)
        return best[0]

    def click_element(self, name):
        root = self._get_root()
        if root is None:
            return {"ok": False, "message":
                    "Malik, element click sirf Windows par hota hai."}
        el = self._find(root, str(name or "").strip())
        if el is None:
            return {"ok": False, "message":
                    "Malik, '%s' naam ki cheez saamne wali window "
                    "mein nahi mili." % name}
        try:
            pattern = el.GetInvokePattern()
            pattern.Invoke()
            how = "invoke"
        except Exception:
            try:
                if self.clicker:
                    self.clicker(el)
                else:
                    el.Click()
                how = "click"
            except Exception as exc:
                return {"ok": False, "message":
                        "Click nahi ho saka Malik: %s" % exc}
        return {"ok": True, "element": self._name(el), "how": how,
                "message": "'%s' par click kar diya Malik."
                           % self._name(el)}

    def set_text(self, name, text):
        root = self._get_root()
        if root is None:
            return {"ok": False, "message":
                    "Malik, ye sirf Windows par hota hai."}
        el = self._find(root, str(name or "").strip())
        if el is None:
            return {"ok": False, "message":
                    "Malik, '%s' wala box nahi mila." % name}
        try:
            el.GetValuePattern().SetValue(str(text)[:2000])
        except Exception:
            try:
                el.SetValue(str(text)[:2000])
            except Exception as exc:
                return {"ok": False, "message":
                        "Text nahi likha gaya Malik: %s" % exc}
        return {"ok": True, "message": "'%s' mein likh diya Malik."
                                       % self._name(el)}


# ---------------------------------------------------------- system info
def _default_runner(cmd, timeout=10):
    return subprocess.run(cmd, capture_output=True, text=True,
                          timeout=timeout)


class SystemAccess:
    """Uptime/IP/OS/services — Jarvis pcinfo wale khayal, saaf tareeqa."""

    SERVICES = ("wuauserv", "Spooler", "BITS", "WinDefend",
                "Dhcp", "Dnscache", "Audiosrv", "WlanSvc")

    def __init__(self, runner=None, system=None, boot_time=None):
        self.runner = runner or _default_runner
        self.system = system or platform.system()
        self._boot = boot_time

    def uptime_seconds(self):
        if self._boot is not None:
            return max(0, int(time.time() - self._boot))
        try:
            import psutil
            return max(0, int(time.time() - psutil.boot_time()))
        except Exception:
            return None

    @staticmethod
    def fmt_uptime(sec):
        if sec is None:
            return "maloom nahi"
        h, rem = divmod(int(sec), 3600)
        m = rem // 60
        return "%d ghantay %d minute" % (h, m) if h else \
            "%d minute" % m

    def local_ip(self):
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.connect(("8.8.8.8", 80))
                return sock.getsockname()[0]
            finally:
                sock.close()
        except Exception:
            return None

    def pc_info(self):
        up = self.uptime_seconds()
        info = {"ok": True, "os": "%s %s" % (platform.system(),
                                             platform.release()),
                "machine": platform.machine(),
                "cpu_cores": os.cpu_count(),
                "uptime_seconds": up,
                "uptime": self.fmt_uptime(up),
                "local_ip": self.local_ip()}
        info["message"] = (
            "Malik, %s chal raha hai, %s se on hai, IP %s hai."
            % (info["os"], info["uptime"],
               info["local_ip"] or "maloom nahi"))
        return info

    def service_status(self, name=None):
        """Sirf whitelist services; start/stop kabhi nahi, sirf halat."""
        names = [name] if name else list(self.SERVICES)
        for n in names:
            if n not in self.SERVICES:
                return {"ok": False, "message":
                        "Ye service check allowed nahi hai Malik."}
        if self.system != "Windows":
            return {"ok": False, "services": {},
                    "message": "Services ki halat sirf Windows par "
                               "milti hai Malik."}
        out = {}
        for n in names:
            try:
                res = self.runner(["sc.exe", "query", n])
                text = getattr(res, "stdout", "") or ""
                m = re.search(r"STATE\s*:\s*\d+\s+(\w+)", text)
                out[n] = m.group(1).lower() if m else "maloom nahi"
            except Exception:
                out[n] = "maloom nahi"
        running = [n for n, s in out.items() if s == "running"]
        return {"ok": True, "services": out,
                "message": "Malik, %d/%d services chal rahi hain: %s"
                           % (len(running), len(out),
                              ", ".join(running) or "koi nahi")}


# ---------------------------------------------------------- browser
class BrowserAccess:
    """Preferred browser, incognito/new window — URL validate lazmi."""

    CANDIDATES = {
        "chrome": ("Google\\Chrome\\Application\\chrome.exe",
                   "--incognito"),
        "edge": ("Microsoft\\Edge\\Application\\msedge.exe",
                 "--inprivate"),
        "firefox": ("Mozilla Firefox\\firefox.exe", "-private-window"),
        "brave": ("BraveSoftware\\Brave-Browser\\Application\\"
                  "brave.exe", "--incognito"),
    }

    def __init__(self, runner=None, system=None, exists=None,
                 roots=None, opener=None):
        self.runner = runner
        self.system = system or platform.system()
        self.exists = exists or os.path.isfile
        self.roots = roots
        self.opener = opener

    def find(self, preferred=None):
        if self.system != "Windows":
            return None, None
        roots = self.roots or [
            os.environ.get("ProgramFiles", ""),
            os.environ.get("ProgramFiles(x86)", ""),
            os.environ.get("LOCALAPPDATA", "")]
        order = [preferred] if preferred in self.CANDIDATES else []
        order += [n for n in self.CANDIDATES if n not in order]
        for name in order:
            rel, flag = self.CANDIDATES[name]
            for root in roots:
                if root and self.exists(os.path.join(root, rel)):
                    return name, (os.path.join(root, rel), flag)
        return None, None

    def open_url(self, url, incognito=False, new_window=False,
                 preferred=None):
        url = str(url or "").strip()
        if not re.match(r"^https?://[^\s]+$", url):
            return {"ok": False, "message":
                    "Malik, sirf sahi http/https link khulta hai."}
        name, found = self.find(preferred)
        if found:
            exe, private_flag = found
            cmd = [exe]
            if incognito:
                cmd.append(private_flag)
            if new_window:
                cmd.append("--new-window")
            cmd.append(url)
            (self.runner or (lambda c: subprocess.Popen(c)))(cmd)
            return {"ok": True, "browser": name, "url": url,
                    "message": "%s mein khol diya Malik%s."
                               % (name.title(),
                                  " (private window)" if incognito
                                  else "")}
        if self.opener:
            self.opener(url)
            return {"ok": True, "browser": "default", "url": url,
                    "message": "Browser mein khol diya Malik."}
        return {"ok": False, "message":
                "Malik, browser nahi mila."}


# ---------------------------------------------------------- tray
def tray_status(importer=None):
    """Tray/background ki asal halat — pystray ho to available."""
    try:
        if importer:
            importer("pystray")
        else:
            import pystray  # noqa: F401
        return {"ok": True, "available": True,
                "message": "Tray available hai Malik — Aronic "
                           "background mein reh sakta hai."}
    except Exception:
        return {"ok": True, "available": False,
                "message": "Malik, tray ke liye pystray chahiye "
                           "(pip install pystray). Baghair is ke "
                           "Aronic window se hi chalta hai."}


# ---------------------------------------------------------- commands
def parse_access_command(text):
    """Roman Urdu hukm -> access action dict ya None."""
    t = re.sub(r"\s+", " ", str(text or "").strip().lower())
    if not t:
        return None
    if re.search(r"(konsi|kaun si) window|active window|saamne "
                 r"(kya|konsi app)|foreground", t):
        return {"action": "active_window"}
    if re.search(r"screen par kya|elements? (dikhao|batao)|"
                 r"window mein kya hai", t):
        return {"action": "uia_inspect"}
    m = re.match(r"(.+?) (?:par |pe )?click karo$", t)
    if m and m.group(1) not in ("yahan", "wahan"):
        return {"action": "uia_click", "element": m.group(1)}
    if re.search(r"pc info|computer info|laptop ki info|uptime|"
                 r"kitni der se on|mera ip|ip address", t):
        return {"action": "pc_info"}
    if re.search(r"services? (ki )?(halat|status)|konsi services", t):
        return {"action": "services_status"}
    if re.search(r"(gaana|gana|music|video) (pause|roko|band karo)|"
                 r"^pause karo$", t):
        return {"action": "media_control", "media": "pause"}
    if re.search(r"(gaana|gana|music|video) (chalao|play karo)|"
                 r"^play karo$", t):
        return {"action": "media_control", "media": "play"}
    if re.search(r"agla (gaana|gana|song)|next (song|track)", t):
        return {"action": "media_control", "media": "next"}
    if re.search(r"pichla (gaana|gana|song)|previous (song|track)", t):
        return {"action": "media_control", "media": "previous"}
    if re.search(r"naya tab|new tab", t):
        return {"action": "hotkey", "hotkey": "new_tab"}
    if re.search(r"tab band|close tab", t):
        return {"action": "hotkey", "hotkey": "close_tab"}
    if re.search(r"fullscreen|full screen", t):
        return {"action": "hotkey", "hotkey": "fullscreen"}
    if re.search(r"desktop dikhao|show desktop", t):
        return {"action": "hotkey", "hotkey": "show_desktop"}
    if re.search(r"refresh karo|page refresh", t):
        return {"action": "hotkey", "hotkey": "refresh"}
    m = re.match(r"(enter|esc|tab|space|backspace) dabao$", t)
    if m:
        return {"action": "press_key", "key": m.group(1)}
    m = re.match(r"scroll (upar|neeche|niche|up|down)(?: karo)?$", t)
    if m:
        return {"action": "scroll_access",
                "direction": "up" if m.group(1) in ("upar", "up")
                else "down"}
    m = re.match(r"incognito (?:mein )?(.+?) kholo$", t)
    if m:
        site = m.group(1).strip()
        url = site if site.startswith("http") else \
            "https://" + (site if "." in site else site + ".com")
        return {"action": "browser_open", "url": url,
                "incognito": True}
    if re.search(r"tray|background mein (chalao|rakho)", t):
        return {"action": "tray_status"}
    return None
