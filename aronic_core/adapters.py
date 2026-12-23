"""Adapters: browser, YouTube, WhatsApp, desktop and web services.

Every method returns a :class:`~aronic_core.models.ActionResult` with an
honest status.  Nothing here simulates success: opening a search page is
reported as opening a search page (not "playing"), a WhatsApp message is
only "sent" when an injected driver actually sent it, and anything that
needs the user's own login says so (``NEEDS_LOGIN``).  No CAPTCHA or
authentication bypass is attempted anywhere.

All side effects are injectable for tests: ``opener(url)`` replaces
``webbrowser.open``, ``runner(argv_list)`` replaces subprocess launching,
``gui`` replaces pyautogui and ``driver`` replaces WhatsApp automation.
Pure standard library.
"""
from __future__ import annotations

import platform as _platform
import re
import shutil
import subprocess
import webbrowser
from typing import Any, Callable, Iterable, Optional
from urllib.parse import quote, quote_plus, urlparse

from .models import ActionResult, Status

WHATSAPP_WEB_URL = "https://web.whatsapp.com/"


def _result(status: Status, message: str = "", **data: Any) -> ActionResult:
    return ActionResult(status=status, message=message, data=data)


def _open_url(opener: Optional[Callable[[str], Any]], url: str) -> ActionResult:
    """Validate + open ``url`` through ``opener`` (default webbrowser)."""
    parsed = urlparse(url or "")
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return _result(Status.ERROR,
                       f"Refusing to open non-http(s) URL: {url!r}", url=url)
    open_fn = opener or webbrowser.open
    try:
        outcome = open_fn(url)
    except Exception as exc:  # opener failure is reported, not hidden
        return _result(Status.ERROR, f"Could not open {url}: {exc}", url=url)
    if outcome is False:
        return _result(Status.ERROR, f"Browser refused to open {url}", url=url)
    return _result(Status.OK, f"Opened {url}", url=url)


# --------------------------------------------------------------------------
# Browser
# --------------------------------------------------------------------------
class BrowserAdapter:
    """Open URLs and web searches in the user's default browser."""

    ENGINES = {
        "google": "https://www.google.com/search?q={q}",
        "youtube": "https://www.youtube.com/results?search_query={q}",
        "bing": "https://www.bing.com/search?q={q}",
    }

    def __init__(self, opener: Optional[Callable[[str], Any]] = None):
        self.opener = opener

    def search_url(self, engine: str, query: str) -> str:
        key = (engine or "google").strip().lower()
        if key not in self.ENGINES:
            raise ValueError(
                f"Unknown search engine {engine!r}; "
                f"use one of {sorted(self.ENGINES)}")
        if not (query or "").strip():
            raise ValueError("Search query must not be empty")
        return self.ENGINES[key].format(q=quote_plus(query.strip()))

    def youtube_search_url(self, query: str) -> str:
        return self.search_url("youtube", query)

    def youtube_play_url(self, query: str) -> str:
        """URL that *finds* the video. Playback itself is not claimed:
        selecting/playing happens in the browser or the existing visual
        automation, so this is the search-results URL."""
        return self.youtube_search_url(query)

    def open_url(self, url: str) -> ActionResult:
        return _open_url(self.opener, url)

    # Alias used by generic tool routing.
    def open(self, url: str) -> ActionResult:
        return self.open_url(url)

    def open_search(self, query: str, engine: str = "google") -> ActionResult:
        try:
            url = self.search_url(engine, query)
        except ValueError as exc:
            return _result(Status.ERROR, str(exc), query=query, engine=engine)
        result = _open_url(self.opener, url)
        if result.ok:
            result.message = f"Opened {engine} search for {query!r}"
            result.data.update(query=query, engine=engine)
        return result

    def search(self, query: str, engine: str = "google") -> ActionResult:
        return self.open_search(query, engine=engine)


