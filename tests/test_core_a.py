"""Tests for ARONIC core part A: language, intent, planner, permissions,
audit, credentials, files, memory, scheduler.  Pure stdlib, temp dirs."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from aronic_core.audit import AuditLog                    # noqa: E402
from aronic_core.credentials import CredentialStore       # noqa: E402
from aronic_core.files import FileManager                 # noqa: E402
from aronic_core.intent import parse_intent, parse_intents  # noqa: E402
from aronic_core.language import detect_language, normalize  # noqa: E402
from aronic_core.memory import PreferenceMemory           # noqa: E402
from aronic_core.models import Status                     # noqa: E402
from aronic_core.permissions import PermissionManager     # noqa: E402
from aronic_core.planner import build_plan                # noqa: E402
from aronic_core.scheduler import TaskScheduler           # noqa: E402


def names(text):
    return [i.name for i in parse_intents(text)]


class LanguageTests(unittest.TestCase):
    def test_english(self):
        self.assertEqual(detect_language("open Chrome"), "en")
        self.assertEqual(detect_language(""), "en")

    def test_urdu_script(self):
        self.assertEqual(detect_language("کروم کھولو"), "ur")

    def test_roman_urdu(self):
        self.assertEqual(detect_language("Chrome kholo"), "roman_ur")
        self.assertEqual(detect_language("ruk jao"), "roman_ur")

    def test_mixed_urdu_script_and_latin(self):
        self.assertEqual(detect_language("کروم Chrome کھولو"), "mixed")

    def test_mixed_markers_and_english_verbs(self):
        self.assertEqual(
            detect_language("YouTube par motivational videos search karo"),
            "mixed")

    def test_normalize(self):
        self.assertEqual(normalize("  Hello,  World! "), "hello world")
        self.assertEqual(normalize("Notes.TXT"), "notes.txt")
        self.assertEqual(normalize(None), "")


class RequiredExampleTests(unittest.TestCase):
    def test_chrome_youtube_compound(self):
        intents = parse_intents(
            "Chrome kholo aur YouTube par motivational videos search karo")
        self.assertEqual(len(intents), 2)
        self.assertIn(intents[0].name, ("open_app", "browser_open"))
        self.assertEqual(intents[0].slots.get("app"), "chrome")
        self.assertEqual(intents[1].name, "youtube_search")
        self.assertEqual(intents[1].slots["query"], "motivational videos")

    def test_whatsapp_send_compound(self):
        intents = parse_intents(
            "Aronic, WhatsApp kholo aur Ali ko message bhejo ke "
            "main 10 minute mein aa raha hoon")
        self.assertEqual(intents[0].name, "whatsapp_open")
        self.assertEqual(intents[1].name, "whatsapp_send")
        self.assertEqual(intents[1].slots["contact"], "Ali")
        self.assertIn("10 minute", intents[1].slots["message"])

    def test_whatsapp_body_not_split_on_aur(self):
        intents = parse_intents(
            "Ali ko message bhejo ke main aa raha hoon aur "
            "khana kha liya hai")
        self.assertEqual(len(intents), 1)
        self.assertIn("aur khana", intents[0].slots["message"])

    def test_youtube_play_roman_urdu(self):
        intent = parse_intent(
            "YouTube par Python programming tutorial chalao")
        self.assertEqual(intent.name, "youtube_play")
        self.assertIn("Python programming tutorial",
                      intent.slots["query"])

    def test_freelancing_inbox_and_draft(self):
        intents = parse_intents(
            "meri freelancing profile check karo aur clients ke "
            "unanswered messages ka professional reply draft karo")
        self.assertTrue(any(i.name in ("service_inbox", "draft_reply")
                            for i in intents))
        self.assertEqual(intents[-1].name, "draft_reply")
        self.assertEqual(intents[-1].slots.get("tone"), "professional")

    def test_emergency_stop_variants(self):
        for cmd in ("Aronic Stop", "ruk jao", "رک جاؤ"):
            self.assertEqual(parse_intent(cmd).name, "emergency_stop", cmd)

    def test_urdu_script_examples(self):
        self.assertIn(parse_intent("کروم کھولو").name,
                      ("open_app", "browser_open"))
        self.assertEqual(parse_intent("کروم کھولو").slots.get("app"),
                         "chrome")
        self.assertEqual(parse_intent("یوٹیوب پر گانا چلاؤ").name,
                         "youtube_play")
        self.assertEqual(parse_intent("واٹس ایپ کھولو").name,
                         "whatsapp_open")


class IntentCoverageTests(unittest.TestCase):
    def test_open_close_window(self):
        self.assertEqual(parse_intent("open notepad").slots["app"],
                         "notepad")
        self.assertEqual(parse_intent("notepad kholo").name, "open_app")
        self.assertEqual(parse_intent("close chrome").name, "close_app")
        self.assertEqual(parse_intent("chrome band karo").name, "close_app")
        for cmd, action in (("minimize window", "minimize"),
                            ("maximize window", "maximize"),
                            ("close window", "close")):
            intent = parse_intent(cmd)
            self.assertEqual(intent.name, "window_control", cmd)
            self.assertEqual(intent.slots["action"], action, cmd)

    def test_google_search(self):
        for cmd in ("google par python search karo",
                    "search python on google", "python search karo"):
            intent = parse_intent(cmd)
            self.assertEqual(intent.name, "browser_search", cmd)
            self.assertEqual(intent.slots["query"], "python", cmd)

    def test_youtube_controls(self):
        self.assertEqual(parse_intent("youtube pause karo").slots["action"],
                         "pause")
        self.assertEqual(parse_intent("resume youtube").slots["action"],
                         "resume")
        self.assertEqual(
            parse_intent("youtube volume up karo").slots["action"],
            "volume_up")

    def test_whatsapp_read_and_summarize(self):
        intent = parse_intent("whatsapp ke unread messages parho")
        self.assertEqual(intent.name, "whatsapp_read")
        self.assertTrue(intent.slots["unread"])
        intent = parse_intent("whatsapp messages summarize karo")
        self.assertEqual(intent.name, "whatsapp_read")
        self.assertTrue(intent.slots["summarize"])

    def test_services_open_and_search(self):
        for service in ("fiverr", "upwork", "linkedin", "gmail",
                        "calendar"):
            intent = parse_intent(f"{service} kholo")
            self.assertEqual(intent.name, "service_open", service)
            self.assertEqual(intent.slots["service"], service)
        self.assertEqual(parse_intent("google drive kholo").slots["service"],
                         "drive")
        self.assertEqual(parse_intent("google docs kholo").slots["service"],
                         "docs")
        self.assertEqual(
            parse_intent("google sheets kholo").slots["service"], "sheets")
        intent = parse_intent("fiverr par python gigs search karo")
        self.assertEqual((intent.name, intent.slots["service"],
                          intent.slots["query"]),
                         ("service_search", "fiverr", "python gigs"))
        intent = parse_intent("gmail mein invoice search karo")
        self.assertEqual((intent.name, intent.slots["query"]),
                         ("service_search", "invoice"))

    def test_email_send(self):
        intent = parse_intent(
            "send email to ali@example.com saying meeting kal hai")
        self.assertEqual(intent.name, "email_send")
        self.assertEqual(intent.slots["to"], "ali@example.com")
        self.assertIn("meeting", intent.slots["body"])
        intent = parse_intent("email bhejo Ali ko ke meeting kal hai")
        self.assertEqual(intent.slots["to"], "Ali")

    def test_file_intents(self):
        cases = {
            "create file notes.txt": ("file_create", "name", "notes.txt"),
            "rename old.txt to new.txt": ("file_rename", "new", "new.txt"),
            "move a.txt to docs": ("file_move", "destination", "docs"),
            "copy a.txt to docs": ("file_copy", "destination", "docs"),
            "delete file a.txt": ("file_delete", "path", "a.txt"),
            "open file notes.txt": ("file_open", "path", "notes.txt"),
            "search files for report": ("file_search", "query", "report"),
        }
        for cmd, (name, slot, value) in cases.items():
            intent = parse_intent(cmd)
            self.assertEqual(intent.name, name, cmd)
            self.assertEqual(intent.slots[slot], value, cmd)

    def test_system_and_desktop_intents(self):
        self.assertEqual(parse_intent("volume up karo").slots["direction"],
                         "up")
        intent = parse_intent("volume 50 set karo")
        self.assertEqual((intent.slots["direction"],
                          intent.slots["level"]), ("set", 50))
        self.assertEqual(
            parse_intent("brightness kam karo").slots["direction"], "down")
        self.assertEqual(parse_intent("screenshot lo").name, "screenshot")
        self.assertEqual(parse_intent("screen par kya hai").name,
                         "screen_read")
        self.assertEqual(parse_intent("type hello world").slots["text"],
                         "hello world")
        self.assertEqual(parse_intent("scroll down karo").slots["direction"],
                         "down")
        self.assertEqual(parse_intent("click submit button").slots["target"],
                         "submit")

    def test_compound_english_and_semicolon(self):
        self.assertEqual(names("open chrome and search python"),
                         ["browser_open", "browser_search"])
        self.assertEqual(names("open notepad; screenshot lo"),
                         ["open_app", "screenshot"])

    def test_unknown_and_chat(self):
        self.assertEqual(parse_intent("blorp zqx").name, "unknown")
        self.assertEqual(parse_intent("hello").name, "chat")
        self.assertEqual(parse_intent("").name, "unknown")


class PlannerTests(unittest.TestCase):
    def test_chrome_before_youtube(self):
        plan = build_plan(
            "Chrome kholo aur YouTube par motivational videos search karo")
        tools = [s.tool for s in plan.steps]
        # Chrome app launch is a desktop step; it must precede YouTube.
        self.assertEqual(plan.steps[0].action, "open_app")
        self.assertLess(tools.index("desktop"), tools.index("youtube"))
        self.assertFalse(plan.needs_confirmation)

    def test_whatsapp_send_gated_with_verify_step(self):
        plan = build_plan(
            "WhatsApp kholo aur Ali ko message bhejo ke main aa raha hoon")
        send = [s for s in plan.steps if s.action == "whatsapp_send"][0]
        self.assertTrue(send.requires_confirmation)
        self.assertFalse(send.idempotent)
        self.assertTrue(plan.needs_confirmation)
        idx = plan.steps.index(send)
        verify = plan.steps[idx + 1]
        self.assertEqual((verify.tool, verify.action),
                         ("whatsapp", "verify"))
        self.assertTrue(verify.description)

    def test_email_and_delete_gated(self):
        plan = build_plan("send email to ali@example.com saying hi")
        self.assertTrue(plan.steps[0].requires_confirmation)
        self.assertEqual(plan.steps[1].action, "verify")
        plan = build_plan("delete file a.txt")
        self.assertTrue(plan.steps[0].requires_confirmation)
        self.assertFalse(plan.steps[0].idempotent)
        self.assertEqual(plan.steps[0].tool, "files")

    def test_emergency_stop_single_step(self):
        plan = build_plan("Aronic Stop")
        self.assertEqual(len(plan.steps), 1)
        self.assertEqual((plan.steps[0].tool, plan.steps[0].action),
                         ("system", "emergency_stop"))

    def test_plan_to_dict_and_explicit_intents(self):
        intents = parse_intents("open notepad")
        plan = build_plan("open notepad", intents=intents)
        data = plan.to_dict()
        self.assertEqual(data["steps"][0]["tool"], "desktop")
        self.assertEqual(data["language"], "en")


class PermissionTests(unittest.TestCase):
    def test_safe_allowed_sensitive_gated(self):
        pm = PermissionManager()
        self.assertEqual(pm.check("open_app").status, Status.OK)
        for action in ("whatsapp_send", "email_send", "file_delete"):
            self.assertEqual(pm.check(action).status,
                             Status.NEEDS_CONFIRMATION, action)

    def test_confirmation_is_one_time_only(self):
        pm = PermissionManager()
        self.assertTrue(pm.check("whatsapp_send", confirmed=True).ok)
        self.assertEqual(pm.check("whatsapp_send").status,
                         Status.NEEDS_CONFIRMATION)

    def test_grant_and_revoke(self):
        pm = PermissionManager()
        pm.grant("file_delete")
        self.assertTrue(pm.check("file_delete").ok)
        pm.revoke("file_delete")
        self.assertFalse(pm.check("file_delete").ok)

    def test_hard_deny_beats_confirmation(self):
        pm = PermissionManager()
        pm.deny("email_send")
        self.assertEqual(pm.check("email_send", confirmed=True).status,
                         Status.DENIED)

    def test_emergency_stop_latch(self):
        pm = PermissionManager()
        pm.emergency_stop()
        self.assertTrue(pm.is_stopped)
        self.assertEqual(pm.check("open_app").status, Status.STOPPED)
        self.assertEqual(
            pm.check("whatsapp_send", confirmed=True).status,
            Status.STOPPED)
        pm.reset_stop()
        self.assertFalse(pm.is_stopped)
        self.assertTrue(pm.check("open_app").ok)


class AuditTests(unittest.TestCase):
    def test_record_recent_and_redaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = AuditLog(Path(tmp) / "sub" / "audit.jsonl")
            self.assertEqual(log.recent(5), [])  # missing file/dir ok
            log.record("plan", command="open chrome", api_key="sekrit",
                       nested={"password": "hunter2", "note": "fine"},
                       pin_code="1234")
            log.record("send", token="abc")
            recent = log.recent(10)
            self.assertEqual(len(recent), 2)
            self.assertEqual(recent[0]["event"], "plan")
            self.assertIn("timestamp", recent[0])
            raw = (Path(tmp) / "sub" / "audit.jsonl").read_text()
            for secret in ("sekrit", "hunter2", "1234", "abc"):
                self.assertNotIn(secret, raw)
            self.assertEqual(recent[0]["api_key"], "***")
            self.assertEqual(recent[0]["nested"]["note"], "fine")
            self.assertEqual(len(log.recent(1)), 1)


class FakeKeyring:
    def __init__(self):
        self.store = {}

    def get_password(self, service, name):
        return self.store.get((service, name))

    def set_password(self, service, name, value):
        self.store[(service, name)] = value

    def delete_password(self, service, name):
        self.store.pop((service, name), None)


class CredentialTests(unittest.TestCase):
    def test_env_first(self):
        store = CredentialStore(keyring_module=FakeKeyring(),
                                environ={"ARONIC_GEMINI_KEY": "env-val"})
        store.set("gemini_key", "ring-val")
        self.assertEqual(store.get("gemini_key"), "env-val")

    def test_keyring_roundtrip_and_delete(self):
        store = CredentialStore(keyring_module=FakeKeyring(), environ={})
        self.assertTrue(store.available())
        self.assertIsNone(store.get("missing"))
        store.set("api", "v1")
        self.assertEqual(store.get("api"), "v1")
        store.delete("api")
        self.assertIsNone(store.get("api"))

    def test_no_keyring_refuses_plaintext(self):
        store = CredentialStore(keyring_module=None, environ={})
        self.assertFalse(store.available())
        self.assertIsNone(store.get("api"))
        with self.assertRaises(RuntimeError):
            store.set("api", "v1")
        with self.assertRaises(RuntimeError):
            store.delete("api")


class FileManagerTests(unittest.TestCase):
    def test_crud_search_and_gated_delete(self):
        with tempfile.TemporaryDirectory() as tmp:
            fm = FileManager(Path(tmp) / "root")
            created = fm.create("notes.txt", "hello")
            self.assertIsInstance(created, Path)
            self.assertEqual(fm.read_text("notes.txt"), "hello")
            fm.create("docs/report.txt", "r")
            self.assertEqual(fm.search("report"), ["docs/report.txt"])
            copied = fm.copy("notes.txt", "copy.txt")
            self.assertTrue(copied.is_file())
            moved = fm.move("copy.txt", "docs")
            self.assertEqual(moved.name, "copy.txt")
            renamed = fm.rename("docs/copy.txt", "docs/final.txt")
            self.assertTrue(renamed.is_file())
            # Delete is gated without confirmation.
            result = fm.delete("notes.txt")
            self.assertEqual(result.status, Status.NEEDS_CONFIRMATION)
            self.assertTrue((fm.root / "notes.txt").exists())
            result = fm.delete("notes.txt", confirmed=True)
            self.assertTrue(result.ok)
            self.assertFalse((fm.root / "notes.txt").exists())

    def test_delete_with_permission_manager(self):
        with tempfile.TemporaryDirectory() as tmp:
            fm = FileManager(tmp)
            fm.create("a.txt", "x")
            pm = PermissionManager()
            self.assertEqual(
                fm.delete("a.txt", permission_manager=pm).status,
                Status.NEEDS_CONFIRMATION)
            pm.grant("file_delete")
            self.assertTrue(fm.delete("a.txt", permission_manager=pm).ok)

    def test_traversal_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            fm = FileManager(Path(tmp) / "root")
            for bad in ("../escape.txt", "../../etc/passwd",
                        "/etc/passwd"):
                with self.assertRaises(ValueError, msg=bad):
                    fm.create(bad, "x")
                with self.assertRaises(ValueError, msg=bad):
                    fm.read_text(bad)
                with self.assertRaises(ValueError, msg=bad):
                    fm.delete(bad, confirmed=True)


class MemoryTests(unittest.TestCase):
    def test_persist_and_forget(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prefs.json"
            mem = PreferenceMemory(path)
            mem.remember("voice", "asad")
            mem.remember("theme", "dark")
            self.assertEqual(PreferenceMemory(path).recall("voice"), "asad")
            self.assertEqual(mem.recall("missing", "dflt"), "dflt")
            self.assertEqual(mem.all(),
                             {"voice": "asad", "theme": "dark"})
            self.assertTrue(mem.forget("theme"))
            self.assertFalse(mem.forget("theme"))

    def test_secret_keys_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            mem = PreferenceMemory(Path(tmp) / "prefs.json")
            for key in ("api_key", "auth_token", "password", "pin",
                        "client_secret"):
                with self.assertRaises(ValueError, msg=key):
                    mem.remember(key, "x")
            self.assertEqual(mem.all(), {})


class SchedulerTests(unittest.TestCase):
    def test_due_cancel_list(self):
        now = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
        sched = TaskScheduler()
        sched.add("later", now + timedelta(hours=2))
        sched.add("soon", now - timedelta(minutes=1),
                  payload={"cmd": "screenshot"})
        self.assertEqual([t["name"] for t in sched.list()],
                         ["soon", "later"])
        due = sched.due(now)
        self.assertEqual([t["name"] for t in due], ["soon"])
        self.assertEqual(due[0]["payload"], {"cmd": "screenshot"})
        self.assertEqual(sched.due(now), [])  # handed off exactly once
        self.assertTrue(sched.cancel("later"))
        self.assertFalse(sched.cancel("later"))
        self.assertEqual(sched.list(), [])

    def test_persistence_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tasks.json"
            when = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)
            TaskScheduler(path).add("briefing", when, payload="news")
            loaded = TaskScheduler(path)
            self.assertEqual([t["name"] for t in loaded.list()],
                             ["briefing"])
            self.assertEqual(loaded.list()[0]["payload"], "news")
            json.loads(path.read_text())  # valid JSON on disk


if __name__ == "__main__":
    unittest.main()
