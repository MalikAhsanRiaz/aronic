"""Voice-controlled PC restore (build 2026-12-24-agent29).

Mic/STT transcript -> Roman Urdu normalize -> parsePcCommand ->
/api/action perform_action -> existing launch_installed_app /
_visual_open_whatsapp / _visual_generic_app -> window verify ->
spoken confirmation (executePcCommand speak(line)).

Sab mock hai; asal mic/apps Malik ke Windows laptop par confirm
honge. Frontend parser asal index.html se nikaal kar node mein
chalaya jata hai taake string-match wala jhoota test na ho.
"""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import aronic  # noqa: E402
from aronic_core.intent import parse_intent  # noqa: E402
from aronic_core.operator import AppController  # noqa: E402

HTML = (ROOT / "index.html").read_text(encoding="utf-8")
APPS = [
    {"name": "WhatsApp", "kind": "lnk", "path": "C:/WA.lnk"},
    {"name": "Google Chrome", "kind": "lnk", "path": "C:/Chrome.lnk"},
    {"name": "Visual Studio Code", "kind": "lnk", "path": "C:/Code.lnk"},
    {"name": "Spotify", "kind": "appid", "appid": "Spotify!App"},
    {"name": "Camera", "kind": "appid", "appid": "Camera!App"},
    {"name": "CapCut", "kind": "exe", "path": "C:/CapCut.exe"},
    {"name": "Code Runner", "kind": "lnk", "path": "C:/CR.lnk"},
]


class FakeBackend:
    def __init__(self, windows):
        self.windows = [dict(w) for w in windows]
        self.foreground = windows[0]["title"] if windows else ""
        self.shown = []

    def list_windows(self):
        return [dict(w) for w in self.windows]

    def show(self, hwnd, action):
        self.shown.append((hwnd, action))
        for win in list(self.windows):
            if win["hwnd"] != hwnd:
                continue
            if action == "close":
                self.windows.remove(win)
            elif action == "minimize":
                win["minimized"] = True
            elif action == "maximize":
                win["maximized"] = True
                win["minimized"] = False
            elif action in ("switch", "focus", "restore"):
                win["minimized"] = False
                self.foreground = win["title"]
        return True

    def foreground_title(self):
        return self.foreground


def win(hwnd, title, process):
    return {"hwnd": hwnd, "title": title, "pid": hwnd,
            "process": process, "minimized": False, "maximized": False}