# --------------------------------------------------------------------------
# YouTube
# --------------------------------------------------------------------------
class YouTubeAdapter:
    """YouTube via official URLs; playback control needs a driver."""

    HOME_URL = "https://www.youtube.com/"
    CONTROLS = {"pause", "resume", "play", "volume_up", "volume_down",
                "mute", "unmute", "fullscreen", "next", "previous"}

    def __init__(self, opener: Optional[Callable[[str], Any]] = None,
                 driver: Optional[Callable[[str], Any]] = None):
        self.opener = opener
        self.driver = driver  # callable(action) -> bool, e.g. visual automation
        self._browser = BrowserAdapter(opener=opener)

    def search_url(self, query: str) -> str:
        return self._browser.youtube_search_url(query)

    def search(self, query: str) -> ActionResult:
        if not (query or "").strip():
            return _result(Status.ERROR, "YouTube search query is empty")
        result = _open_url(self.opener, self.search_url(query))
        if result.ok:
            result.message = f"Opened YouTube search for {query!r}"
            result.data.update(query=query)
        return result

    def play(self, query: str) -> ActionResult:
        """Open the search results for ``query``.

        Status is OK for *opening the results page*; the note makes clear
        that picking/playing the video happens in the browser or via the
        existing visual automation -- playback is not claimed here.
        """
        if not (query or "").strip():
            return _result(Status.ERROR, "Nothing to play: query is empty")
        url = self._browser.youtube_play_url(query)
        result = _open_url(self.opener, url)
        if result.ok:
            result.message = (
                f"Opened YouTube results for {query!r}. Selecting and "
                "playing the video happens in the browser / existing "
                "visual automation; playback is not confirmed here.")
            result.data.update(query=query, playing=False)
        return result

    def open(self) -> ActionResult:
        return _open_url(self.opener, self.HOME_URL)

    def control(self, action: str) -> ActionResult:
        act = (action or "").strip().lower().replace(" ", "_")
        if act not in self.CONTROLS:
            return _result(Status.ERROR,
                           f"Unknown YouTube control {action!r}; "
                           f"use one of {sorted(self.CONTROLS)}")
        if self.driver is None:
            return _result(
                Status.NOT_AVAILABLE,
                f"YouTube '{act}' needs a playback driver (visual "
                "automation / media keys) on this system; no driver is "
                "connected, so nothing was done.", action=act)
        try:
            outcome = self.driver(act)
        except Exception as exc:
            return _result(Status.ERROR, f"YouTube control failed: {exc}",
                           action=act)
        if isinstance(outcome, ActionResult):
            return outcome
        if outcome:
            return _result(Status.OK, f"YouTube control '{act}' done",
                           action=act)
        return _result(Status.ERROR,
                       f"YouTube control '{act}' was not completed",
                       action=act)


# --------------------------------------------------------------------------
# WhatsApp
# --------------------------------------------------------------------------
def _contact_names(contacts: Any) -> list[str]:
    """Normalise contacts (list of names / dicts, or name->info mapping)."""
    if not contacts:
        return []
    if isinstance(contacts, dict):
        return [str(k) for k in contacts.keys()]
    names = []
    for item in contacts:
        if isinstance(item, dict):
            name = item.get("name") or item.get("contact") or ""
        else:
            name = getattr(item, "name", item)
        if str(name).strip():
            names.append(str(name).strip())
    return names


