"""Integration tests: core endpoints helpers + dashboard panel.

These exercise aronic.core_plan / aronic.core_status (plan preview
executes nothing) and check the dashboard exposes the core panel.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import aronic  # noqa: E402


class CorePlanPreviewTests(unittest.TestCase):
    def test_chrome_youtube_compound_plan(self):
        result = aronic.core_plan(
            "Chrome kholo aur YouTube par motivational videos search karo")
        self.assertTrue(result["ok"])
        self.assertFalse(result["executed"])
        steps = result["plan"]["steps"]
        self.assertGreaterEqual(len(steps), 2)
        tools = [s["tool"] for s in steps]
        self.assertIn("youtube", tools)

    def test_whatsapp_send_needs_confirmation(self):
        result = aronic.core_plan(
            "WhatsApp kholo aur Ali ko message bhejo ke main 10 minute "
            "mein aa raha hoon")
        self.assertTrue(result["plan"]["needs_confirmation"])
        gated = [s for s in result["plan"]["steps"]
                 if s["requires_confirmation"]]
        self.assertTrue(gated)

    def test_empty_command_rejected(self):
        with self.assertRaises(ValueError):
            aronic.core_plan("   ")

    def test_emergency_stop_plan(self):
        result = aronic.core_plan("Aronic Stop")
        actions = [s["action"] for s in result["plan"]["steps"]]
        self.assertIn("emergency_stop", actions)


class CoreStatusTests(unittest.TestCase):
    def test_status_reports_adapters_and_gates(self):
        status = aronic.core_status()
        self.assertTrue(status["ok"])
        for key in ("desktop", "browser", "youtube", "whatsapp",
                    "services"):
            self.assertIn(key, status["adapters"])
        self.assertIn("whatsapp_send", status["permission_gates"])
        self.assertIn("file_delete", status["permission_gates"])
        # WhatsApp/services must be honest about needing login.
        self.assertEqual(status["adapters"]["whatsapp"]["status"],
                         "needs_login")
        self.assertEqual(status["adapters"]["services"]["status"],
                         "needs_login")


class DashboardPanelTests(unittest.TestCase):
    def test_core_panel_present(self):
        with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
            html = f.read()
        for marker in ('id="corePanel"', 'id="coreStatus"',
                       'id="corePlanInput"', 'id="corePlanBtn"',
                       'id="coreHistory"', "/api/core/status",
                       "/api/core/plan", "Aronic Stop"):
            self.assertIn(marker, html)

    def test_single_script_block_kept(self):
        import re
        with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertEqual(len(re.findall(r"<script>(.*?)</script>",
                                        html, re.S)), 1)


if __name__ == "__main__":
    unittest.main()
