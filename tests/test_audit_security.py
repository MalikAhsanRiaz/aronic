import unittest
from aronic_core.providers import ProviderRegistry
from aronic_core.permissions import PermissionManager
from aronic_core.models import Status

class AuditSecurityTests(unittest.TestCase):
    def test_ollama_url_spoof_rejected(self):
        r = ProviderRegistry()
        for bad in ("http://127.0.0.1.evil.example", "http://127.0.0.1@evil.example",
                    "http://localhost.evil.example"):
            with self.assertRaises(ValueError):
                r.switch(ollama_url=bad)
        self.assertEqual(r.config["ollama_url"], "http://127.0.0.1:11434")
    def test_persisted_config_validated_and_clamped(self):
        r = ProviderRegistry(config={"cloud_url": "http://evil.example",
                                     "timeout": 99999, "retries": 99})
        self.assertTrue(r.config["cloud_url"].startswith("https://"))
        self.assertLessEqual(r.config["timeout"], 300)
        self.assertLessEqual(r.config["retries"], 5)
    def test_switch_atomic_on_error(self):
        r = ProviderRegistry()
        with self.assertRaises(ValueError):
            r.switch(mode="cloud", ollama_url="http://evil.example")
        self.assertEqual(r.config["mode"], "local")
    def test_permission_normalization(self):
        pm = PermissionManager()
        for a in ("Email_Send", " email_send ", "shell", "shutdown"):
            self.assertEqual(pm.check(a).status, Status.NEEDS_CONFIRMATION, a)
if __name__ == "__main__":
    unittest.main()

class TrustTierTests(unittest.TestCase):
    def test_tiers_and_dry_run(self):
        from aronic_core.permissions import PermissionManager, action_tier
        self.assertEqual(action_tier("file_search"), "read-only")
        self.assertEqual(action_tier("shell"), "admin")
        pm = PermissionManager(trust_tier="read-only")
        self.assertEqual(pm.check("file_delete").status, Status.NEEDS_CONFIRMATION)
        self.assertEqual(pm.check("file_delete", dry_run=True).status, Status.OK)
        self.assertEqual(pm.check("file_search").status, Status.OK)