class WhatsAppAdapter:
    """WhatsApp Web opening + confirmation-gated sending.

    Sending for real requires an injected ``driver(contact, message)``
    (the existing visual automation).  Without one, a confirmed send only
    opens WhatsApp Web and reports ``NEEDS_LOGIN`` with the message
    explicitly NOT sent.  Ambiguous contacts are never guessed.
    """

    def __init__(self, opener: Optional[Callable[[str], Any]] = None,
                 driver: Optional[Callable[[str, str], Any]] = None,
                 contacts: Any = None):
        self.opener = opener
        self.driver = driver
        self.contacts = contacts

    # -- contact resolution -------------------------------------------------
    def resolve_contact(self, name: str,
                        contacts: Any = None) -> tuple[Status, list[str]]:
        """Return ``(status, matches)`` for ``name``.

        Exact case-insensitive match wins.  A single partial match is
        unambiguous.  Multiple partial matches -> NEEDS_CONFIRMATION with
        the candidates.  No match (or no contact list to check against)
        -> ERROR / NOT_AVAILABLE with an empty list.
        """
        query = (name or "").strip().lower()
        names = _contact_names(contacts if contacts is not None
                               else self.contacts)
        if not query:
            return Status.ERROR, []
        if not names:
            return Status.NOT_AVAILABLE, []
        exact = [n for n in names if n.lower() == query]
        if exact:
            return Status.OK, exact[:1]
        q_tokens = set(query.split())
        partial = []
        for n in names:
            low = n.lower()
            if query in low or low in query or q_tokens <= set(low.split()):
                partial.append(n)
        if len(partial) == 1:
            return Status.OK, partial
        if len(partial) > 1:
            return Status.NEEDS_CONFIRMATION, partial
        return Status.ERROR, []

    # -- actions -------------------------------------------------------------
    def open(self) -> ActionResult:
        result = _open_url(self.opener, WHATSAPP_WEB_URL)
        if result.ok:
            result.message = ("Opened WhatsApp Web. Log in / link your "
                              "phone there if prompted.")
        return result

    def send_message(self, contact: str, message: str,
                     confirmed: bool = False,
                     contacts: Any = None) -> ActionResult:
        contact = (contact or "").strip()
        message = message or ""
        if not contact:
            return _result(Status.ERROR, "No WhatsApp contact given",
                           sent=False)
        if not message.strip():
            return _result(Status.ERROR, "WhatsApp message is empty",
                           sent=False)

        known = contacts if contacts is not None else self.contacts
        resolved = contact
        if known:
            status, matches = self.resolve_contact(contact, known)
            if status == Status.NEEDS_CONFIRMATION:
                return _result(
                    Status.NEEDS_CONFIRMATION,
                    f"'{contact}' matches multiple contacts: "
                    f"{', '.join(matches)}. Which one? Nothing was sent.",
                    candidates=matches, sent=False)
            if status != Status.OK:
                return _result(
                    status,
                    f"No contact matching '{contact}' was found. "
                    "Nothing was sent.", sent=False)
            resolved = matches[0]

        if not confirmed:
            return _result(
                Status.NEEDS_CONFIRMATION,
                f"Confirm sending this WhatsApp message to {resolved}: "
                f"{message!r}. Nothing was sent yet.",
                contact=resolved, message_preview=message, sent=False)

        if self.driver is None:
            opened = _open_url(self.opener, WHATSAPP_WEB_URL)
            return _result(
                Status.NEEDS_LOGIN,
                "Opened WhatsApp Web, but the message was NOT sent: no "
                "WhatsApp driver is connected here, and sending needs "
                "you logged in. Send it from WhatsApp Web, or connect "
                "the visual-automation driver.",
                contact=resolved, message_preview=message, sent=False,
                url=WHATSAPP_WEB_URL, opened=opened.ok)

        try:
            outcome = self.driver(resolved, message)
        except Exception as exc:
            return _result(Status.ERROR,
                           f"WhatsApp driver failed: {exc}",
                           contact=resolved, sent=False)
        if isinstance(outcome, ActionResult):
            return outcome
        if outcome:
            return _result(Status.OK,
                           f"WhatsApp message sent to {resolved}",
                           contact=resolved, sent=True)
        return _result(Status.ERROR,
                       f"WhatsApp driver did not send the message to "
                       f"{resolved}", contact=resolved, sent=False)

    # Alias for generic routing.
    def send(self, contact: str, message: str, confirmed: bool = False,
             contacts: Any = None) -> ActionResult:
        return self.send_message(contact, message, confirmed=confirmed,
                                 contacts=contacts)

    def verify(self, contact: str = "", message: str = "",
               **_kw: Any) -> ActionResult:
        """After-send check: without a live driver we cannot see the
        chat, so say so instead of claiming delivery."""
        if self.driver is not None:
            return _result(Status.OK,
                           "Message driver ke zariye bheja gaya tha; "
                           "chat mein delivery check kar lo.",
                           contact=contact)
        return _result(Status.NEEDS_LOGIN,
                       "Delivery verify nahi ho saki — WhatsApp chat "
                       "khud check karo ke message gaya hai.",
                       contact=contact)

    def read_unread(self) -> ActionResult:
        reader = getattr(self.driver, "read_unread", None)
        if reader is None:
            _open_url(self.opener, WHATSAPP_WEB_URL)
            return _result(
                Status.NEEDS_LOGIN,
                "Reading unread WhatsApp messages needs you logged in "
                "and a connected driver; opened WhatsApp Web instead. "
                "No messages were read.", url=WHATSAPP_WEB_URL)
        try:
            unread = reader()
        except Exception as exc:
            return _result(Status.ERROR, f"Could not read unread: {exc}")
        return _result(Status.OK, "Unread WhatsApp messages read",
                       unread=unread)

    def summarize(self) -> ActionResult:
        summarizer = getattr(self.driver, "summarize", None)
        if summarizer is None:
            _open_url(self.opener, WHATSAPP_WEB_URL)
            return _result(
                Status.NEEDS_LOGIN,
                "Summarizing WhatsApp chats needs you logged in and a "
                "connected driver; opened WhatsApp Web instead. "
                "Nothing was read or summarized.", url=WHATSAPP_WEB_URL)
        try:
            summary = summarizer()
        except Exception as exc:
            return _result(Status.ERROR, f"Could not summarize: {exc}")
        return _result(Status.OK, "WhatsApp summary ready", summary=summary)


