"""Jarvis app/system access (build 2026-12-24-agent29): winaccess
clean-room engine — mock sender/UIA/runner, asal Windows laptop par."""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from aronic_core.winaccess import (BrowserAccess, InputController,
                                   SystemAccess, UIAccess,
                                   parse_access_command, tray_status)

ROOT = os.path.join(os.path.dirname(__file__), "..")


class FakeEl:
    def __init__(self, name, ctype="Button", children=None):
        self.Name = name
        self.ControlTypeName = ctype
        self.children = children or []
        self.invoked = False
        self.value = None

    def GetChildren(self):
        return self.children

    def GetInvokePattern(self):
        el = self

        class P:
            def Invoke(self):
                el.invoked = True
        return P()

    def GetValuePattern(self):
        el = self

        class P:
            def SetValue(self, v):
                el.value = v
        return P()


class TestInput(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.keys = InputController(
            sender=lambda ev: self.sent.append(ev), system="Windows")

    def test_press_and_whitelist(self):
        self.assertTrue(self.keys.press("enter")["ok"])
        self.assertFalse(self.keys.press("rm -rf")["ok"])

    def test_hotkey_media_scroll(self):
        self.assertTrue(self.keys.hotkey("new_tab")["ok"])
        self.assertFalse(self.keys.hotkey("ctrl_alt_del")["ok"])
        self.assertTrue(self.keys.media("next")["ok"])
        self.assertTrue(self.keys.scroll("down", 3)["ok"])
        wheel = [e for ev in self.sent for e in ev if e[0] == "wheel"]
        self.assertTrue(wheel and wheel[0][1] < 0)

    def test_type_unicode_and_abort(self):
        res = self.keys.type_text("Salaam ملک")
        self.assertTrue(res["ok"])
        self.assertEqual(res["typed"], len("Salaam ملک"))
        stopper = InputController(sender=lambda ev: None,
                                  system="Windows",
                                  abort=lambda: True)
        self.assertFalse(stopper.type_text("abc")["ok"])

    def test_non_windows_honest(self):
        keys = InputController(system="Linux")
        self.assertFalse(keys.press("enter")["ok"])

    def test_mouse_corner(self):
        self.assertTrue(self.keys.mouse_in_corner(pos=(0, 0)))
        self.assertFalse(self.keys.mouse_in_corner(pos=(500, 300)))


class TestUIA(unittest.TestCase):
    def setUp(self):
        self.send_btn = FakeEl("Send")
        self.box = FakeEl("Message", "Edit")
        root = FakeEl("WhatsApp", "Window",
                      [FakeEl("Chats", "List"), self.send_btn, self.box])
        self.ui = UIAccess(root=root, system="Windows")

    def test_inspect_click_set(self):
        info = self.ui.inspect()
        self.assertTrue(info["ok"])
        self.assertIn("Send", [e["name"] for e in info["elements"]])
        self.assertTrue(self.ui.click_element("send")["ok"])
        self.assertTrue(self.send_btn.invoked)
        self.assertTrue(self.ui.set_text("Message", "salaam")["ok"])
        self.assertEqual(self.box.value, "salaam")
        self.assertFalse(self.ui.click_element("nahi hai")["ok"])

    def test_no_uia_honest(self):
        self.assertFalse(UIAccess(system="Linux").inspect()["ok"])


class TestSystemBrowserTray(unittest.TestCase):
    def test_pc_info_and_services(self):
        acc = SystemAccess(system="Windows",
                           boot_time=time.time() - 3720)
        info = acc.pc_info()
        self.assertTrue(info["ok"])
        self.assertIn("1 ghantay", info["uptime"])

        class Res:
            stdout = "STATE : 4 RUNNING"
        svc = SystemAccess(runner=lambda cmd: Res(),
                           system="Windows").service_status("Spooler")
        self.assertTrue(svc["ok"])
        self.assertEqual(svc["services"]["Spooler"], "running")
        self.assertFalse(SystemAccess(system="Windows")
                         .service_status("evil")["ok"])
        self.assertFalse(SystemAccess(system="Linux")
                         .service_status()["ok"])

    def test_browser_incognito_and_url_guard(self):
        cmds = []
        browser = BrowserAccess(
            runner=lambda c: cmds.append(c), system="Windows",
            exists=lambda p: "chrome" in p.lower(),
            roots=["C:\\PF"])
        res = browser.open_url("https://youtube.com", incognito=True)
        self.assertTrue(res["ok"])
        self.assertIn("--incognito", cmds[0])
        self.assertFalse(browser.open_url("file:///etc/passwd")["ok"])
        self.assertFalse(browser.open_url("javascript:alert(1)")["ok"])

    def test_tray_honest(self):
        self.assertTrue(tray_status(
            importer=lambda name: object())["available"])

        def boom(name):
            raise ImportError(name)
        self.assertFalse(tray_status(importer=boom)["available"])


class TestCommandsAndWiring(unittest.TestCase):
    def test_parse_roman_urdu(self):
        cases = {
            "gaana pause karo": "media_control",
            "agla gaana": "media_control",
            "naya tab kholo": "hotkey",
            "fullscreen karo": "hotkey",
            "enter dabao": "press_key",
            "scroll neeche": "scroll_access",
            "konsi window saamne hai": "active_window",
            "screen par kya hai": "uia_inspect",
            "send par click karo": "uia_click",
            "pc info batao": "pc_info",
            "services ki halat": "services_status",
            "incognito youtube kholo": "browser_open",
        }
        for text, action in cases.items():
            got = parse_access_command(text)
            self.assertIsNotNone(got, text)
            self.assertEqual(got["action"], action, text)
        self.assertIsNone(parse_access_command("aaj mausam kaisa hai"))

    def test_aronic_wiring(self):
        import aronic
        for action in ("press_key", "hotkey", "media_control",
                       "uia_click", "pc_info", "browser_open"):
            self.assertIn(action, aronic.ALLOWED_ACTIONS)
        res = aronic.perform_action("pc_info", {})
        self.assertTrue(res["ok"])
        res = aronic.perform_action(
            "installed_check", {"app": "vs code"},
            apps=[{"name": "Visual Studio Code", "id": "vscode"}])
        self.assertTrue(res["installed"])
        with open(os.path.join(ROOT, "index.html"),
                  encoding="utf-8") as fh:
            html = fh.read()
        for needle in ("2026-12-24-agent29", "media_control",
                       "uia_click", "pc_info", "Active window"):
            self.assertIn(needle, html)


if __name__ == "__main__":
    unittest.main()
