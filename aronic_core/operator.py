"""Aronic operator engine: window/app control, system control,
tool registry, multi-step workflow with verification + recovery.

Design rules (Malik, Ultimate prompt):
- Safe subprocess only: argument lists, never shell strings.
- Destructive actions (shutdown/restart/sign-out/hibernate, app
  close, file organize) need explicit confirmation.
- Never pretend success: every action verifies its result where
  possible and reports the actual outcome in Roman Urdu.
- Windows APIs (ctypes user32) where feasible; honest
  "available nahi" instead of fake numbers.
- Everything injectable (runner / window backend) so tests mock
  Windows on any machine.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path

CONFIRM_ACTIONS = {"shutdown", "restart", "signout", "hibernate",
                   "close_app", "organize_files"}
POWER_ACTIONS = {"lock", "sleep", "hibernate", "signout",
                 "restart", "shutdown", "cancel_shutdown"}
WINDOW_ACTIONS = {"minimize", "maximize", "restore", "close",
                  "switch", "focus"}


def _default_runner(cmd, timeout=15):
    return subprocess.run(cmd, timeout=timeout, capture_output=True,
                          text=True)


# --------------------------------------------------------------- windows
class WindowsWindowBackend:
    """Asal Windows windows ctypes user32 se (koi extra package nahi)."""

    def __init__(self):
        import ctypes
        self.ctypes = ctypes
        self.user32 = ctypes.windll.user32
        self.kernel32 = ctypes.windll.kernel32

    def list_windows(self):
        user32, ctypes = self.user32, self.ctypes
        found = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                            ctypes.c_void_p)
        def _cb(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.strip()
            if not title:
                return True
            pid = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            found.append({
                "hwnd": int(hwnd), "title": title,
                "pid": int(pid.value),
                "process": self._process_name(int(pid.value)),
                "minimized": bool(user32.IsIconic(hwnd)),
                "maximized": bool(user32.IsZoomed(hwnd)),
            })
            return True

        user32.EnumWindows(_cb, 0)
        return found

    def _process_name(self, pid):
        try:
            import psutil
            return psutil.Process(pid).name()
        except Exception:
            pass
        try:
            ctypes = self.ctypes
            handle = self.kernel32.OpenProcess(0x1000, False, pid)
            if not handle:
                return ""
            try:
                buf = ctypes.create_unicode_buffer(512)
                size = ctypes.c_ulong(512)
                if self.kernel32.QueryFullProcessImageNameW(
                        handle, 0, buf, ctypes.byref(size)):
                    return os.path.basename(buf.value)
            finally:
                self.kernel32.CloseHandle(handle)
        except Exception:
            pass
        return ""

    def show(self, hwnd, action):
        codes = {"minimize": 6, "maximize": 3, "restore": 9}
        if action in codes:
            return bool(self.user32.ShowWindow(hwnd, codes[action]))
        if action in ("switch", "focus"):
            self.user32.ShowWindow(hwnd, 9)  # restore pehle
            return bool(self.user32.SetForegroundWindow(hwnd))
        if action == "close":
            # WM_CLOSE: app ko safai se band honay ka mauqa milta hai
            return bool(self.user32.PostMessageW(hwnd, 0x0010, 0, 0))
        raise ValueError("window action ghalat hai: %s" % action)

    def foreground_title(self):
        hwnd = self.user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = self.user32.GetWindowTextLengthW(hwnd)
        buf = self.ctypes.create_unicode_buffer(length + 1)
        self.user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value


def default_window_backend():
    if platform.system() == "Windows":
        try:
            return WindowsWindowBackend()
        except Exception:
            return None
    return None


def _norm(text):
    return re.sub(r"[^a-z0-9 ]+", " ",
                  str(text or "").lower()).strip()


class AppController:
    """Khuli apps: list, band, minimize/maximize/restore, switch."""

    def __init__(self, backend=None, sleeper=None):
        self.backend = backend if backend is not None \
            else default_window_backend()
        self.sleeper = sleeper or time.sleep

    def _require(self):
        if self.backend is None:
            raise ValueError(
                "Window control sirf Windows par chalta hai Malik — "
                "is machine par available nahi hai.")

    def running_apps(self):
        self._require()
        try:
            front = self.backend.foreground_title()
        except Exception:
            front = ""
        apps, seen = [], set()
        for win in self.backend.list_windows():
            key = (win.get("process") or win["title"]).lower()
            if key in seen:
                continue
            seen.add(key)
            apps.append({"name": win.get("process") or win["title"],
                         "title": win["title"],
                         "pid": win.get("pid"),
                         "minimized": bool(win.get("minimized")),
                         "maximized": bool(win.get("maximized")),
                         "foreground": bool(front) and
                         win["title"] == front})
        return apps

    # Bola naam -> asal process/title pehchan. Sirf yehi pehchan
    # band/switch hogi; milta-julta tukra kisi aur app ko nahi marega.
    _IDENTITIES = {
        "whatsapp": ("whatsapp",), "watsap": ("whatsapp",),
        "chrome": ("chrome",), "google chrome": ("chrome",),
        "krom": ("chrome",), "browser": ("chrome", "msedge", "firefox"),
        "vs code": ("code",), "vscode": ("code",),
        "visual studio code": ("code",),
        "calculator": ("calculator", "calc"),
        "kalkulator": ("calculator", "calc"),
        "notepad": ("notepad",), "notpad": ("notepad",),
        "file explorer": ("explorer",), "explorer": ("explorer",),
        "spotify": ("spotify",), "camera": ("camera",),
        "youtube": ("youtube",), "facebook": ("facebook",),
        "instagram": ("instagram",), "tiktok": ("tiktok",),
    }
    _CURRENT = {"window", "current window", "ye window", "is window",
                "saamne wali window", "active window"}

    def is_running(self, name):
        return self.find_window(name) is not None

    def _matches(self, name):
        wanted = _norm(name)
        if not wanted:
            return []
        if wanted in self._CURRENT:
            front = ""
            try:
                front = self.backend.foreground_title()
            except Exception:
                pass
            return [w for w in self.backend.list_windows()
                    if front and w["title"] == front]
        identities = self._IDENTITIES.get(wanted, (wanted,))
        exact, titled = [], []
        for win in self.backend.list_windows():
            process = _norm(re.sub(r"\.exe$", "",
                                   str(win.get("process") or ""), flags=re.I))
            title = _norm(win["title"])
            if process in identities:
                exact.append(win)
            elif any((" " + i + " ") in (" " + title + " ")
                     for i in identities):
                titled.append(win)
        return exact or titled

    def find_window(self, name):
        self._require()
        matches = self._matches(name)
        return matches[0] if matches else None

    def window_action(self, name, action, confirmed=False):
        action = str(action or "").lower()
        if action not in WINDOW_ACTIONS:
            raise ValueError("window action ghalat hai: %s" % action)
        if action == "close" and not confirmed:
            return {"ok": False, "needs_confirm": True,
                    "message": "%s band karun Malik? Kaam save na ho "
                               "to ur sakta hai. “Haan” bolo to band "
                               "kar dunga." % name}
        matches = self._matches(name)
        # Ek naam ki kai alag apps/windows hon to andazay se band
        # nahi karna — pehle Malik se poochho konsi wali.
        identities = {(w.get("process") or w["title"]).lower()
                      for w in matches}
        if len(identities) > 1:
            return {"ok": False, "needs_choice": True,
                    "choice_kind": "window",
                    "choices": sorted({w["title"] for w in matches}),
                    "message": "Malik, “%s” naam ki kai khuli windows "
                               "mili hain: %s. Konsi wali par karun?"
                               % (name, ", ".join(
                                   sorted({w["title"]
                                           for w in matches})))}
        win = matches[0] if matches else None
        if win is None:
            running = [a["name"] for a in self.running_apps()][:8]
            return {"ok": False, "not_running": True,
                    "message": "%s khula hua nahi mila Malik. Abhi "
                               "khuli apps: %s"
                               % (name, ", ".join(running) or "koi nahi")}
        last_error = None
        for _attempt in range(2):  # recovery: ek dobara koshish
            try:
                self.backend.show(win["hwnd"], action)
                break
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                self.sleeper(0.3)
        else:
            return {"ok": False,
                    "message": "%s par %s nahi ho saka Malik: %s"
                               % (name, action, last_error)}
        verified = self._verify(name, action, win)
        labels = {"minimize": "minimize kar diya",
                  "maximize": "bari (maximize) kar di",
                  "restore": "wapis normal size par la diya",
                  "close": "band kar diya",
                  "switch": "saamne la diya",
                  "focus": "saamne la diya"}
        result = {"ok": True, "verified": verified,
                  "app": win.get("process") or win["title"],
                  "message": "%s %s hai Malik."
                             % (win["title"], labels[action])}
        if not verified:
            result["message"] += (" (Window ki halat confirm nahi "
                                  "ho saki, screen par dekh lo.)")
        return result

    def _verify(self, name, action, target=None):
        try:
            self.sleeper(0.25)
            windows = self.backend.list_windows()
            if action == "close":
                # Wahi hwnd gaya ho tab hi band mana jayega; doosri
                # isi naam ki window rehna kamyabi nahi rokta.
                return not any(w.get("hwnd") == (target or {}).get("hwnd")
                               for w in windows)
            win = next((w for w in windows
                        if w.get("hwnd") == (target or {}).get("hwnd")),
                       None) or self.find_window(name)
            if win is None:
                return False
            if action == "minimize":
                return bool(win.get("minimized"))
            if action == "maximize":
                return bool(win.get("maximized"))
            if action == "restore":
                return not win.get("minimized")
            if action in ("switch", "focus"):
                title = ""
                if hasattr(self.backend, "foreground_title"):
                    title = self.backend.foreground_title()
                return bool(title) and title == win["title"]
        except Exception:
            return False
        return True


# ---------------------------------------------------------------- system
def power_command(action, system=None):
    system = system or platform.system()
    if system == "Windows":
        return {
            "lock": ["rundll32.exe", "user32.dll,LockWorkStation"],
            "sleep": ["rundll32.exe", "powrprof.dll,SetSuspendState",
                      "0,1,0"],
            "hibernate": ["shutdown", "/h"],
            "signout": ["shutdown", "/l"],
            "restart": ["shutdown", "/r", "/f", "/t", "3"],
            "shutdown": ["shutdown", "/s", "/f", "/t", "3"],
            "cancel_shutdown": ["shutdown", "/a"],
        }[action]
    return {
        "lock": ["loginctl", "lock-session"],
        "sleep": ["systemctl", "suspend"],
        "hibernate": ["systemctl", "hibernate"],
        "signout": ["loginctl", "terminate-session", "self"],
        "restart": ["systemctl", "reboot"],
        "shutdown": ["systemctl", "poweroff"],
        "cancel_shutdown": ["shutdown", "-c"],
    }[action]


class SystemController:
    """Power, volume, brightness, status, screenshot, files."""

    def __init__(self, runner=None, system=None, home=None):
        self.runner = runner or _default_runner
        self.system = system or platform.system()
        self.home = Path(home or os.path.expanduser("~"))

    # -- power ------------------------------------------------------
    def power(self, action, confirmed=False):
        action = str(action or "").lower()
        if action not in POWER_ACTIONS:
            raise ValueError("ye power action allowed nahi hai")
        if action in CONFIRM_ACTIONS and not confirmed:
            return {"ok": False, "needs_confirm": True,
                    "message": "Pakka %s karun Malik? “Haan” bolo to "
                               "kar dunga." % action}
        cmd = power_command(action, self.system)
        result = self.runner(cmd)
        code = getattr(result, "returncode", 0)
        if code and action in ("shutdown", "restart") and \
                self.system == "Windows":
            # Pehle se scheduled shutdown naye hukm ko rokta hai —
            # cancel karke dobara (agent19 wala sabak)
            try:
                self.runner(["shutdown", "/a"])
            except Exception:
                pass
            result = self.runner(cmd)
            code = getattr(result, "returncode", 0)
        if code:
            return {"ok": False, "exit_code": code,
                    "message": "Malik, %s nahi hua (code %s) — "
                               "laptop waisa hi hai, dobara bolo."
                               % (action, code)}
        labels = {
            "lock": "PC lock kar diya hai.",
            "sleep": "PC sleep par ja raha hai.",
            "hibernate": "PC hibernate ho raha hai.",
            "signout": "Sign out ho raha hai Malik.",
            "restart": "Laptop 3 second mein restart ho raha hai. "
                       "Rokna ho to bolo: shutdown cancel karo.",
            "shutdown": "Laptop 3 second mein band ho raha hai. "
                        "Rokna ho to bolo: shutdown cancel karo.",
            "cancel_shutdown": "Shutdown cancel kar diya hai Malik.",
        }
        return {"ok": True, "message": labels[action],
                "countdown": 3 if action in ("restart", "shutdown")
                else 0}

    # -- volume / brightness ---------------------------------------
    def volume(self, direction="up", level=None):
        if level is not None:
            level = max(0, min(100, int(level)))
            if self.system == "Windows":
                # Fixed script, sirf validated int jata hai
                script = ("$w=New-Object -ComObject WScript.Shell;"
                          "1..50|%%{$w.SendKeys([char]174)};"
                          "1..%d|%%{$w.SendKeys([char]175)}"
                          % round(level / 2))
                cmd = ["powershell", "-NoProfile", "-Command", script]
            else:
                cmd = ["pactl", "set-sink-volume", "@DEFAULT_SINK@",
                       "%d%%" % level]
            self.runner(cmd)
            return {"ok": True, "message": "Awaz %d%% kar di hai." % level}
        direction = str(direction).lower()
        if direction not in ("up", "down", "mute"):
            raise ValueError("volume direction ghalat hai")
        if self.system == "Windows":
            code = {"up": 175, "down": 174, "mute": 173}[direction]
            cmd = ["powershell", "-NoProfile", "-Command",
                   "(New-Object -ComObject WScript.Shell)"
                   ".SendKeys([char]%d)" % code]
        elif direction == "mute":
            cmd = ["pactl", "set-sink-mute", "@DEFAULT_SINK@",
                   "toggle"]
        else:
            cmd = ["pactl", "set-sink-volume", "@DEFAULT_SINK@",
                   "5%+" if direction == "up" else "5%-"]
        self.runner(cmd)
        label = {"up": "Awaz barha di hai.", "down": "Awaz kam kar di hai.",
                 "mute": "Awaz band/on kar di hai."}[direction]
        return {"ok": True, "message": label}

    def brightness(self, level=None, direction=None):
        if level is None and direction in ("up", "down"):
            current = self._brightness_level()
            if current is None:
                return {"ok": False, "message":
                        "Malik, is laptop par brightness parhna "
                        "available nahi — level bata do, maslan "
                        "“brightness 70 karo”."}
            level = current + (10 if direction == "up" else -10)
        if level is None:
            raise ValueError("brightness level chahiye")
        level = max(0, min(100, int(level)))
        if self.system == "Windows":
            script = ("(Get-WmiObject -Namespace root/WMI "
                      "-Class WmiMonitorBrightnessMethods)"
                      ".WmiSetBrightness(1,%d)" % level)
            cmd = ["powershell", "-NoProfile", "-Command", script]
        else:
            if not shutil.which("brightnessctl"):
                return {"ok": False, "message":
                        "Brightness ke liye brightnessctl chahiye "
                        "Malik, wo installed nahi hai."}
            cmd = ["brightnessctl", "set", "%d%%" % level]
        result = self.runner(cmd)
        if getattr(result, "returncode", 0):
            return {"ok": False, "message":
                    "Brightness nahi badli Malik — display driver "
                    "support nahi karta shayad."}
        return {"ok": True,
                "message": "Brightness %d%% kar di hai." % level}

    def _brightness_level(self):
        try:
            if self.system == "Windows":
                result = self.runner(
                    ["powershell", "-NoProfile", "-Command",
                     "(Get-WmiObject -Namespace root/WMI "
                     "-Class WmiMonitorBrightness).CurrentBrightness"])
            else:
                result = self.runner(["brightnessctl", "-m"])
            match = re.search(r"\d+", str(getattr(result, "stdout", "")))
            return int(match.group()) if match else None
        except Exception:
            return None

    # -- status ------------------------------------------------------
    def status(self):
        info = {"ok": True, "system": self.system,
                "cpu_cores": os.cpu_count()}
        try:
            import psutil
            info["cpu_percent"] = psutil.cpu_percent(interval=0.2)
            vm = psutil.virtual_memory()
            info["ram_percent"] = vm.percent
            info["ram_total_gb"] = round(vm.total / 1e9, 1)
            battery = psutil.sensors_battery()
            if battery is not None:
                info["battery_percent"] = round(battery.percent)
                info["charging"] = bool(battery.power_plugged)
        except Exception:
            info["note"] = ("Asal CPU/RAM/battery numbers ke liye: "
                            "pip install psutil")
        try:
            usage = shutil.disk_usage(str(self.home))
            info["disk_free_gb"] = round(usage.free / 1e9, 1)
            info["disk_total_gb"] = round(usage.total / 1e9, 1)
            info["disk_percent"] = round(
                usage.used / usage.total * 100, 1)
        except Exception:
            pass
        info["wifi"] = self._wifi_status()
        info["bluetooth"] = self._bluetooth_status()
        return info

    def _wifi_status(self):
        try:
            if self.system == "Windows":
                result = self.runner(
                    ["netsh", "wlan", "show", "interfaces"])
                out = str(getattr(result, "stdout", ""))
                ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.M)
                state = re.search(r"^\s*State\s*:\s*(.+)$", out, re.M)
                if ssid:
                    return {"connected": True,
                            "ssid": ssid.group(1).strip()}
                return {"connected": False,
                        "state": state.group(1).strip() if state
                        else "unknown"}
            result = self.runner(["nmcli", "-t", "-f",
                                  "ACTIVE,SSID", "dev", "wifi"])
            for line in str(getattr(result, "stdout", "")).splitlines():
                if line.startswith("yes:"):
                    return {"connected": True, "ssid": line[4:]}
            return {"connected": False}
        except Exception:
            return {"available": False,
                    "note": "Wi-Fi halat parhna available nahi"}

    def _bluetooth_status(self):
        try:
            if self.system == "Windows":
                result = self.runner(
                    ["powershell", "-NoProfile", "-Command",
                     "(Get-PnpDevice -Class Bluetooth -ErrorAction "
                     "SilentlyContinue | Where-Object Status -eq "
                     "'OK' | Measure-Object).Count"])
                count = re.search(r"\d+",
                                  str(getattr(result, "stdout", "")))
                return {"available": bool(count and
                                          int(count.group()) > 0)}
            result = self.runner(["bluetoothctl", "show"])
            out = str(getattr(result, "stdout", ""))
            return {"available": "Powered: yes" in out}
        except Exception:
            return {"available": False,
                    "note": "Bluetooth halat parhna available nahi"}

    # -- screenshot / files -----------------------------------------
    def screenshot(self, folder=None, grabber=None):
        folder = Path(folder or self.home / "Pictures" /
                      "Aronic Screenshots")
        folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = folder / ("aronic-%s.png" % stamp)
        counter = 1
        while path.exists():
            path = folder / ("aronic-%s-%d.png" % (stamp, counter))
            counter += 1
        if grabber is not None:
            grabber(str(path))
        else:
            try:
                from PIL import ImageGrab
                ImageGrab.grab().save(str(path))
            except Exception:
                try:
                    import pyautogui
                    pyautogui.screenshot(str(path))
                except Exception as exc:
                    return {"ok": False, "message":
                            "Screenshot nahi liya gaya Malik: %s" % exc}
        if not path.is_file():
            return {"ok": False,
                    "message": "Screenshot file nahi bani Malik."}
        return {"ok": True, "path": str(path),
                "message": "Screenshot le liya hai: %s" % path.name}

    def file_search(self, query, roots=None, limit=20):
        q = str(query or "").strip().lower()
        if len(q) < 2:
            raise ValueError("file ka naam thora saaf batao")
        roots = roots or [self.home / d for d in
                          ("Downloads", "Documents", "Desktop")]
        results = []
        for root in roots:
            root = Path(root)
            if not root.is_dir():
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames
                               if not d.startswith(".")]
                if Path(dirpath).relative_to(root).parts.__len__() > 3:
                    dirnames[:] = []
                    continue
                for name in filenames:
                    if q in name.lower():
                        full = Path(dirpath) / name
                        results.append({
                            "name": name, "path": str(full),
                            "folder": root.name,
                            "size": full.stat().st_size
                            if full.exists() else 0})
                        if len(results) >= limit:
                            return results
        return results

    ORGANIZE_MAP = {
        "Images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"},
        "Videos": {".mp4", ".mkv", ".avi", ".mov", ".webm"},
        "Documents": {".pdf", ".docx", ".doc", ".txt", ".md",
                      ".xlsx", ".pptx", ".csv"},
        "Audio": {".mp3", ".wav", ".ogg", ".m4a"},
        "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
        "Installers": {".exe", ".msi"},
    }

    def organize_files(self, folder="Downloads", dry_run=True,
                       confirmed=False):
        base = Path(folder)
        if not base.is_absolute():
            base = self.home / folder
        # Sirf ghar ke andar — system folders kabhi nahi
        try:
            base.resolve().relative_to(self.home.resolve())
        except ValueError:
            raise ValueError("ye folder ghar se bahir hai Malik, "
                             "organize nahi karunga")
        if not base.is_dir():
            raise ValueError("folder nahi mila: %s" % folder)
        plan = []
        for item in sorted(base.iterdir()):
            if not item.is_file():
                continue
            for category, exts in self.ORGANIZE_MAP.items():
                if item.suffix.lower() in exts:
                    plan.append((item, base / category / item.name))
                    break
        if dry_run or not confirmed:
            return {"ok": True, "dry_run": True,
                    "planned": len(plan),
                    "moves": [{"from": str(a), "to": str(b)}
                              for a, b in plan[:50]],
                    "message": "%d files organize hongi Malik. "
                               "Pakka karna ho to confirm karo."
                               % len(plan)}
        moved, skipped = 0, 0
        for src, dst in plan:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():  # overwrite kabhi nahi
                skipped += 1
                continue
            shutil.move(str(src), str(dst))
            moved += 1
        return {"ok": True, "moved": moved, "skipped": skipped,
                "message": "%d files organize kar di hain Malik%s."
                           % (moved, ", %d pehle se maujood thin is "
                              "liye chhor di" % skipped if skipped
                              else "")}

    def create_folder(self, name, parent="Documents"):
        clean = re.sub(r"[\\/:*?\"<>|]+", "", str(name or "")).strip()
        if not clean:
            raise ValueError("folder ka naam batao Malik")
        base = Path(parent)
        if not base.is_absolute():
            base = self.home / parent
        target = base / clean
        try:
            target.resolve().relative_to(self.home.resolve())
        except ValueError:
            raise ValueError("ye jagah ghar se bahir hai Malik")
        target.mkdir(parents=True, exist_ok=True)
        return {"ok": True, "path": str(target),
                "message": "Folder bana diya hai: %s" % clean}


# ---------------------------------------------------------- tool registry
class ToolRegistry:
    """Tool registry + verification + recovery + history.

    Har tool: naam, handler, risk, confirm lazmi ya nahi.
    Execute par audit callback + history entry; transient fail par
    ek recovery retry; verify function ho to natija check hota hai.
    """

    def __init__(self, audit=None):
        self.tools = {}
        self.history = []
        self.audit = audit

    def register(self, name, handler, risk="low", confirm=False,
                 verify=None):
        self.tools[name] = {"handler": handler, "risk": risk,
                            "confirm": confirm, "verify": verify}
        return self

    def names(self):
        return sorted(self.tools)

    def execute(self, name, params=None, confirmed=False,
                progress=None):
        params = params or {}
        tool = self.tools.get(name)
        started = time.time()
        if tool is None:
            result = {"ok": False,
                      "message": "Ye tool nahi hai Malik: %s" % name}
            self._record(name, params, result, started)
            return result
        if tool["confirm"] and not confirmed:
            result = {"ok": False, "needs_confirm": True,
                      "message": "Pakka %s karun Malik? “Haan” bolo "
                                 "to kar dunga." % name}
            self._record(name, params, result, started)
            return result
        if progress:
            progress(name, "running")
        result, last_error = None, None
        for attempt in range(2):
            try:
                result = tool["handler"](**params)
                if not isinstance(result, dict):
                    result = {"ok": True, "message": str(result)}
                if result.get("ok", True):
                    break
                last_error = result.get("message")
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                result = {"ok": False, "message": last_error}
            if attempt == 0:
                time.sleep(0.2)  # recovery retry
        if result.get("ok") and tool["verify"] is not None:
            try:
                result["verified"] = bool(tool["verify"](result))
            except Exception:
                result["verified"] = False
            if not result["verified"]:
                result["message"] = result.get("message", "") + \
                    " (Verify nahi ho saka, screen par dekh lo.)"
        if progress:
            progress(name, "done" if result.get("ok") else "failed")
        self._record(name, params, result, started)
        return result

    def _record(self, name, params, result, started):
        entry = {"tool": name, "params": dict(params),
                 "ok": bool(result.get("ok")),
                 "message": result.get("message", ""),
                 "seconds": round(time.time() - started, 3),
                 "time": time.strftime("%H:%M:%S")}
        self.history.append(entry)
        self.history = self.history[-100:]
        if self.audit is not None:
            try:
                self.audit("operator_tool", **entry)
            except Exception:
                pass


# ------------------------------------------------------------- workflows
def plan_workflow(command):
    """Compound hukm ko steps mein toro.

    "Chrome kholo, YouTube open karo aur Python tutorial search karo"
    -> open_app chrome / open_site youtube / site_search youtube.
    Deterministic parser — LLM ka intezar nahi, ghalat tool nahi.
    """
    text = " " + str(command or "").lower().strip() + " "
    text = re.sub(r"\b(you ?tube|yt)\b", "youtube", text)
    text = re.sub(r"\b(whats ?app|watsap)\b", "whatsapp", text)
    steps = []
    search = re.search(
        r"youtube (?:par |pe )?(?:search )?(?:karo )?(.+?)"
        r"(?: search karo| chalao)?$", text.strip())
    parts = re.split(r",| aur | phir | and | then ", text)
    context_site = "youtube" if "youtube" in text else ""
    for part in parts:
        part = part.strip(" .")
        if not part:
            continue
        m = re.match(r"(?:open )?([a-z0-9 ]+?) "
                     r"(?:kholo|open karo|open|chalao)$", part)
        m2 = re.match(r"(?:kholo|open) ([a-z0-9 ]+)$", part)
        site = re.search(
            r"(youtube|facebook|instagram|tiktok|whatsapp|gmail|"
            r"github|google) (?:kholo|open|chalao)", part)
        if ("youtube" in part or context_site == "youtube") and \
                ("search" in part or
                                  (search and part ==
                                   parts[-1].strip(" .") and
                                   len(parts) > 1)):
            query = ""
            qm = re.match(r"(.+?) search (?:karo)?$", part) or \
                re.search(r"search (?:karo )?(.+)$", part)
            if qm:
                query = qm.group(1).strip()
            elif search:
                query = search.group(1).strip()
            query = re.sub(r"^(youtube|par|pe)\s+", "", query)
            if query and query not in ("youtube", "kholo"):
                steps.append({"tool": "site_search",
                              "params": {"site": "youtube",
                                         "query": query},
                              "verify": "search results dikhen"})
                continue
        if site and site.group(1) not in ("chrome",):
            steps.append({"tool": "open_site",
                          "params": {"site": site.group(1)},
                          "verify": "%s khula ho" % site.group(1)})
            continue
        app = None
        if m:
            app = m.group(1).strip()
        elif m2:
            app = m2.group(1).strip()
        if app:
            app = re.sub(r"^(mera|meri|the)\s+", "", app)
            steps.append({"tool": "open_app",
                          "params": {"app": app},
                          "verify": "%s ki window saamne ho" % app})
            continue
        vol = re.search(r"volume (barhao|kam|mute|full)", part)
        if vol:
            steps.append({"tool": "volume",
                          "params": {"direction":
                                     {"barhao": "up", "kam": "down",
                                      "mute": "mute",
                                      "full": "up"}[vol.group(1)]},
                          "verify": "awaz badli ho"})
    # Duplicate lagatar steps hatao
    deduped = []
    for step in steps:
        if not deduped or deduped[-1] != step:
            deduped.append(step)
    return deduped


class WorkflowExecutor:
    """Multi-step kaam: tartib se, progress ke saath, fail par ruko
    aur sach batao konsa step ruka."""

    def __init__(self, registry):
        self.registry = registry

    def run(self, command_or_steps, confirmed=False, progress=None):
        if isinstance(command_or_steps, str):
            steps = plan_workflow(command_or_steps)
        else:
            steps = list(command_or_steps or [])
        if not steps:
            return {"ok": False, "steps": [],
                    "message": "Malik, is hukm ke steps samajh nahi "
                               "aye — thora saaf bolo."}
        results = []
        for index, step in enumerate(steps, 1):
            if progress:
                progress(index, len(steps), step["tool"], "running")
            result = self.registry.execute(
                step["tool"], step.get("params") or {},
                confirmed=confirmed)
            results.append({"step": index, "tool": step["tool"],
                            "params": step.get("params") or {},
                            "verify": step.get("verify", ""),
                            "ok": bool(result.get("ok")),
                            "message": result.get("message", "")})
            if progress:
                progress(index, len(steps), step["tool"],
                         "done" if result.get("ok") else "failed")
            if result.get("needs_confirm"):
                return {"ok": False, "needs_confirm": True,
                        "steps": results,
                        "message": result.get("message", "")}
            if not result.get("ok"):
                return {"ok": False, "steps": results,
                        "failed_step": index,
                        "message": "Step %d (%s) par ruk gaya Malik: "
                                   "%s" % (index, step["tool"],
                                           result.get("message", ""))}
        return {"ok": True, "steps": results,
                "message": "Saara kaam ho gaya Malik — %d steps "
                           "mukammal." % len(steps)}
