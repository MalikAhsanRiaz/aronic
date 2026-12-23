import pathlib
import tempfile
import unittest

from aronic_core.nextgen import (ConversationStore, NotificationStore,
                                 system_metrics)

HTML = (pathlib.Path(__file__).resolve().parents[1] / "index.html").read_text(
    encoding="utf-8")


class ConversationTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = ConversationStore(
            str(pathlib.Path(self.dir.name) / "conv.json"))

    def tearDown(self):
        self.dir.cleanup()

    def test_full_lifecycle(self):
        c = self.store.create()
        self.store.append(c["id"], "user", "Salam Aronic")
        self.store.append(c["id"], "assistant", "Walaikum assalam Malik")
        got = self.store.get(c["id"])
        self.assertEqual(len(got["messages"]), 2)
        self.assertEqual(got["title"], "Salam Aronic")
        self.store.rename(c["id"], "Pehli baat")
        self.store.set_flag(c["id"], "pinned", True)
        self.assertEqual(self.store.list("pehli")[0]["id"], c["id"])
        self.store.set_flag(c["id"], "archived", True)
        self.assertEqual(self.store.list(), [])
        self.assertEqual(len(self.store.list(include_archived=True)), 1)
        exp = self.store.export(c["id"])
        self.assertIn("Walaikum assalam", exp["markdown"])
        self.store.delete(c["id"])
        with self.assertRaises(KeyError):
            self.store.get(c["id"])

    def test_secret_redacted_and_validation(self):
        c = self.store.create("api_key=abc123secret")
        self.assertNotIn("abc123secret", c["title"])
        self.store.append(c["id"], "user", "password: hunter2secret")
        self.assertNotIn("hunter2secret",
                         self.store.get(c["id"])["messages"][0]["text"])
        with self.assertRaises(ValueError):
            self.store.append(c["id"], "system", "x")
        with self.assertRaises(ValueError):
            self.store.append(c["id"], "user", "  ")

    def test_persistence(self):
        c = self.store.create("Yaad")
        again = ConversationStore(self.store.path)
        self.assertEqual(again.list()[0]["id"], c["id"])


class NotificationTests(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as d:
            store = NotificationStore(str(pathlib.Path(d) / "n.json"))
            store.add("success", "Kaam ho gaya token=zzzsecret")
            store.add("bogus", "Doosri")
            listed = store.list()
            self.assertEqual(listed["unread"], 2)
            self.assertNotIn("zzzsecret", listed["items"][1]["text"])
            self.assertEqual(listed["items"][0]["kind"], "info")
            store.mark_read()
            self.assertEqual(store.list()["unread"], 0)
            store.clear()
            self.assertEqual(store.list()["items"], [])


class MetricsTests(unittest.TestCase):
    def test_real_metrics_shape(self):
        m = system_metrics(".")
        self.assertIn("uptime_seconds", m)
        self.assertIsNotNone(m["disk"])
        self.assertGreater(m["disk"]["total_gb"], 0)
        # CPU ya asal number ya None+note — fake kabhi nahi
        if m["cpu_percent"] is None:
            self.assertTrue(any("psutil" in n for n in m["notes"]))


class NextGenUiTests(unittest.TestCase):
    def test_palette_and_tokens(self):
        for token in ("#08090D", "#101116", "#15161D", "#E53945",
                      "#FF5964"):
            self.assertIn(token, HTML)

    def test_display_aronic_only_and_logo(self):
        self.assertIn('class="logo" aria-label="Aronic">Aron<span>ic</span>',
                      HTML)
        self.assertIn('class="holo-title">Aron<span>ic</span>', HTML)
        self.assertIn('id="core"', HTML)  # purana living-core logo

    def test_shell_controls_exist(self):
        for marker in ('id="ngPalette"', 'id="ngDrawer"', 'id="ngBell"',
                       'id="ngStopBtn"', 'id="ngConvSelect"',
                       'id="ngAttach"', 'id="ngToolSelect"',
                       'id="ngWave"', 'id="ngOpStates"',
                       'id="ngHealth"', 'id="ngSearchBtn"',
                       "ng-collapsed", "Ctrl"):
            self.assertIn(marker, HTML)

    def test_no_innerhtml(self):
        self.assertNotIn("innerHTML", HTML)

    def test_responsive_and_reduced_motion(self):
        self.assertIn("prefers-reduced-motion", HTML)
        self.assertIn("max-width:520px", HTML)
        self.assertIn("max-width:1400px", HTML)


if __name__ == "__main__":
    unittest.main()
