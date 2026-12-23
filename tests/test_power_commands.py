"""Shutdown/restart parser + mock subprocess (agent19)."""
import pathlib, unittest
from unittest.mock import patch
import aronic
HTML = (pathlib.Path(__file__).resolve().parent.parent / "index.html").read_text(encoding="utf-8")
class PowerTests(unittest.TestCase):
    def test_parser_variants_present(self):
        for s in ("(band|off) (karo|kar do|kr do)", "shutdown cancel",
                  "power: \"cancel_shutdown\"", "power: \"restart\""):
            self.assertIn(s, HTML)
    def test_bare_band_karo_is_stop_not_shutdown(self):
        self.assertIn("band karo|awaz band karo", HTML)
    def test_windows_commands_mocked(self):
        for action, flag in (("shutdown", "/s"), ("restart", "/r")):
            ran = []
            with patch.object(aronic.platform, "system", return_value="Windows"):
                r = aronic.perform_power(action, confirm=True,
                    runner=lambda c: ran.append(c) or type("R", (), {"returncode": 0})())
            self.assertTrue(r["ok"]); self.assertEqual(ran[0][:2], ["shutdown", flag])
    def test_no_confirm_no_run(self):
        ran = []
        with self.assertRaises(ValueError):
            aronic.perform_power("shutdown", confirm=False, runner=ran.append)
        self.assertEqual(ran, [])
if __name__ == "__main__":
    unittest.main()
