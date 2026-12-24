"""Merged-zip launcher merge (build 2026-12-24-agent29).

Malik: "kehta hai open kar raha lekin karta nahi, jo zip di hai
us ke saath merge kar do." Merged zip ka proven rasta shortcut /
AppsFolder tha; current expanded discovery registry/common .exe ko
qareebi score par aage kar sakti thi aur spawn ke baad window na
aye to koi agli koshish nahi hoti thi. Ye tests mock spawn/window
se poori verified fallback chain check karte hain.
"""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import aronic  # noqa: E402

HTML = (ROOT / "index.html").read_text(encoding="utf-8")


def win(hwnd, title, process):
    return {"hwnd": hwnd, "title": title, "pid": hwnd,
            "process": process, "minimized": False, "maximized": False}


class FakeBackend:
    def __init__(self, windows=()):
        self.windows = [dict(w) for w in windows]

    def list_windows(self):
        return [dict(w) for w in self.windows]

    def show(self, hwnd, action):
        return True

    def foreground_title(self):
        return self.windows[0]["title"] if self.windows else ""


class MergedLauncherTests(unittest.TestCase):
    def test_shortcut_beats_near_exe_and_builtin(self):
        apps = [
            {"name": "Spotify", "kind": "exe", "path": "C:/Spotify.exe"},
            {"name": "Spotify", "kind": "lnk", "path": "C:/Spotify.lnk"},
        ]
        self.assertEqual(
            aronic.find_installed_app("spotify", apps)["kind"], "lnk")
        backend = FakeBackend()
        opened, ran = [], []

        def opener(path):
            opened.append(path)
            backend.windows.append(win(1, "Spotify", "Spotify.exe"))

        result = aronic.perform_action(
            "open_app", {"app": "spotify"}, apps=apps, opener=opener,
            runner=ran.append, sleeper=lambda s: None,
            window_backend=backend)
        self.assertTrue(result["ok"] and result["verified"])
        self.assertEqual(opened, ["C:/Spotify.lnk"])
        self.assertEqual(ran, [])  # builtin bypass nahi hua
        self.assertEqual(result["launch_attempts"][0]["method"],
                         "shortcut-opener")

    def test_window_missing_retries_next_candidate(self):
        apps = [
            {"name": "CapCut", "kind": "exe", "path": "C:/CapCut.exe"},
            {"name": "CapCut Studio", "kind": "lnk",
             "path": "C:/CapCut Studio.lnk"},
        ]
        backend = FakeBackend()
        opened = []

        def opener(path):
            opened.append(path)  # shortcut spawn, window nahi ayi

        def runner(cmd):
            backend.windows.append(win(2, "CapCut", "CapCut.exe"))

        result = aronic.perform_action(
            "open_app", {"app": "capcut"}, apps=apps, opener=opener,
            runner=runner, sleeper=lambda s: None,
            window_backend=backend)
        self.assertTrue(result["ok"] and result["verified"])
        self.assertEqual(result["app"], "CapCut")
        self.assertEqual(len(result["launch_attempts"]), 2)
        self.assertIn("window confirm nahi",
                      result["launch_attempts"][0]["error"])
        self.assertEqual(opened, ["C:/CapCut Studio.lnk"])

    def test_spawn_exception_exact_error_then_fallback(self):
        apps = [
            {"name": "CapCut", "kind": "exe", "path": "C:/missing.exe"},
            {"name": "CapCut Studio", "kind": "lnk",
             "path": "C:/CapCut Studio.lnk"},
        ]
        backend = FakeBackend()

        def runner(cmd):
            backend.windows.append(win(3, "CapCut", "CapCut.exe"))

        def opener(path):
            raise OSError("spawn band hai")

        result = aronic.perform_action(
            "open_app", {"app": "capcut"}, apps=apps, opener=opener,
            runner=runner, sleeper=lambda s: None,
            window_backend=backend)
        self.assertTrue(result["verified"])
        self.assertIn("OSError: spawn band hai",
                      result["launch_attempts"][0]["error"])

    def test_detached_spawn_cwd_devnull_and_windows_flags(self):
        calls = []

        def fake_popen(argv, **kwargs):
            calls.append((argv, kwargs))
            return object()

        with mock.patch.object(aronic.platform, "system",
                               return_value="Windows"), \
                mock.patch.object(subprocess, "Popen", fake_popen):
            aronic._spawn_detached(["C:/Apps/App.exe"], cwd=str(ROOT))
        argv, kwargs = calls[0]
        self.assertEqual(argv, ["C:/Apps/App.exe"])
        self.assertEqual(kwargs["cwd"], str(ROOT))
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        self.assertTrue(kwargs["close_fds"])
        self.assertTrue(kwargs["creationflags"] & 0x200)
        self.assertTrue(kwargs["creationflags"] & 0x8)

    def test_unverified_installed_site_falls_back_to_browser(self):
        apps = [{"name": "Facebook", "kind": "exe",
                 "path": "C:/Facebook.exe"}]
        backend = FakeBackend()
        ran = []

        def runner(cmd):
            ran.append(cmd)
            if any("facebook.com" in str(x) for x in cmd):
                backend.windows.append(
                    win(4, "Facebook - Chrome", "chrome.exe"))

        result = aronic.perform_action(
            "open_site", {"site": "facebook"}, apps=apps,
            opener=lambda url: None, runner=runner,
            sleeper=lambda s: None, profiles=[],
            window_backend=backend)
        self.assertTrue(result["ok"] and result["fallback"])
        self.assertTrue(result["verified"])
        self.assertGreaterEqual(len(result["launch_attempts"]), 2)
        self.assertIn("browser mein khol diya", result["message"])

    def test_whatsapp_unverified_desktop_falls_back_to_web(self):
        apps = [{"name": "WhatsApp", "kind": "lnk",
                 "path": "C:/WhatsApp.lnk"}]
        backend = FakeBackend()
        ran = []

        def runner(cmd):
            ran.append(cmd)
            if any("web.whatsapp.com" in str(x) for x in cmd):
                backend.windows.append(
                    win(5, "WhatsApp Web - Chrome", "chrome.exe"))

        result = aronic.perform_action(
            "whatsapp_open", {}, apps=apps, opener=lambda path: None,
            runner=runner, sleeper=lambda s: None, profiles=[],
            window_backend=backend)
        self.assertTrue(result["ok"] and result["fallback"])
        self.assertEqual(result["url"], "https://web.whatsapp.com/")
        self.assertGreaterEqual(len(result["launch_attempts"]), 2)

    def test_chrome_spawn_failure_uses_installed_shortcut(self):
        apps = [{"name": "Google Chrome", "kind": "lnk",
                 "path": "C:/Chrome.lnk"}]
        backend = FakeBackend()

        def runner(cmd):
            raise OSError("chrome exe nahi chala")

        def opener(target):
            if str(target).endswith(".lnk"):
                backend.windows.append(
                    win(6, "Google Chrome", "chrome.exe"))

        result = aronic.perform_action(
            "open_app", {"app": "chrome"}, apps=apps, opener=opener,
            runner=runner, sleeper=lambda s: None, profiles=[],
            window_backend=backend)
        self.assertTrue(result["ok"] and result["verified"])
        methods = [a["method"] for a in result["launch_attempts"]]
        self.assertIn("shortcut-opener", methods)
        self.assertTrue(any("chrome exe nahi chala" in a["error"]
                            for a in result["launch_attempts"]))

    def test_no_fake_ack_before_verified_open(self):
        start = HTML.index("async function executePcCommand")
        segment = HTML[start:start + 2500]
        self.assertIn("const isOpenAction", segment)
        self.assertIn("if(!isOpenAction) acknowledgeCommand", segment)
        self.assertIn('if(!isOpenAction) narrateStep("Kar raha hoon…")',
                      HTML)
        self.assertIn("launch verify ho raha hai", segment)
        self.assertIn("result.launch_attempts", HTML)
        self.assertIn("attempts:", HTML)


if __name__ == "__main__":
    unittest.main()
