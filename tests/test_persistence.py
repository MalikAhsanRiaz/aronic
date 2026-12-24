"""Settings/API key/model persistence (build 2026-12-24-agent29).

Restart simulation: naya store/registry wohi profile folder se
parhta hai — key, model aur settings wapis milne chahiyein.
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

import aronic
from aronic_core.credentials import CredentialStore, app_data_dir
from aronic_core.providers import ProviderRegistry

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text(encoding="utf-8")


class VaultRestartTests(unittest.TestCase):
    def test_key_survives_restart_without_keyring(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = CredentialStore(keyring_module=None, environ={},
                                    vault_dir=tmp)
            first.set("gemini_api_keys", "key-one,key-two")
            # Restart: bilkul naya store, wohi profile folder
            second = CredentialStore(keyring_module=None, environ={},
                                     vault_dir=tmp)
            self.assertEqual(second.get("gemini_api_keys"),
                             "key-one,key-two")
            self.assertEqual(second.storage_backend(), "encrypted_vault")
            # Disk par plaintext nahi
            raw = Path(tmp, "credentials.vault.json").read_text()
            self.assertNotIn("key-one", raw)

    def test_delete_and_explicit_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = CredentialStore(keyring_module=None, environ={},
                                    vault_dir=tmp)
            store.set("cloud_api_key", "sk-test")
            store.delete("cloud_api_key")
            again = CredentialStore(keyring_module=None, environ={},
                                    vault_dir=tmp)
            self.assertIsNone(again.get("cloud_api_key"))

    def test_broken_keyring_falls_back_to_vault(self):
        class Broken:
            def get_password(self, s, n): raise RuntimeError("no")
            def set_password(self, s, n, v): raise RuntimeError("no")
            def delete_password(self, s, n): raise RuntimeError("no")
        with tempfile.TemporaryDirectory() as tmp:
            store = CredentialStore(keyring_module=Broken(), environ={},
                                    vault_dir=tmp)
            store.set("gemini_api_keys", "k")
            self.assertEqual(store.get("gemini_api_keys"), "k")

    def test_app_data_dir_stable_profile(self):
        old = os.environ.get("ARONIC_DATA_DIR")
        os.environ["ARONIC_DATA_DIR"] = "/tmp/aronic-profile"
        try:
            self.assertEqual(app_data_dir(), "/tmp/aronic-profile")
        finally:
            if old is None:
                os.environ.pop("ARONIC_DATA_DIR", None)
            else:
                os.environ["ARONIC_DATA_DIR"] = old


class SettingsRestartTests(unittest.TestCase):
    def test_settings_roundtrip_new_process_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.json")
            aronic.save_settings_backup({
                "aronic-newui-settings": json.dumps(
                    {"brain": "gemini", "ollamaModel": "qwen3:8b",
                     "voice": "ur-PK-UzmaNeural"}),
                "aronic-mood": "happy",
                "aronic-layout-settings": '{"preset":"focus"}',
                "aronic-gemini-key": "secret-never-plain",
            }, path=path)
            loaded = aronic.load_settings_backup(path)
            saved = json.loads(loaded["aronic-newui-settings"])
            self.assertEqual(saved["ollamaModel"], "qwen3:8b")
            self.assertEqual(loaded["aronic-mood"], "happy")
            self.assertNotIn("aronic-gemini-key", loaded)
            self.assertNotIn("secret-never-plain",
                             Path(path).read_text())

    def test_provider_model_and_cloud_key_survive(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = CredentialStore(keyring_module=None, environ={},
                                    vault_dir=tmp)
            store.set("cloud_api_key", "sk-saved")
            reg = ProviderRegistry(
                {"mode": "cloud", "model": "gpt-x"},
                environ={}, credential_store=store)
            self.assertEqual(reg.config["model"], "gpt-x")
            self.assertTrue(reg.public_config()["cloud_key_configured"])
            self.assertEqual(reg.cloud_key(), "sk-saved")


class UiPersistenceTests(unittest.TestCase):
    def test_restore_applies_to_settings_object(self):
        self.assertIn("Object.assign(settings, saved)", HTML)
        self.assertIn("BACKUP_KEYS", HTML)
        self.assertIn("aronic-layout-settings", HTML)
        # Restore views banne se pehle
        self.assertLess(HTML.index("await restoreSettingsBackup()"),
                        HTML.index("buildViews();\n  initWaveform();"))

    def test_masked_saved_and_cloud_field(self):
        self.assertIn("Save hai ••••", HTML)
        self.assertIn("set_cloud_key", HTML)
        self.assertIn("persistence_status", HTML)
        self.assertIn("2026-12-24-agent29", HTML)

    def test_clean_old_keeps_settings(self):
        bat = (ROOT / "CLEAN-OLD.bat").read_text(encoding="utf-8",
                                                 errors="ignore")
        self.assertIn("credentials.vault", bat)
        self.assertNotIn('rmdir /s /q "%APPDATA%\\ARONIC AI"', bat)


if __name__ == "__main__":
    unittest.main()
