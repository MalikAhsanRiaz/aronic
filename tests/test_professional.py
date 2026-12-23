"""Professional edition: credentials, sessions, memory, operator, UI."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aronic_core import professional as pro
from aronic_core.context_memory import ContextMemory
from aronic_core.credentials import CredentialStore
from aronic_core.beta import ComputerOperator
from aronic_core.ultimate import ApprovalManager

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text(encoding="utf-8")


class FakeKeyring:
    def __init__(self):
        self.data = {}

    def get_password(self, service, name):
        return self.data.get(name)

    def set_password(self, service, name, value):
        self.data[name] = value

    def delete_password(self, service, name):
        self.data.pop(name, None)


class CredentialTests(unittest.TestCase):
    def test_migration_moves_key_to_keyring_without_exposing(self):
        kr = FakeKeyring()
        store = CredentialStore(keyring_module=kr, environ={})
        report = pro.migrate_secret_settings(
            {"aronic-gemini-key": "k1,k2", "aronic-mode": "Friend"}, store)
        self.assertTrue(report["ok"])
        self.assertEqual(report["migrated"], 1)
        self.assertEqual(kr.data["gemini_api_keys"], "k1,k2")
        self.assertNotIn("k1", json.dumps(report))

    def test_migration_pending_without_keyring_keeps_copy(self):
        store = CredentialStore(keyring_module=None, environ={})
        report = pro.migrate_secret_settings(
            {"aronic-gemini-key": "k1"}, store)
        self.assertFalse(report["ok"])
        self.assertEqual(report["pending"], 1)

    def test_strip_secret_settings(self):
        clean, removed = pro.strip_secret_settings({
            "aronic-gemini-key": "k", "aronic-mode": "Friend",
            "aronic-gemini-key-index": "1"})
        self.assertNotIn("aronic-gemini-key", clean)
        self.assertIn("aronic-mode", clean)
        self.assertIn("aronic-gemini-key-index", clean)
        self.assertEqual(removed, ["aronic-gemini-key"])

    def test_settings_backup_never_stores_key(self):
        import aronic
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.json")
            # Purani plaintext file simulate karo, phir save se saaf ho
            Path(path).write_text(json.dumps({"items": {
                "aronic-gemini-key": "old", "aronic-mode": "Friend"}}))
            saved = aronic.save_settings_backup(
                {"aronic-gemini-key": "new"}, path=path)
            self.assertNotIn("aronic-gemini-key", saved)
            self.assertNotIn("old", Path(path).read_text())
            self.assertNotIn("new", Path(path).read_text())


class SessionTests(unittest.TestCase):
    def test_issue_valid_revoke(self):
        sessions = pro.RemoteSessions(ttl_seconds=3600)
        token = sessions.issue()
        self.assertTrue(sessions.valid(token))
        self.assertFalse(sessions.valid("ghalat"))
        self.assertTrue(sessions.revoke(token))
        self.assertFalse(sessions.valid(token))

    def test_readiness_warns_lan_without_tls(self):
        out = pro.readiness(lan=True, tls=False, keyring_available=True)
        self.assertTrue(any("HTTP" in w for w in out["warnings"]))
        out2 = pro.readiness(lan=True, tls=True, keyring_available=True)
        self.assertEqual(out2["warnings"], [])


class MemoryTests(unittest.TestCase):
    def test_dedup_categories_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            mem = ContextMemory(os.path.join(tmp, "m.json"))
            mem.remember("Malik ko chai pasand hai", category="pasand",
                         importance=5)
            mem.remember("malik ko chai pasand hai", category="food")
            mem.remember("Project ka naam Aronic hai", category="project")
            result = mem.dedup()
            self.assertEqual(result["removed"], 1)
            summary = mem.summarize()
            self.assertEqual(summary["count"], 2)
            self.assertTrue(summary["points"])
            self.assertIn("pasand", mem.categories())

    def test_re_remember_preserves_uses(self):
        with tempfile.TemporaryDirectory() as tmp:
            mem = ContextMemory(os.path.join(tmp, "m.json"))
            mem.remember("Ek ahem baat yaad rakho", category="general")
            mem.search("ahem")
            item = mem.remember("Ek ahem baat yaad rakho",
                                category="general")
            self.assertGreaterEqual(item["uses"], 1)

    def test_conversation_summary_drops_secrets(self):
        out = pro.summarize_conversation([
            {"role": "user", "text": "Kal meeting teen baje hai yaad rakhna"},
            {"role": "user", "text": "mera api_key abcdefghijklmnop hai"},
        ])
        self.assertEqual(out["count"], 1)
        self.assertNotIn("abcdefghijklmnop", json.dumps(out))


class OperatorTests(unittest.TestCase):
    def _operator(self, tmp, executor=None):
        root = Path(tmp) / "Downloads"
        root.mkdir(parents=True, exist_ok=True)
        return ComputerOperator(state_dir=tmp, roots=[root],
                                executor=executor,
                                approvals=ApprovalManager()), root

    def test_file_create_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            op, root = self._operator(tmp)
            plan = op.preview("file_create", {"path": "note.txt",
                                              "text": "salaam"})
            op.approvals.approve(plan["plan"]["approval"]["token"])
            out = op.execute("file_create",
                             {"path": "note.txt", "text": "salaam"},
                             approval_token=plan["plan"]["approval"]["token"])
            self.assertTrue(out["verified"])
            self.assertTrue((root / "note.txt").is_file())

    def test_safe_action_retries_once(self):
        calls = {"n": 0}

        def flaky(action, args):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("transient")
            return {"ok": True}

        with tempfile.TemporaryDirectory() as tmp:
            op, _ = self._operator(tmp, executor=flaky)
            out = op.execute("open_app", {"app": "Chrome"})
            self.assertEqual(out["attempts"], 2)
            self.assertTrue(out["ok"])

    def test_sensitive_action_never_retries(self):
        calls = {"n": 0}

        def failing(action, args):
            calls["n"] += 1
            raise RuntimeError("fail")

        with tempfile.TemporaryDirectory() as tmp:
            op, _ = self._operator(tmp, executor=failing)
            plan = op.preview("whatsapp_message",
                              {"contact": "Ali", "message": "hi"})
            op.approvals.approve(plan["plan"]["approval"]["token"])
            with self.assertRaises(RuntimeError):
                op.execute("whatsapp_message",
                           {"contact": "Ali", "message": "hi"},
                           approval_token=plan["plan"]["approval"]["token"])
            self.assertEqual(calls["n"], 1)

    def test_executor_ok_false_is_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            op, _ = self._operator(
                tmp, executor=lambda a, args: {"ok": False})
            with self.assertRaises(RuntimeError):
                op.execute("open_app", {"app": "Chrome"})


class UiTests(unittest.TestCase):
    def test_professional_nav_and_status(self):
        for marker in ('id="proNav"', 'data-pro-target="chatPanel"',
                       'id="proStatusBtn"', 'id="proHistoryBtn"',
                       "migrateGeminiKeys", "_geminiKeysMemory",
                       "/api/professional", "prefers-reduced-motion"):
            self.assertIn(marker, HTML)
        self.assertNotIn("innerHTML", HTML)

    def test_display_name_aronic_only(self):
        self.assertIn("<title>Aronic", HTML)
        self.assertIn('aria-label="Aronic"', HTML)

    def test_key_not_saved_to_localstorage(self):
        self.assertNotIn(
            'localStorage.setItem("aronic-gemini-key"', HTML)


if __name__ == "__main__":
    unittest.main()
