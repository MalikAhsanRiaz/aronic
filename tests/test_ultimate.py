"""ARONIC AI Ultimate tests: agent, approvals, organizer, backup, plugins."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aronic_core.models import Plan, PlanStep
from aronic_core.plugin_loader import PluginManager
from aronic_core.ultimate import (
    AgentManager, ApprovalManager, BackupManager, FileOrganizer,
    UsageTracker, install_plugin, invoke_plugin_isolated, remove_plugin,
    system_health,
)


def plan_of(*steps):
    return Plan(command="goal", steps=list(steps))


class ApprovalTests(unittest.TestCase):
    def test_token_bound_single_use_and_revoke(self):
        mgr = ApprovalManager(ttl_seconds=60)
        req = mgr.request("file_delete", {"path": "a.txt"})
        self.assertFalse(mgr.consume(req["token"], "file_delete",
                                     {"path": "a.txt"}))  # not approved
        mgr.approve(req["token"])
        self.assertFalse(mgr.consume(req["token"], "file_delete",
                                     {"path": "b.txt"}))  # binding
        self.assertTrue(mgr.consume(req["token"], "file_delete",
                                    {"path": "a.txt"}))
        self.assertFalse(mgr.consume(req["token"], "file_delete",
                                     {"path": "a.txt"}))  # single use
        req2 = mgr.request("email_send", {"to": "x"})
        mgr.approve(req2["token"])
        mgr.revoke(req2["token"])
        self.assertFalse(mgr.consume(req2["token"], "email_send",
                                     {"to": "x"}))
        self.assertTrue(mgr.history())

    def test_expiry_and_reject(self):
        now = [1000.0]
        mgr = ApprovalManager(ttl_seconds=10, clock=lambda: now[0])
        req = mgr.request("purchase", {"item": "x"})
        now[0] += 11
        self.assertEqual(mgr.pending(), [])
        with self.assertRaises(ValueError):
            mgr.approve(req["token"])
        req2 = mgr.request("purchase", {"item": "y"})
        mgr.reject(req2["token"])
        self.assertFalse(mgr.consume(req2["token"], "purchase",
                                     {"item": "y"}))


class AgentTests(unittest.TestCase):
    def make(self, tmp, executor=None, steps=None):
        steps = steps or [PlanStep(tool="desktop", action="open_app",
                                   args={"name": "Chrome"},
                                   description="Chrome kholo")]
        return AgentManager(
            executor or (lambda step: "done"), state_dir=tmp,
            plan_builder=lambda goal: plan_of(*steps))

    def test_plan_approve_start_verify_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            agent = self.make(tmp, steps=[
                PlanStep(tool="desktop", action="open_app",
                         description="Chrome"),
                PlanStep(tool="whatsapp", action="whatsapp_send",
                         args={"contact": "Ali"}, description="Ali ko bhejo",
                         requires_confirmation=True, idempotent=False)])
            task = agent.plan_goal("goal")
            self.assertEqual(task["steps"][1]["decision"], "pending")
            with self.assertRaises(PermissionError):
                agent.start(task["id"])
            agent.decide(task["id"], 1, True)
            agent.start(task["id"])
            done = agent.wait(task["id"], 5)
            self.assertEqual(done["status"], "completed")
            self.assertTrue(done["verified"])
            self.assertTrue(agent.history())

    def test_rejected_step_skipped_and_priority_queue(self):
        ran = []
        with tempfile.TemporaryDirectory() as tmp:
            agent = self.make(
                tmp, executor=lambda step: ran.append(step.action) or "ok",
                steps=[PlanStep(tool="files", action="file_delete",
                                requires_confirmation=True,
                                idempotent=False)])
            task = agent.plan_goal("delete karo")
            agent.decide(task["id"], 0, False)
            agent.start(task["id"])
            done = agent.wait(task["id"], 5)
            self.assertEqual(done["status"], "completed")
            self.assertEqual(ran, [])

    def test_stop_latch_reset_and_restart_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            agent = self.make(tmp)
            agent.emergency_stop()
            with self.assertRaises(PermissionError):
                agent.plan_goal("kuch karo")
            agent.reset_stop()
            task = agent.plan_goal("kuch karo")
            agent._checkpoint({**agent._tasks[task["id"]],
                               "status": "running"})
            agent2 = self.make(tmp)
            recovered = agent2.get(task["id"])
            self.assertEqual(recovered["status"], "interrupted")

    def test_cancel_and_failure_not_claimed_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            def boom(step):
                raise ValueError("nahi hua")
            agent = self.make(tmp, executor=boom)
            task = agent.plan_goal("goal")
            agent.start(task["id"])
            done = agent.wait(task["id"], 5)
            self.assertEqual(done["status"], "failed")
            self.assertFalse(done["verified"])


class OrganizerTests(unittest.TestCase):
    def test_preview_apply_undo_duplicates_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.pdf").write_bytes(b"same")
            (root / "b.pdf").write_bytes(b"same")
            (root / "photo.jpg").write_bytes(b"img")
            org = FileOrganizer([root], log_path=root / "log.json")
            preview = org.preview(root)
            self.assertEqual(len(preview["moves"]), 3)
            self.assertEqual(len(preview["duplicates"]), 1)
            with self.assertRaises(PermissionError):
                org.apply(preview, approved=False)
            result = org.apply(preview, approved=True)
            self.assertEqual(result["moved"], 3)
            self.assertTrue((root / "Documents" / "a.pdf").is_file())
            undo = org.undo(result["batch"])
            self.assertEqual(undo["restored"], 3)
            self.assertTrue((root / "a.pdf").is_file())
            with self.assertRaises(PermissionError):
                org.preview(Path(tmp).parent)


class BackupTests(unittest.TestCase):
    def test_create_validate_restore_schedule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            memory = root / "memory.json"
            memory.write_text('{"x": 1}', encoding="utf-8")
            mgr = BackupManager(root / "backups",
                                {"memory.json": memory})
            made = mgr.create()
            self.assertTrue(made["validated"])
            self.assertTrue(mgr.validate(made["name"])["ok"])
            memory.write_text('{"x": 2}', encoding="utf-8")
            with self.assertRaises(PermissionError):
                mgr.restore(made["name"], approved=False)
            restored = mgr.restore(made["name"], approved=True)
            self.assertTrue(restored["verified"])
            self.assertEqual(memory.read_text(encoding="utf-8"), '{"x": 1}')
            mgr.set_schedule(24)
            self.assertIsNone(mgr.run_scheduled_if_due())


class PluginIsolationTests(unittest.TestCase):
    def test_isolated_invoke_install_remove_timeout_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src" / "echoer"
            src.mkdir(parents=True)
            (src / "plugin.json").write_text(json.dumps({
                "name": "echoer", "version": "1.0", "api_version": 1,
                "actions": ["echo", "slow", "env"],
                "permissions": [], "entry": "plugin.py"}), encoding="utf-8")
            (src / "plugin.py").write_text(
                "import os, time\n"
                "class Plugin:\n"
                "    def echo(self, text=''):\n"
                "        return text.upper()\n"
                "    def slow(self):\n"
                "        time.sleep(5)\n"
                "    def env(self):\n"
                "        return os.environ.get('MY_API_KEY', 'scrubbed')\n",
                encoding="utf-8")
            mgr = PluginManager(root / "plugins")
            install_plugin(mgr, src)
            os.environ["MY_API_KEY"] = "should-not-leak"
            try:
                self.assertEqual(
                    invoke_plugin_isolated(mgr, "echoer", "echo",
                                           {"text": "salaam"}), "SALAAM")
                self.assertEqual(
                    invoke_plugin_isolated(mgr, "echoer", "env"),
                    "scrubbed")
                with self.assertRaises(TimeoutError):
                    invoke_plugin_isolated(mgr, "echoer", "slow",
                                           timeout=1)
                with self.assertRaises(PermissionError):
                    invoke_plugin_isolated(mgr, "echoer", "not_allowed")
            finally:
                os.environ.pop("MY_API_KEY", None)
            self.assertEqual(remove_plugin(mgr, "echoer"),
                             {"removed": "echoer"})


class HealthUsageTests(unittest.TestCase):
    def test_health_and_usage_limits(self):
        health = system_health(".")
        self.assertIn(health["mode"], ("online", "offline"))
        self.assertIn("storage", health)
        with tempfile.TemporaryDirectory() as tmp:
            usage = UsageTracker(Path(tmp) / "usage.json")
            usage.set_limit("gemini", max_requests=1)
            self.assertTrue(usage.check("gemini"))
            usage.record("gemini", tokens=10)
            self.assertFalse(usage.check("gemini"))
            self.assertEqual(usage.status()["providers"]["gemini"]
                             ["tokens"], 10)


if __name__ == "__main__":
    unittest.main()
