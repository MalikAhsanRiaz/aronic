"""Vision / Operator / Marketplace tests (mock OCR/HTTP/executor)."""
import base64
import json
import tempfile
import unittest
from pathlib import Path

from aronic_core.beta import (ComputerOperator, LocalMarketplace,
                              VisionService, validate_manifest)
from aronic_core.plugin_loader import PluginManager
from aronic_core.ultimate import ApprovalManager

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=")


def make_plugin(folder, name="demo_plugin", version="1.0.0", perms=None):
    folder.mkdir(parents=True)
    (folder / "plugin.json").write_text(json.dumps({
        "name": name, "developer": "Tester", "version": version,
        "api_version": 1, "entry": "plugin.py",
        "description": "demo <script>alert(1)</script>",
        "actions": ["greet", "health"], "permissions": perms or [],
        "config_schema": {}, "install": "approve karo"}))
    (folder / "plugin.py").write_text(
        "class Plugin:\n"
        " def greet(self, name=''):\n"
        "  return {'message': 'salaam ' + (name or 'Malik')}\n"
        " def health(self):\n"
        "  return {'status': 'ok'}\n")


class VisionTests(unittest.TestCase):
    def test_ocr_explain_errors_buttons(self):
        vis = VisionService(ocr_engine=lambda p: "Settings\nError: file not found\nSave\nCancel")
        out = vis.analyze(PNG, "error kya hai?")
        self.assertTrue(out["ok"])
        self.assertIn("file not found", out["summary"])
        self.assertIn("Save", out["buttons"])
        self.assertEqual(out["engine"], "ocr")

    def test_bad_image_and_region_rejected(self):
        vis = VisionService(ocr_engine=lambda p: "")
        with self.assertRaises(ValueError):
            vis.analyze(b"not an image")
        with self.assertRaises(ValueError):
            vis.analyze(PNG, region={"x": 0.9, "y": 0, "w": 0.5, "h": 0.5})

    def test_camera_and_screen_need_consent(self):
        vis = VisionService(ocr_engine=lambda p: "")
        with self.assertRaises(PermissionError):
            vis.camera_start(False)
        self.assertTrue(vis.camera_start(True)["camera_active"])
        self.assertFalse(vis.camera_stop()["camera_active"])
        with self.assertRaises(PermissionError):
            vis.capture_screen(False)

    def test_local_vision_model_preferred(self):
        def http(method, url, timeout=5, json=None):
            if url.endswith("/api/tags"):
                return 200, {"models": [{"name": "llava:latest"}]}
            self.assertEqual(json["model"], "llava:latest")
            return 200, {"response": "Ye Settings screen hai."}
        vis = VisionService(ocr_engine=lambda p: "Settings", http=http)
        out = vis.analyze(PNG)
        self.assertEqual(out["engine"], "local:llava:latest")
        self.assertIn("Settings screen", out["answer"])

    def test_cloud_vision_needs_consent_and_cloud_mode(self):
        calls = []
        vis = VisionService(ocr_engine=lambda p: "x",
                            cloud_vision=lambda raw, q: calls.append(1) or "cloud",
                            provider_mode="local")
        out = vis.analyze(PNG, cloud_consent=True)
        self.assertEqual(calls, [])
        self.assertIn("Cloud mode", out["note"])
        vis.provider_mode = "cloud"
        out = vis.analyze(PNG, cloud_consent=False)
        self.assertEqual(calls, [])
        out = vis.analyze(PNG, cloud_consent=True)
        self.assertEqual(out["engine"], "cloud")


class OperatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "Downloads"
        root.mkdir()
        self.root = root
        self.calls = []
        self.approvals = ApprovalManager()
        self.op = ComputerOperator(
            state_dir=Path(self.tmp.name) / "state", roots=[root],
            executor=lambda a, args: self.calls.append((a, args)) or {"ok": True},
            approvals=self.approvals)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sensitive_needs_approved_token_bound_args(self):
        plan = self.op.preview("file_create",
                               {"path": "note.txt", "text": "salaam"})
        token = plan["plan"]["approval"]["token"]
        with self.assertRaises(PermissionError):
            self.op.execute("file_create",
                            {"path": "note.txt", "text": "salaam"},
                            approval_token=token)  # abhi approve nahi
        self.approvals.approve(token)
        with self.assertRaises(PermissionError):
            self.op.execute("file_create",
                            {"path": "other.txt", "text": "salaam"},
                            approval_token=token)  # args badal gaye
        out = self.op.execute("file_create",
                              {"path": "note.txt", "text": "salaam"},
                              approval_token=token)
        self.assertTrue(out["ok"])
        self.assertEqual((self.root / "note.txt").read_text(), "salaam")

    def test_path_escape_and_blocked_and_delete_recycles(self):
        with self.assertRaises(PermissionError):
            self.op.execute("file_create",
                            {"path": "../evil.txt", "text": "x"},
                            approved=True)
        with self.assertRaises(PermissionError):
            self.op.preview("admin_command", {})
        target = self.root / "old.txt"
        target.write_text("old")
        out = self.op.execute("file_delete", {"path": "old.txt"},
                              approved=True)
        self.assertFalse(target.exists())
        self.assertTrue(Path(out["result"]["recycled"]).exists())

    def test_stop_disable_and_app_action(self):
        self.op.execute("open_app", {"app": "notepad"})
        self.assertEqual(self.calls[0][0], "open_app")
        self.op.stop()
        with self.assertRaises(PermissionError):
            self.op.execute("open_app", {"app": "notepad"})
        self.op.reset_stop()
        self.op.set_enabled(False)
        with self.assertRaises(PermissionError):
            self.op.preview("open_app", {"app": "notepad"})


class MarketplaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.catalog = base / "marketplace"
        self.plugins = base / "plugins"
        self.plugins.mkdir()
        make_plugin(self.catalog / "demo_plugin")
        self.approvals = ApprovalManager()
        self.market = LocalMarketplace(
            PluginManager(self.plugins), self.catalog, self.approvals)

    def tearDown(self):
        self.tmp.cleanup()

    def test_manifest_validation(self):
        with self.assertRaises(ValueError):
            validate_manifest({"name": "Bad Name", "version": "1",
                               "api_version": 1, "actions": ["x"]})
        with self.assertRaises(ValueError):
            validate_manifest({"name": "ok_plugin", "version": "1.0.0",
                               "api_version": 1, "actions": ["x"],
                               "permissions": ["root.access"]})

    def test_install_approve_invoke_uninstall(self):
        listing = self.market.list()
        self.assertFalse(listing["hosted"])
        self.assertFalse(listing["items"][0]["installed"])
        with self.assertRaises(PermissionError):
            self.market.install("demo_plugin")
        prev = self.market.preview_install("demo_plugin")
        token = prev["approval"]["token"]
        self.approvals.approve(token)
        out = self.market.install("demo_plugin", approval_token=token)
        self.assertTrue(out["ok"])
        result = self.market.invoke("demo_plugin", "greet",
                                    {"name": "Malik"})
        self.assertIn("Malik", result["result"]["message"])
        self.market.set_enabled("demo_plugin", False)
        with self.assertRaises(PermissionError):
            self.market.invoke("demo_plugin", "greet")
        self.market.set_enabled("demo_plugin", True)
        with self.assertRaises(PermissionError):
            self.market.uninstall("demo_plugin")
        self.assertTrue(self.market.uninstall(
            "demo_plugin", confirm=True)["ok"])

    def test_update_available_and_permission_gate(self):
        prev = self.market.preview_install("demo_plugin")
        self.approvals.approve(prev["approval"]["token"])
        self.market.install("demo_plugin",
                            approval_token=prev["approval"]["token"])
        # catalog mein naya version + permission
        make_plugin(self.catalog / "demo2", name="demo2")
        manifest_path = self.catalog / "demo_plugin" / "plugin.json"
        data = json.loads(manifest_path.read_text())
        data["version"] = "1.1.0"
        data["permissions"] = ["files.read"]
        manifest_path.write_text(json.dumps(data))
        item = [i for i in self.market.list()["items"]
                if i["name"] == "demo_plugin"][0]
        self.assertTrue(item["update_available"])
        prev = self.market.preview_install("demo_plugin")
        self.approvals.approve(prev["approval"]["token"])
        out = self.market.install("demo_plugin",
                                  approval_token=prev["approval"]["token"])
        self.assertTrue(out["updated"])
        with self.assertRaises(PermissionError):
            self.market.invoke("demo_plugin", "greet")
        self.assertTrue(self.market.invoke(
            "demo_plugin", "greet", approved=True)["ok"])


class DashboardTests(unittest.TestCase):
    def test_panels_safe_dom_no_innerhtml(self):
        html = (Path(__file__).parent.parent / "index.html").read_text(
            encoding="utf-8")
        for marker in ("betaPanel", "visionAnalyzeBtn", "cameraIndicator",
                       "operatorPreviewBtn", "marketGrid",
                       "/api/beta/vision", "/api/beta/operator",
                       "/api/beta/marketplace"):
            self.assertIn(marker, html)
        self.assertNotIn("innerHTML", html)


if __name__ == "__main__":
    unittest.main()