# --------------------------------------------------------------------------
# Desktop
# --------------------------------------------------------------------------
class DesktopAdapter:
    """Launch apps and (where really possible) drive the GUI/system.

    GUI actions delegate to an injected ``gui`` object (pyautogui-shaped)
    or to a real pyautogui on Windows.  On a non-Windows system without
    an injected gui they honestly report NOT_AVAILABLE.  Volume/brightness
    use real platform commands through ``runner`` and check the tool
    exists first -- they never fake a change.
    """

    # Known apps -> candidate executables, most preferred first.
    APP_MAP = {
        "chrome": ["chrome.exe", "google-chrome", "google-chrome-stable",
                   "chromium", "chromium-browser"],
        "edge": ["msedge.exe", "microsoft-edge", "microsoft-edge-stable"],
        "notepad": ["notepad.exe", "gedit", "gnome-text-editor", "kate"],
        "calculator": ["calc.exe", "gnome-calculator", "kcalc"],
        "explorer": ["explorer.exe", "nautilus", "dolphin", "thunar"],
        "whatsapp": ["WhatsApp.exe", "whatsapp"],
        "facebook": ["Facebook.exe", "facebook"],
        "instagram": ["Instagram.exe", "instagram"],
        "tiktok": ["TikTok.exe", "tiktok"],
        "youtube": ["YouTube.exe", "youtube"],
        "spotify": ["Spotify.exe", "spotify"],
        "vscode": ["code.exe", "code"],
        "code": ["code.exe", "code"],
    }
    # Windows system apps launchable by name even if not on PATH.
    _WINDOWS_SYSTEM_APPS = {"notepad", "calculator", "explorer"}

    def __init__(self, platform_name: Optional[str] = None,
                 gui: Any = None,
                 runner: Optional[Callable[[list[str]], Any]] = None,
                 which: Optional[Callable[[str], Optional[str]]] = None):
        self.platform = (platform_name or _platform.system() or "").lower()
        self.gui = gui
        self.runner = runner
        self.which = which or shutil.which

    # -- status ---------------------------------------------------------------
    def _pyautogui_available(self) -> bool:
        if self.gui is not None:
            return True
        try:
            import importlib.util
            return importlib.util.find_spec("pyautogui") is not None
        except Exception:
            return False

    def status(self) -> ActionResult:
        available = self._pyautogui_available()
        return _result(
            Status.OK,
            f"Desktop on {self.platform or 'unknown platform'}; "
            f"pyautogui {'available' if available else 'not available'}",
            platform=self.platform, pyautogui_available=available,
            gui_injected=self.gui is not None)

    def availability(self) -> ActionResult:
        return self.status()

    # -- process launching ------------------------------------------------------
    def _launch(self, argv: list[str]) -> ActionResult:
        if self.runner is not None:
            try:
                outcome = self.runner(list(argv))
            except Exception as exc:
                return _result(Status.ERROR, f"Launch failed: {exc}",
                               command=list(argv))
            if outcome is False or (isinstance(outcome, int)
                                    and not isinstance(outcome, bool)
                                    and outcome != 0):
                return _result(Status.ERROR,
                               f"Launch command failed: {argv}",
                               command=list(argv))
            return _result(Status.OK, f"Launched {argv[0]}",
                           command=list(argv))
        try:
            subprocess.Popen(list(argv))  # list form, never shell=True
        except Exception as exc:
            return _result(Status.ERROR, f"Could not launch {argv[0]}: {exc}",
                           command=list(argv))
        return _result(Status.OK, f"Launched {argv[0]}", command=list(argv))

    def _run(self, argv: list[str]) -> ActionResult:
        """Run a short command to completion (volume/brightness etc.)."""
        if self.runner is not None:
            try:
                outcome = self.runner(list(argv))
            except Exception as exc:
                return _result(Status.ERROR, f"Command failed: {exc}",
                               command=list(argv))
            code = getattr(outcome, "returncode", outcome)
            if outcome is False or (isinstance(code, int)
                                    and not isinstance(code, bool)
                                    and code != 0):
                return _result(Status.ERROR, f"Command failed: {argv}",
                               command=list(argv))
            return _result(Status.OK, "Command completed",
                           command=list(argv))
        try:
            proc = subprocess.run(list(argv), capture_output=True,
                                  text=True, timeout=15)
        except Exception as exc:
            return _result(Status.ERROR, f"Command failed: {exc}",
                           command=list(argv))
        if proc.returncode != 0:
            return _result(Status.ERROR,
                           f"Command failed ({proc.returncode}): "
                           f"{(proc.stderr or '').strip()}",
                           command=list(argv))
        return _result(Status.OK, "Command completed", command=list(argv),
                       stdout=(proc.stdout or "").strip())

    def open_app(self, name: str) -> ActionResult:
        key = {"insta": "instagram", "ig": "instagram", "fb": "facebook",
               "yt": "youtube", "wa": "whatsapp",
               "tik tok": "tiktok"}.get((name or "").strip().lower(),
                                        (name or "").strip().lower())
        if not key:
            return _result(Status.ERROR, "No app name given")
        candidates = self.APP_MAP.get(key)
        if candidates is None:
            found = self.which(key)
            if not found:
                return _result(
                    Status.NOT_AVAILABLE,
                    f"Unknown app {name!r}: not in the known app map and "
                    "not found on PATH on this system.", app=key)
            candidates = [found]
        for candidate in candidates:
            found = self.which(candidate)
            if found:
                result = self._launch([found])
                result.data.update(app=key)
                if result.ok:
                    result.message = f"Opened {key}"
                return result
        if self.platform.startswith("win") and key in self._WINDOWS_SYSTEM_APPS:
            result = self._launch([candidates[0]])
            result.data.update(app=key)
            if result.ok:
                result.message = f"Opened {key}"
            return result
        return _result(
            Status.NOT_AVAILABLE,
            f"{key} is known but none of {candidates} was found on this "
            "system, so it was not launched.", app=key)

    def close_app(self, name: str, confirmed: bool = False) -> ActionResult:
        key = (name or "").strip().lower()
        if not key:
            return _result(Status.ERROR, "No app name given")
        if not confirmed:
            return _result(Status.NEEDS_CONFIRMATION,
                           f"Confirm closing {key}. Nothing was closed.",
                           app=key)
        candidates = self.APP_MAP.get(key, [key])
        image = candidates[0]
        if self.platform.startswith("win"):
            if not image.lower().endswith(".exe"):
                image += ".exe"
            argv = ["taskkill", "/IM", image]
        else:
            argv = ["pkill", "-f", image.replace(".exe", "")]
        result = self._run(argv)
        result.data.update(app=key)
        if result.ok:
            result.message = f"Closed {key}"
        return result

    # -- GUI actions ------------------------------------------------------------
    def _gui(self) -> Any:
        if self.gui is not None:
            return self.gui
        if self.platform.startswith("win"):
            try:
                import pyautogui  # lazy: Windows GUI automation only
                return pyautogui
            except Exception:
                return None
        return None

    def _gui_action(self, method_names: Iterable[str], args: tuple,
                    label: str) -> ActionResult:
        gui = self._gui()
        if gui is None:
            return _result(
                Status.NOT_AVAILABLE,
                f"{label} needs GUI automation (pyautogui on Windows); "
                f"not available on {self.platform or 'this system'} "
                "here, so nothing was done.")
        for method in method_names:
            fn = getattr(gui, method, None)
            if callable(fn):
                try:
                    fn(*args)
                except Exception as exc:
                    return _result(Status.ERROR, f"{label} failed: {exc}")
                return _result(Status.OK, f"{label} done")
        return _result(Status.NOT_AVAILABLE,
                       f"Connected GUI driver has no {label} method")

    def click(self, x: int, y: int) -> ActionResult:
        return self._gui_action(["click"], (x, y), f"Click at ({x}, {y})")

    def type_text(self, text: str) -> ActionResult:
        return self._gui_action(["typewrite", "write", "type_text"],
                                (text,), "Typing text")

    def scroll(self, amount: int) -> ActionResult:
        return self._gui_action(["scroll"], (amount,), "Scroll")

    def minimize(self) -> ActionResult:
        return self._gui_action(["minimize", "minimize_window"], (),
                                "Minimize window")

    def maximize(self) -> ActionResult:
        return self._gui_action(["maximize", "maximize_window"], (),
                                "Maximize window")

    def switch_window(self) -> ActionResult:
        return self._gui_action(["switch_window", "switch"], (),
                                "Switch window")

    def window_control(self, action: str) -> ActionResult:
        act = (action or "").strip().lower()
        mapping = {"minimize": self.minimize, "maximize": self.maximize,
                   "switch": self.switch_window,
                   "switch_window": self.switch_window}
        fn = mapping.get(act)
        if fn is None:
            return _result(Status.ERROR,
                           f"Unknown window action {action!r}")
        return fn()

    # -- volume / brightness ------------------------------------------------------
    @staticmethod
    def _check_level(level: Any) -> Optional[int]:
        try:
            value = int(level)
        except (TypeError, ValueError):
            return None
        return value if 0 <= value <= 100 else None

    def volume(self, action: str, level: Any = None) -> ActionResult:
        act = (action or "").strip().lower().replace(" ", "_")
        if act not in ("up", "down", "mute", "unmute", "toggle_mute", "set"):
            return _result(Status.ERROR, f"Unknown volume action {action!r}")
        pct = None
        if act == "set":
            pct = self._check_level(level)
            if pct is None:
                return _result(Status.ERROR,
                               "Volume level must be 0-100")
        if self.platform.startswith("win"):
            if act == "set":
                return _result(
                    Status.NOT_AVAILABLE,
                    "Setting an exact volume % on Windows needs the "
                    "audio endpoint API; only up/down/mute media keys "
                    "are wired here, so nothing was changed.")
            key = {"up": 175, "down": 174, "mute": 173,
                   "unmute": 173, "toggle_mute": 173}[act]
            argv = ["powershell", "-NoProfile", "-Command",
                    "$w=New-Object -ComObject WScript.Shell; "
                    f"$w.SendKeys([char]{key})"]
            result = self._run(argv)
        elif self.platform == "darwin":
            setting = {"up": "output volume (output volume of "
                             "(get volume settings) + 10)",
                       "down": "output volume (output volume of "
                               "(get volume settings) - 10)",
                       "mute": "output muted true",
                       "unmute": "output muted false",
                       "toggle_mute": "output muted not (output muted of "
                                      "(get volume settings))",
                       "set": f"output volume {pct}"}[act]
            result = self._run(["osascript", "-e", f"set volume {setting}"])
        else:  # Linux and others: pactl or honest NOT_AVAILABLE
            if not self.which("pactl"):
                return _result(
                    Status.NOT_AVAILABLE,
                    "Volume control needs 'pactl' (PulseAudio/PipeWire) "
                    "on this system and it was not found; volume was "
                    "not changed.")
            if act in ("mute", "unmute", "toggle_mute"):
                value = {"mute": "1", "unmute": "0",
                         "toggle_mute": "toggle"}[act]
                argv = ["pactl", "set-sink-mute", "@DEFAULT_SINK@", value]
            else:
                value = {"up": "+5%", "down": "-5%",
                         "set": f"{pct}%"}[act]
                argv = ["pactl", "set-sink-volume", "@DEFAULT_SINK@", value]
            result = self._run(argv)
        if result.ok:
            result.message = f"Volume {act} done"
            result.data.update(action=act, level=pct)
        return result

    def brightness(self, action: str, level: Any = None) -> ActionResult:
        act = (action or "").strip().lower().replace(" ", "_")
        if act not in ("up", "down", "set"):
            return _result(Status.ERROR,
                           f"Unknown brightness action {action!r}")
        pct = None
        if act == "set":
            pct = self._check_level(level)
            if pct is None:
                return _result(Status.ERROR,
                               "Brightness level must be 0-100")
        if self.platform.startswith("win"):
            if act != "set":
                return _result(
                    Status.NOT_AVAILABLE,
                    "Brightness up/down on Windows needs reading the "
                    "current level first; use set with a 0-100 level. "
                    "Nothing was changed.")
            argv = ["powershell", "-NoProfile", "-Command",
                    "(Get-WmiObject -Namespace root/WMI -Class "
                    "WmiMonitorBrightnessMethods).WmiSetBrightness"
                    f"(1,{pct})"]
            result = self._run(argv)
        elif self.platform == "darwin":
            return _result(Status.NOT_AVAILABLE,
                           "Brightness control is not wired on macOS "
                           "here; nothing was changed.")
        else:
            if not self.which("brightnessctl"):
                return _result(
                    Status.NOT_AVAILABLE,
                    "Brightness control needs 'brightnessctl' on this "
                    "system and it was not found; brightness was not "
                    "changed.")
            value = {"up": "+10%", "down": "10%-", "set": f"{pct}%"}[act]
            result = self._run(["brightnessctl", "set", value])
        if result.ok:
            result.message = f"Brightness {act} done"
            result.data.update(action=act, level=pct)
        return result


