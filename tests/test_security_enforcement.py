"""Security enforcement regression tests (audit slice).

Har test ek asal bypass band karta hai jo pehle chalta tha:
separator/camelCase action naam, ghalat trust-tier naam, na-maloom
action, private/metadata cloud URL, plugin manifest env/action
validation, nested secret config, browser_open LAN shaklen.
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aronic_core.models import Status
from aronic_core.permissions import PermissionManager, action_tier
from aronic_core.plugin_loader import PluginManager
from aronic_core.providers import ProviderRegistry

ROOT = Path(__file__).resolve().parent.parent


class PermissionBypassTests(unittest.TestCase):
    def test_separator_and_camel_variants_gated(self):
        pm = PermissionManager()
        for a in ("email.send", "email/send", "EmailSend", "file__delete",
                  "file delete", "shell.command", "SHUTDOWN", " shut-down "):
            self.assertEqual(pm.check(a).status,
                             Status.NEEDS_CONFIRMATION, a)

    def test_alias_verbs_gated(self):
        pm = PermissionManager()
        for a in ("delete", "exec", "run_command", "send_email",
                  "send_whatsapp", "file_overwrite", "plugin_install",
                  "backup_restore", "whatsapp_call"):
            self.assertEqual(pm.check(a).status,
                             Status.NEEDS_CONFIRMATION, a)

    def test_unknown_action_not_workspace(self):
        self.assertEqual(action_tier("koi_naya_kaam"), "power-user")
        pm = PermissionManager()
        self.assertEqual(pm.check("koi_naya_kaam").status,
                         Status.NEEDS_CONFIRMATION)
        self.assertTrue(pm.check("koi_naya_kaam", confirmed=True).ok)
        pm.grant("koi_naya_kaam")
        self.assertTrue(pm.check("koi_naya_kaam").ok)

    def test_known_safe_actions_still_allowed(self):
        pm = PermissionManager()
        for a in ("open_app", "file_search", "chat", "browser_search"):
            self.assertTrue(pm.check(a).ok, a)

    def test_trust_tier_name_normalized_and_fail_closed(self):
        self.assertEqual(
            PermissionManager(trust_tier="read_only").trust_tier, "read-only")
        self.assertEqual(
            PermissionManager(trust_tier="READ-ONLY").trust_tier, "read-only")
        # Ghalat naam par zyada ijazat (workspace) nahi milti.
        self.assertEqual(
            PermissionManager(trust_tier="bogus").trust_tier, "read-only")
        pm = PermissionManager(trust_tier="read_only")
        self.assertEqual(pm.check("file_create").status,
                         Status.NEEDS_CONFIRMATION)
        self.assertTrue(pm.check("file_search").ok)

    def test_deny_beats_confirmation_and_grant(self):
        pm = PermissionManager(trust_tier="admin")
        pm.deny("shell")
        self.assertEqual(pm.check("shell", confirmed=True).status,
                         Status.DENIED)
        self.assertEqual(pm.check("exec", confirmed=True).status,
                         Status.DENIED)


class ProviderUrlTests(unittest.TestCase):
    def test_cloud_private_and_metadata_blocked(self):
        r = ProviderRegistry()
        for bad in ("https://169.254.169.254/latest",
                    "https://10.0.0.5/v1", "https://192.168.1.1/v1",
                    "https://localhost/v1", "https://foo.localhost/v1",
                    "https://2130706433/v1", "https://0x7f000001/v1",
                    "https://[::ffff:127.0.0.1]/v1",
                    "https://api.example.com/v1?x=1",
                    "https://api.example.com/v1#frag",
                    "https://user:pass@api.example.com/v1"):
            with self.assertRaises(ValueError, msg=bad):
                r.switch(cloud_url=bad)
        self.assertEqual(r.config["cloud_url"],
                         "https://api.openai.com/v1")

    def test_cloud_public_https_still_ok(self):
        r = ProviderRegistry()
        r.switch(cloud_url="https://api.example.com/v1")
        self.assertEqual(r.config["cloud_url"],
                         "https://api.example.com/v1")

    def test_ollama_query_and_traversal_blocked(self):
        r = ProviderRegistry()
        for bad in ("http://127.0.0.1:11434/../admin",
                    "http://127.0.0.1:11434?x=1",
                    "http://127.0.0.1.evil.example:11434"):
            with self.assertRaises(ValueError, msg=bad):
                r.switch(ollama_url=bad)

    def test_persisted_private_cloud_url_dropped(self):
        r = ProviderRegistry(config={"cloud_url": "https://10.0.0.5/v1",
                                     "provider": "x" * 500,
                                     "model": "y" * 500})
        self.assertEqual(r.config["cloud_url"],
                         "https://api.openai.com/v1")
        self.assertLessEqual(len(r.config["provider"]), 40)
        self.assertLessEqual(len(r.config["model"]), 80)


def _plugin(root, name, manifest):
    folder = Path(root) / name
    folder.mkdir(parents=True)
    (folder / "plugin.json").write_text(json.dumps(manifest))
    (folder / "plugin.py").write_text(
        "def create_plugin(c=None):\n    return object()\n")
    return folder


BASE = {"version": "1.0.0", "api_version": 1, "entry": "plugin.py",
        "actions": ["health"], "permissions": []}


class PluginManifestTests(unittest.TestCase):
    def _mgr(self, name, manifest):
        tmp = tempfile.mkdtemp()
        _plugin(tmp, name, manifest)
        mgr = PluginManager(tmp)
        mgr.discover()
        return mgr

    def test_env_other_service_rejected(self):
        mgr = self._mgr("gmail_plugin", {**BASE, "name": "gmail_plugin",
                        "env": ["ARONIC_CLOUD_API_KEY"]})
        self.assertNotIn("gmail_plugin", mgr.manifests)
        self.assertIn("gmail_plugin", mgr.errors)

    def test_env_own_service_ok(self):
        mgr = self._mgr("gmail_plugin", {**BASE, "name": "gmail_plugin",
                        "env": ["ARONIC_GMAIL_ACCESS_TOKEN"]})
        self.assertIn("gmail_plugin", mgr.manifests)

    def test_private_and_dotted_actions_rejected(self):
        for actions in (["_secret"], ["__class__"], ["a.b"], ["health"] * 2):
            mgr = self._mgr("demo_plugin", {**BASE, "name": "demo_plugin",
                            "actions": actions})
            self.assertNotIn("demo_plugin", mgr.manifests, actions)

    def test_bad_permissions_and_sha_rejected(self):
        mgr = self._mgr("demo_plugin", {**BASE, "name": "demo_plugin",
                        "permissions": "files.read"})
        self.assertNotIn("demo_plugin", mgr.manifests)
        mgr = self._mgr("demo_plugin", {**BASE, "name": "demo_plugin",
                        "sha256": "not-a-hash"})
        self.assertNotIn("demo_plugin", mgr.manifests)

    def test_nested_secret_config_rejected(self):
        mgr = self._mgr("demo_plugin", {**BASE, "name": "demo_plugin"})
        with self.assertRaises(ValueError):
            mgr.set_config("demo_plugin", {"a": {"api_key": "x"}})
        with self.assertRaises(ValueError):
            mgr.set_config("demo_plugin", {"list": [{"token": "x"}]})
        mgr.set_config("demo_plugin", {"prefix": "hi"})  # saaf config ok

    def test_state_symlink_write_refused(self):
        tmp = tempfile.mkdtemp()
        _plugin(tmp, "demo_plugin", {**BASE, "name": "demo_plugin"})
        outside = Path(tempfile.mkdtemp()) / "outside.json"
        outside.write_text("{}")
        try:
            (Path(tmp) / "plugins-state.json").symlink_to(outside)
        except OSError:
            self.skipTest("symlink nahi ban sakta")
        mgr = PluginManager(tmp)
        mgr.discover()
        with self.assertRaises(PermissionError):
            mgr.set_enabled("demo_plugin", False)
        self.assertEqual(outside.read_text(), "{}")

    def test_bundled_plugins_all_valid(self):
        mgr = PluginManager(ROOT / "plugins")
        mgr.discover()
        self.assertEqual(mgr.errors, {})
        self.assertGreaterEqual(len(mgr.manifests), 8)


class BrowserOpenPluginTests(unittest.TestCase):
    def _plugin(self):
        spec = importlib.util.spec_from_file_location(
            "browser_open_plugin", ROOT / "plugins/browser_open/plugin.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    def test_private_forms_blocked(self):
        mod = self._plugin()
        with mock.patch.object(mod.webbrowser, "open") as opened:
            p = mod.create_plugin()
            for url in ("http://169.254.169.254/", "http://2130706433/",
                        "http://0x7f000001/", "http://0177.0.0.1/",
                        "http://[::ffff:127.0.0.1]/", "http://foo.localhost/",
                        "http://100.64.1.1/", "http://[fe80::1]/",
                        "http://10.0.0.1/", "file:///etc/passwd",
                        'https://example.com/" ; calc'):
                self.assertFalse(p.open_url(url)["ok"], url)
            opened.assert_not_called()
            self.assertTrue(p.open_url("https://example.com/")["ok"])
            opened.assert_called_once()


class EnvExampleTests(unittest.TestCase):
    def test_examples_cover_runtime_keys(self):
        import re
        runtime = set()
        for path in list(ROOT.glob("*.py")) + list(
                (ROOT / "aronic_core").glob("*.py")) + list(
                (ROOT / "plugins").glob("*/plugin.py")):
            runtime |= set(re.findall(r"ARONIC_[A-Z_]+",
                                      path.read_text(errors="ignore")))
        # CredentialStore naam se banta hai: gemini_api_keys -> ye env.
        runtime.add("ARONIC_GEMINI_API_KEYS")
        examples = ((ROOT / ".env.example").read_text()
                    + (ROOT / "connectors.example.env").read_text())
        documented = set(re.findall(r"^#?\s*(ARONIC_[A-Z_]+)=",
                                    examples, re.M))
        # Dynamic tukray (ARONIC_ + naam) asal key nahi hain.
        runtime = {k for k in runtime if len(k) > len("ARONIC_")}
        self.assertEqual(runtime - documented, set())


if __name__ == "__main__":
    unittest.main()