@unittest.skipUnless(shutil.which("node"), "node nahi hai")
class FrontendVoiceParserTests(unittest.TestCase):
    def parse(self, phrases):
        script = r"""
const fs=require('fs');const html=fs.readFileSync('index.html','utf8');
function grab(name){const i=html.indexOf('function '+name);
 let d=0;const j=html.indexOf('{',i);
 for(let k=j;k<html.length;k++){if(html[k]=='{')d++;
  if(html[k]=='}'&&--d==0)return html.slice(i,k+1)}}
eval(grab('isStopCommand'));eval(grab('urduToRoman'));eval(grab('fuzzyNormalizeCommand'));
eval(grab('parsePcCommand'));
const phrases=JSON.parse(process.argv[1]);
console.log(JSON.stringify(phrases.map(t=>parsePcCommand(t))));
"""
        out = subprocess.run(
            ["node", "-e", script, json.dumps(phrases)],
            cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_all_malik_app_commands_reach_launcher(self):
        cases = {
            "Aronic WhatsApp kholo": ("whatsapp_open", None),
            "WhatsApp open karo": ("whatsapp_open", None),
            "YouTube chalao": ("youtube_home", None),
            "Chrome kholo": ("open_app", "chrome"),
            "Browser open karo": ("open_app", "chrome"),
            "Facebook chala do": ("open_site", "facebook"),
            "Instagram kholo": ("open_site", "instagram"),
            "TikTok open karo": ("open_site", "tiktok"),
            "Calculator kholo": ("open_app", "calculator"),
            "Notepad chalao": ("open_app", "notepad"),
            "VS Code open karo": ("open_app", "vs code"),
            "Spotify kholo": ("open_app", "spotify"),
            "File Explorer kholo": ("open_app", "file explorer"),
            "Camera open karo": ("open_app", "camera"),
            "CapCut kholo": ("open_app", "capcut"),
            "open Spotify": ("open_app", "spotify"),
        }
        results = self.parse(list(cases))
        for (phrase, (action, app)), got in zip(cases.items(), results):
            self.assertIsNotNone(got, phrase)
            self.assertEqual(got["action"], action, phrase)
            if app:
                self.assertEqual(got.get("app") or got.get("site"),
                                 app, phrase)

    def test_stt_variants_and_app_control(self):
        cases = {
            "watsap kholo": "whatsapp_open",
            "you tube chalao": "youtube_home",
            "face book kholo": "open_site",
            "insta gram kholo": "open_site",
            "tik tok kholo": "open_site",
            "krom kholo": "open_app",
            "notpad chalao": "open_app",
            "kalkulator kholo": "open_app",
            "WhatsApp band karo": "close_app",
            "close Chrome": "close_app",
            "Calculator band karo": "close_app",
            "YouTube browser tab close karo": "hotkey",
            "current window minimize karo": "window_action",
            "window maximize karo": "window_action",
            "switch to WhatsApp": "window_action",
            "Chrome par switch karo": "window_action",
            "band karo": "stop",
        }
        results = self.parse(list(cases))
        for (phrase, action), got in zip(cases.items(), results):
            self.assertEqual(got and got["action"], action, phrase)

    def test_every_voice_surface_unifies_on_sendchat(self):
        # Main mic, Voice Center, Live, Room, chat mic, text: sab
        # sendChat -> parsePcCommand -> executePcCommand -> speak.
        for needle in ("voiceTurn", "setLiveMode", "setRoomMode",
                       "settings.conversationMode",
                       "await sendChat(heard)",
                       "const cmd = parsePcCommand(text)",
                       "speak(line)"):
            self.assertIn(needle, HTML)
        self.assertIn("needs_choice", HTML)
        self.assertIn("pendingChoice.command", HTML)


class BackendLaunchTests(unittest.TestCase):
    def test_whatsapp_youtube_chrome_facebook_instagram(self):
        opened, ran = [], []
        backend = FakeBackend([win(1, "WhatsApp", "WhatsApp.exe")])
        r = aronic.perform_action(
            "whatsapp_open", {}, apps=APPS, opener=opened.append,
            runner=ran.append, sleeper=lambda s: None,
            window_backend=backend)
        self.assertTrue(r["ok"] and r["verified"])
        self.assertIn("WhatsApp open kar diya", r["message"])

        for site in ("facebook", "instagram", "tiktok", "youtube"):
            opened.clear()
            r = aronic.perform_action(
                "open_site", {"site": site}, apps=[],
                opener=opened.append, runner=lambda c: None,
                sleeper=lambda s: None, profiles=[])
            self.assertTrue(r["fallback"], site)
            self.assertIn(site, r["url"])

        r = aronic.perform_action(
            "open_app", {"app": "vs code"}, apps=APPS,
            opener=opened.append, runner=ran.append,
            sleeper=lambda s: None,
            window_backend=FakeBackend(
                [win(2, "Welcome - Visual Studio Code", "Code.exe")]))
        self.assertTrue(r["verified"])
        self.assertEqual(r["app"], "Visual Studio Code")

    def test_installed_first_unknown_and_ambiguous(self):
        opened = []
        r = aronic.perform_action(
            "open_app", {"app": "spotify"}, apps=APPS,
            opener=opened.append, runner=lambda c: None,
            sleeper=lambda s: None)
        self.assertEqual(r["app"], "Spotify")
        self.assertFalse(r.get("fallback"))
        r = aronic.perform_action(
            "open_app", {"app": "code"}, apps=APPS,
            sleeper=lambda s: None)
        self.assertTrue(r["needs_choice"])
        with self.assertRaises(ValueError) as ctx:
            aronic.perform_action(
                "open_app", {"app": "blender"}, apps=APPS,
                opener=lambda u: None, runner=lambda c: None,
                sleeper=lambda s: None)
        self.assertIn("installed nahi mili", str(ctx.exception))

    def test_launch_verification_honest_when_window_missing(self):
        r = aronic.perform_action(
            "open_app", {"app": "capcut"}, apps=APPS,
            opener=lambda u: None, runner=lambda c: None,
            sleeper=lambda s: None, window_backend=FakeBackend([]))
        self.assertFalse(r["ok"])
        self.assertFalse(r["verified"])
        self.assertIn("confirm nahi hui", r["message"])

    def test_no_shell_in_builtin_commands(self):
        for app in aronic.ALLOWED_APPS:
            cmd = aronic._app_command(app)
            self.assertNotIn("cmd", cmd)
            self.assertNotIn("powershell", cmd)
            self.assertIsInstance(cmd, list)

    def test_intent_parser_voice_variants(self):
        self.assertEqual(parse_intent("watsap kholo").name,
                         "whatsapp_open")
        intent = parse_intent("capcut chalao")
        self.assertEqual((intent.name, intent.slots["app"]),
                         ("open_app", "capcut"))
        intent = parse_intent("switch to whatsapp")
        self.assertEqual(intent.slots["action"], "switch")


class WindowIdentityTests(unittest.TestCase):
    def test_close_only_verified_identity_and_current_window(self):
        backend = FakeBackend([
            win(1, "WhatsApp", "WhatsApp.exe"),
            win(2, "WhatsApp Web - Chrome", "chrome.exe")])
        apps = AppController(backend, sleeper=lambda s: None)
        out = apps.window_action("whatsapp", "close", confirmed=True)
        self.assertTrue(out["ok"] and out["verified"])
        self.assertEqual([w["hwnd"] for w in backend.windows], [2])

        backend.foreground = "WhatsApp Web - Chrome"
        out = apps.window_action("current window", "minimize")
        self.assertTrue(out["ok"] and out["verified"])

    def test_ambiguous_close_asks_instead_of_killing(self):
        backend = FakeBackend([
            win(1, "Report - Word", "WINWORD.EXE"),
            win(2, "Report - Excel", "EXCEL.EXE")])
        apps = AppController(backend, sleeper=lambda s: None)
        out = apps.window_action("report", "close", confirmed=True)
        self.assertTrue(out["needs_choice"])
        self.assertEqual(len(backend.windows), 2)
        self.assertEqual(backend.shown, [])


if __name__ == "__main__":
    unittest.main()