# --------------------------------------------------------------------------
# Web services (freelancing + Google)
# --------------------------------------------------------------------------
class ServicesAdapter:
    """Official-site adapter for freelancing/Google services.

    Opens home/search/inbox pages on the official domains and drafts
    reply/proposal text locally.  Anything inside an account needs the
    user logged in themselves (NEEDS_LOGIN); no CAPTCHA/auth bypass.
    """

    SERVICES: dict[str, dict[str, Optional[str]]] = {
        "fiverr": {
            "home": "https://www.fiverr.com/",
            "inbox": "https://www.fiverr.com/inbox",
            "search": "https://www.fiverr.com/search/gigs?query={q}",
        },
        "upwork": {
            "home": "https://www.upwork.com/",
            "inbox": "https://www.upwork.com/nx/messages/",
            "search": "https://www.upwork.com/nx/search/jobs/?q={q}",
        },
        "linkedin": {
            "home": "https://www.linkedin.com/",
            "inbox": "https://www.linkedin.com/messaging/",
            "search": "https://www.linkedin.com/search/results/all/"
                      "?keywords={q}",
        },
        "gmail": {
            "home": "https://mail.google.com/",
            "inbox": "https://mail.google.com/mail/u/0/#inbox",
            "search": "https://mail.google.com/mail/u/0/#search/{q}",
        },
        "drive": {
            "home": "https://drive.google.com/",
            "inbox": None,
            "search": "https://drive.google.com/drive/search?q={q}",
        },
        "docs": {"home": "https://docs.google.com/",
                 "inbox": None, "search": None},
        "sheets": {"home": "https://sheets.google.com/",
                   "inbox": None, "search": None},
        "calendar": {"home": "https://calendar.google.com/",
                     "inbox": "https://calendar.google.com/calendar/u/0/r",
                     "search": None},
        "office": {"home": "https://www.office.com/",
                   "inbox": None, "search": None},
        "whatsapp": {"home": WHATSAPP_WEB_URL,
                     "inbox": WHATSAPP_WEB_URL, "search": None},
        "youtube": {
            "home": "https://www.youtube.com/",
            "inbox": None,
            "search": "https://www.youtube.com/results?search_query={q}",
        },
    }

    ALIASES = {
        "google drive": "drive", "gdrive": "drive",
        "google docs": "docs", "google sheets": "sheets",
        "google calendar": "calendar", "microsoft office": "office",
        "ms office": "office", "microsoft 365": "office",
        "mail": "gmail", "email": "gmail", "yt": "youtube",
        "whats app": "whatsapp",
    }

    _EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    def __init__(self, opener: Optional[Callable[[str], Any]] = None):
        self.opener = opener

    def _service(self, service: str) -> Optional[str]:
        key = (service or "").strip().lower()
        key = self.ALIASES.get(key, key)
        return key if key in self.SERVICES else None

    def _unknown(self, service: str) -> ActionResult:
        return _result(Status.ERROR,
                       f"Unknown service {service!r}; known services: "
                       f"{', '.join(sorted(self.SERVICES))}",
                       service=service)

    def open(self, service: str) -> ActionResult:
        key = self._service(service)
        if key is None:
            return self._unknown(service)
        url = self.SERVICES[key]["home"]
        result = _open_url(self.opener, url)
        if result.ok:
            result.message = (f"Opened {key} ({url}). Log in there if "
                              "prompted; account content needs your login.")
            result.data.update(service=key)
        return result

    def search_url(self, service: str, query: str) -> Optional[str]:
        key = self._service(service)
        if key is None:
            return None
        template = self.SERVICES[key]["search"]
        if not template:
            return None
        return template.format(q=quote_plus((query or "").strip()))

    def search(self, service: str, query: str) -> ActionResult:
        key = self._service(service)
        if key is None:
            return self._unknown(service)
        if not (query or "").strip():
            return _result(Status.ERROR, "Search query is empty",
                           service=key)
        url = self.search_url(key, query)
        if url is None:
            return _result(
                Status.NOT_AVAILABLE,
                f"{key} has no public search URL wired here; open "
                f"{self.SERVICES[key]['home']} and search after logging "
                "in. Nothing was opened.",
                service=key, home_url=self.SERVICES[key]["home"])
        result = _open_url(self.opener, url)
        if result.ok:
            result.message = f"Opened {key} search for {query!r}"
            result.data.update(service=key, query=query)
        return result

    def inbox(self, service: str) -> ActionResult:
        key = self._service(service)
        if key is None:
            return self._unknown(service)
        url = self.SERVICES[key]["inbox"] or self.SERVICES[key]["home"]
        opened = _open_url(self.opener, url)
        if not opened.ok:
            return opened
        return _result(
            Status.NEEDS_LOGIN,
            f"Opened the {key} inbox page ({url}). Reading it needs you "
            "logged in yourself; no account content was accessed here.",
            service=key, url=url)

    # -- drafting (local template text; nothing is sent) ----------------------
    def draft_reply(self, context: Any,
                    tone: str = "professional") -> ActionResult:
        tone = (tone or "professional").strip().lower()
        sender = subject = detail = ""
        if isinstance(context, dict):
            sender = str(context.get("sender") or context.get("from") or "")
            subject = str(context.get("subject") or "")
            detail = str(context.get("message") or context.get("body")
                         or context.get("context") or "")
        else:
            detail = str(context or "")
        greeting_name = sender.split("@")[0].strip() if sender else ""
        greeting = f"Hi {greeting_name}," if greeting_name else "Hello,"
        subject_line = f' about "{subject}"' if subject else ""
        detail_line = (f" I have noted the details you shared: {detail}"
                       if detail else "")
        closings = {
            "professional": "Best regards",
            "formal": "Kind regards",
            "friendly": "Thanks so much",
            "brief": "Regards",
        }
        closing = closings.get(tone, "Best regards")
        if tone == "friendly":
            body = (f"{greeting}\n\nThanks for reaching out{subject_line}!"
                    f"{detail_line} I will get back to you with the next "
                    f"steps shortly.\n\n{closing},\n[Your Name]")
        elif tone == "brief":
            body = (f"{greeting}\n\nThank you for your message"
                    f"{subject_line}.{detail_line} I will follow up "
                    f"shortly.\n\n{closing},\n[Your Name]")
        else:
            body = (f"{greeting}\n\nThank you for your message"
                    f"{subject_line}.{detail_line} I appreciate you "
                    "getting in touch and will respond with the next "
                    f"steps shortly.\n\n{closing},\n[Your Name]")
        return _result(Status.OK, "Reply draft ready (not sent)",
                       draft=body, tone=tone)

    def draft_proposal(self, job_title: str,
                       skills: Any = None) -> ActionResult:
        title = (job_title or "").strip() or "your project"
        if isinstance(skills, (list, tuple)):
            skill_list = [str(s).strip() for s in skills if str(s).strip()]
        elif skills:
            skill_list = [s.strip() for s in str(skills).split(",")
                          if s.strip()]
        else:
            skill_list = []
        skills_text = (", ".join(skill_list) if skill_list
                       else "[your key skills]")
        draft = (
            f"Hello,\n\nI saw your posting for \"{title}\" and I would "
            f"love to help. My relevant skills include {skills_text}, "
            "and I focus on clear communication, on-time delivery and "
            "clean, well-tested work.\n\nHere is how I would approach "
            "it:\n1. Understand your exact requirements and goals.\n"
            "2. Share a short plan and timeline before starting.\n"
            "3. Deliver in small steps with regular updates, then "
            "revise based on your feedback.\n\nI am happy to answer "
            "any questions or share relevant samples. Looking forward "
            "to working with you.\n\nBest regards,\n[Your Name]")
        return _result(Status.OK, "Proposal draft ready (not sent)",
                       draft=draft, job_title=title, skills=skill_list)

    # -- email ------------------------------------------------------------------
    def verify(self, to: str = "", **_kw: Any) -> ActionResult:
        return _result(Status.NEEDS_LOGIN,
                       "Email Sent folder mein khud check karo — "
                       "compose window se bhejna tumhare haath mein hai.",
                       to=to)

    def send_email(self, to: str, subject: str, body: str,
                   confirmed: bool = False) -> ActionResult:
        to = (to or "").strip()
        if not self._EMAIL_RE.match(to):
            return _result(Status.ERROR,
                           f"Invalid email address: {to!r}", sent=False)
        if not confirmed:
            return _result(
                Status.NEEDS_CONFIRMATION,
                f"Confirm preparing an email to {to} with subject "
                f"{subject!r}. Nothing was opened or sent yet.",
                to=to, subject=subject, body_preview=body, sent=False)
        url = ("https://mail.google.com/mail/?view=cm&fs=1"
               f"&to={quote(to)}&su={quote(subject or '')}"
               f"&body={quote(body or '')}")
        opened = _open_url(self.opener, url)
        if not opened.ok:
            opened.data.update(sent=False)
            return opened
        return _result(
            Status.NEEDS_LOGIN,
            "Opened a Gmail compose window with the email filled in. "
            "The email has NOT been sent: log in if prompted and press "
            "Send yourself.",
            to=to, subject=subject, url=url, sent=False)
