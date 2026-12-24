"""Ultimate operator (build 2026-12-24-agent22): window/app control,
system power/status, tool registry, multi-step workflow.

Windows mock hai — asal khulna/band hona Malik ke laptop par
confirm hoga.
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import aronic
from aronic_core.operator import (AppController, SystemController,
                                  ToolRegistry, WorkflowExecutor,
                                  plan_workflow)


class FakeBackend:
    def __init__(self):
        self.windows = [
            {"hwnd": 1, "title": "WhatsApp", "pid": 10,
             "process": "WhatsApp.exe", "minimized": False,
             "maximized": False},
            {"hwnd": 2, "title": "YouTube - Chrome", "pid": 11,
             "process": "chrome.exe", "minimized": False,
             "maximized": True},
        ]
        self.foreground = ""
        self.shown = []

    def list_windows(self):
        return [dict(w) for w in self.windows]

    def show(self, hwnd, action):
        self.shown.append((hwnd, action))
        for win in self.windows:
            if win["hwnd"] != hwnd:
                continue
            if action == "minimize":
                win["minimized"] = True
            elif action == "maximize":
                win["maximized"] = True
                win["minimized"] = False
            elif action == "restore":
                win["minimized"] = False
                win["maximized"] = False
            elif action == "close":
                self.windows.remove(win)
            elif action in ("switch", "focus"):
                win["minimized"] = False
                self.foreground = win["title"]
        return True

    def foreground_title(self):
        return self.foreground


class FakeResult:
    def __init__(self, returncode=0, stdout=""):
        self.returncode = returncode
        self.stdout = stdout


class WindowControlTests(unittest.TestCase):
    def setUp(self):
        self.backend = FakeBackend()
        self.apps = AppController(self.backend, sleeper=lambda s: None)

    def test_running_and_is_running(self):
        names = [a["name"] for a in self.apps.running_apps()]
        self.assertIn("WhatsApp.exe", names)
        self.assertTrue(self.apps.is_running("whatsapp"))
        self.assertFalse(self.apps.is_running("vlc"))

    def test_minimize_maximize_restore_switch_verified(self):
        out = self.apps.window_action("whatsapp", "minimize")
        self.assertTrue(out["ok"] and out["verified"])
        out = self.apps.window_action("chrome", "restore")
        self.assertTrue(out["ok"])
        out = self.apps.window_action("whatsapp", "switch")
        self.assertTrue(out["ok"] and out["verified"])

    def test_close_needs_confirm_then_closes(self):
        out = self.apps.window_action("whatsapp", "close")
        self.assertTrue(out["needs_confirm"])
        self.assertTrue(self.apps.is_running("whatsapp"))
        out = self.apps.window_action("whatsapp", "close",
                                      confirmed=True)
        self.assertTrue(out["ok"] and out["verified"])
        self.assertFalse(self.apps.is_running("whatsapp"))

    def test_not_running_reports_honestly(self):
        out = self.apps.window_action("vlc", "minimize")
        self.assertFalse(out["ok"])
        self.assertTrue(out["not_running"])
        self.assertIn("WhatsApp", out["message"])


class SystemControlTests(unittest.TestCase):
    def test_power_confirm_and_commands(self):
        calls = []

        def runner(cmd):
            calls.append(cmd)
            return FakeResult(0)

        system = SystemController(runner=runner, system="Windows")
        out = system.power("shutdown")
        self.assertTrue(out["needs_confirm"])
        self.assertEqual(calls, [])
        out = system.power("shutdown", confirmed=True)
        self.assertTrue(out["ok"])
        self.assertEqual(calls[-1], ["shutdown", "/s", "/f", "/t", "3"])
        system.power("hibernate", confirmed=True)
        self.assertEqual(calls[-1], ["shutdown", "/h"])
        system.power("signout", confirmed=True)
        self.assertEqual(calls[-1], ["shutdown", "/l"])
        system.power("sleep")
        self.assertIn("SetSuspendState", calls[-1][1])
        system.power("lock")
        self.assertIn("LockWorkStation", calls[-1][1])

    def test_power_failure_not_faked(self):
        system = SystemController(
            runner=lambda cmd: FakeResult(1), system="Windows")
        out = system.power("restart", confirmed=True)
        self.assertFalse(out["ok"])

    def test_volume_brightness_validated(self):
        calls = []
        system = SystemController(
            runner=lambda cmd: calls.append(cmd) or FakeResult(0),
            system="Windows")
        self.assertTrue(system.volume(level=150)["ok"])
        self.assertIn("50", calls[-1][-1])  # clamp 100 -> 50 steps
        self.assertTrue(system.brightness(level=70)["ok"])
        self.assertIn("WmiSetBrightness(1,70)", calls[-1][-1])

    def test_status_disk_wifi_bluetooth(self):
        def runner(cmd):
            if cmd[0] == "netsh":
                return FakeResult(0, "    SSID : MalikWiFi\n"
                                     "    State : connected\n")
            return FakeResult(0, "2\n")

        with tempfile.TemporaryDirectory() as tmp:
            system = SystemController(runner=runner,
                                      system="Windows", home=tmp)
            info = system.status()
        self.assertEqual(info["wifi"]["ssid"], "MalikWiFi")
        self.assertTrue(info["bluetooth"]["available"])
        self.assertIn("disk_free_gb", info)

    def test_screenshot_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            system = SystemController(home=tmp)
            grab = lambda path: Path(path).write_bytes(b"png")
            first = system.screenshot(folder=tmp, grabber=grab)
            second = system.screenshot(folder=tmp, grabber=grab)
            self.assertTrue(first["ok"] and second["ok"])
            self.assertNotEqual(first["path"], second["path"])

    def test_organize_dry_run_then_confirmed_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            downloads = home / "Downloads"
            downloads.mkdir()
            (downloads / "photo.jpg").write_bytes(b"x")
            (downloads / "report.pdf").write_bytes(b"x")
            system = SystemController(home=home)
            plan = system.organize_files("Downloads")
            self.assertTrue(plan["dry_run"])
            self.assertEqual(plan["planned"], 2)
            self.assertTrue((downloads / "photo.jpg").exists())
            out = system.organize_files("Downloads", dry_run=False,
                                        confirmed=True)
            self.assertEqual(out["moved"], 2)
            self.assertTrue((downloads / "Images" /
                             "photo.jpg").exists())
            with self.assertRaises(ValueError):
                system.organize_files("/etc", dry_run=False,
                                      confirmed=True)


class WorkflowTests(unittest.TestCase):
    def test_plan_chrome_youtube_search(self):
        steps = plan_workflow(
            "Chrome kholo, YouTube open karo aur Python AI "
            "tutorial search karo")
        tools = [s["tool"] for s in steps]
        self.assertEqual(tools[0], "open_app")
        self.assertIn("site_search", tools)
        search = [s for s in steps if s["tool"] == "site_search"][0]
        self.assertIn("python", search["params"]["query"])

    def test_executor_progress_and_failure_stop(self):
        registry = ToolRegistry()
        registry.register("open_app",
                          lambda app: {"ok": True,
                                       "message": app + " khula"})
        registry.register("open_site",
                          lambda site: {"ok": False,
                                        "message": "nahi khula"})
        registry.register("site_search",
                          lambda site, query: {"ok": True})
        progress = []
        out = WorkflowExecutor(registry).run(
            [{"tool": "open_app", "params": {"app": "chrome"}},
             {"tool": "open_site", "params": {"site": "youtube"}},
             {"tool": "site_search",
              "params": {"site": "youtube", "query": "python"}}],
            progress=lambda *a: progress.append(a))
        self.assertFalse(out["ok"])
        self.assertEqual(out["failed_step"], 2)
        self.assertEqual(len(out["steps"]), 2)
        self.assertTrue(progress)
        self.assertEqual(len(registry.history), 2)

    def test_registry_confirm_and_recovery_retry(self):
        attempts = {"n": 0}

        def flaky():
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise RuntimeError("transient")
            return {"ok": True, "message": "ho gaya"}

        registry = ToolRegistry()
        registry.register("flaky", flaky)
        registry.register("danger", flaky, confirm=True)
        self.assertTrue(registry.execute("danger")["needs_confirm"])
        self.assertTrue(registry.execute("flaky")["ok"])
        self.assertEqual(attempts["n"], 2)


class WiringTests(unittest.TestCase):
    def test_perform_action_window_and_running(self):
        backend = FakeBackend()
        out = aronic.perform_action("running_apps",
                                    window_backend=backend)
        self.assertTrue(out["ok"])
        out = aronic.perform_action(
            "window_action",
            {"app": "whatsapp", "window_action": "minimize"},
            window_backend=backend)
        self.assertTrue(out["ok"])
        out = aronic.perform_action(
            "close_app", {"app": "chrome"}, window_backend=backend)
        self.assertTrue(out["needs_confirm"])

    def test_perform_power_hibernate_signout(self):
        calls = []
        out = aronic.perform_power(
            "hibernate", confirm=True,
            runner=lambda cmd: calls.append(cmd) or FakeResult(0))
        self.assertTrue(out["ok"])
        out = aronic.perform_power(
            "signout", confirm=True,
            runner=lambda cmd: calls.append(cmd) or FakeResult(0))
        self.assertTrue(out["ok"])
        with self.assertRaises(ValueError):
            aronic.perform_power("signout", confirm=False)

    def test_ui_commands_and_activity(self):
        html = (Path(__file__).parent.parent /
                "index.html").read_text(encoding="utf-8")
        for marker in ("running_apps", "window_action", "close_app",
                       "organize_files", "workflow",
                       "refreshOperatorActivity",
                       "/api/operator/status",
                       "2026-12-24-agent22"):
            self.assertIn(marker, html)


if __name__ == "__main__":
    unittest.main()
