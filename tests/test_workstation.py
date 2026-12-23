"""ARONIC AI communication center tests.

Mock HTTP transport only -- these prove request/response handling,
approval and duplicate rules. They are NOT live integration tests;
real platforms need Malik's own tokens/accounts.
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from aronic_core.credentials import CredentialStore
from aronic_core.workstation import ConnectorError, Workstation


class FakeHTTP:
    def __init__(self, routes):
        self.routes = routes  # (method, substring) -> (status, payload)
        self.calls = []

    def __call__(self, method, url, headers=None, body=None):
        self.calls.append((method, url, headers or {}, body))
        for (m, part), (status, payload) in self.routes.items():
            if m == method and part in url:
                return status, payload, {}
        return 404, {"error": {"message": "no mock route"}}, {}


def make_ws(env=None, routes=None):
    tmp = tempfile.mkdtemp()
    creds = CredentialStore(keyring_module=None, environ=env or {})
    http = FakeHTTP(routes or {})
    return Workstation(tmp, credentials=creds, http=http), http


class StatusHonestyTests(unittest.TestCase):
    def test_no_credentials_auth_required_no_fake(self):
        ws, _ = make_ws()
        status = {p["platform"]: p["status"]
                  for p in ws.status()["platforms"]}
        self.assertEqual(status["whatsapp"], "auth_required")
        self.assertEqual(status["discord"], "auth_required")
        self.assertEqual(status["slack"], "auth_required")
        self.assertEqual(status["gmail"], "auth_required")
        self.assertEqual(status["imessage"], "unavailable")
        self.assertEqual(ws.status()["connected"], [])

    def test_connected_only_after_probe(self):
        ws, _ = make_ws(
            {"ARONIC_DISCORD_BOT_TOKEN": "x"},
            {("GET", "/users/@me"): (200, {"username": "aronic",
                                            "id": "1"})})
        before = {p["platform"]: p["status"]
                  for p in ws.status()["platforms"]}
        self.assertEqual(before["discord"], "configured")
        after = {p["platform"]: p["status"]
                 for p in ws.status(probe=True)["platforms"]}
        self.assertEqual(after["discord"], "connected")

    def test_bad_token_auth_required_and_rate_limit(self):
        ws, _ = make_ws(
            {"ARONIC_SLACK_BOT_TOKEN": "x"},
            {("POST", "auth.test"): (401, {"ok": False,
                                            "error": "invalid_auth"})})
        p = [x for x in ws.status(probe=True)["platforms"]
             if x["platform"] == "slack"][0]
        self.assertEqual(p["status"], "auth_required")

        def limited(method, url, headers=None, body=None):
            return 429, {"error": "slow down"}, {"Retry-After": "30"}
        ws2, _ = make_ws({"ARONIC_SLACK_BOT_TOKEN": "x"})
        ws2.connectors["slack"].http = limited
        with self.assertRaises(ConnectorError):
            ws2.connectors["slack"].health()
        self.assertEqual(ws2.connectors["slack"].status()["status"],
                         "rate_limited")

    def test_tokens_never_in_status(self):
        ws, _ = make_ws({"ARONIC_DISCORD_BOT_TOKEN": "SECRET123"})
        self.assertNotIn("SECRET123", json.dumps(ws.status()))


class SendApprovalTests(unittest.TestCase):
    def _discord_ws(self):
        return make_ws(
            {"ARONIC_DISCORD_BOT_TOKEN": "x"},
            {("POST", "/channels/9/messages"):
             (200, {"id": "m1"})})

    def test_send_needs_approval(self):
        ws, http = self._discord_ws()
        with self.assertRaises(PermissionError):
            ws.send("discord", "9", "salaam")
        self.assertEqual(http.calls, [])

    def test_draft_approve_send_and_duplicate_blocked(self):
        ws, http = self._discord_ws()
        draft = ws.draft("discord", "9", "salaam")
        out = ws.decide_draft(draft["id"], approve=True)
        self.assertTrue(out["sent"])
        self.assertEqual(len(http.calls), 1)
        with self.assertRaises(ConnectorError):
            ws.send("discord", "9", "salaam", approved=True)
        self.assertEqual(len(http.calls), 1)  # no blind resend

    def test_reject_draft_sends_nothing(self):
        ws, http = self._discord_ws()
        draft = ws.draft("discord", "9", "salaam")
        out = ws.decide_draft(draft["id"], approve=False)
        self.assertFalse(out["sent"])
        self.assertEqual(http.calls, [])

    def test_whatsapp_send_shape_and_webhook_inbox(self):
        ws, http = make_ws(
            {"ARONIC_WHATSAPP_TOKEN": "t",
             "ARONIC_WHATSAPP_PHONE_NUMBER_ID": "123"},
            {("POST", "/123/messages"):
             (200, {"messages": [{"id": "w1"}]})})
        out = ws.send("whatsapp", "923001234567", "salaam",
                      approved=True)
        self.assertEqual(out["id"], "w1")
        body = http.calls[0][3]
        self.assertEqual(body["messaging_product"], "whatsapp")
        saved = ws.whatsapp_webhook({"entry": [{"changes": [
            {"value": {"messages": [
                {"id": "in1", "from": "92300",
                 "text": {"body": "hi"}}]}}]}]})
        self.assertEqual(saved["saved"], 1)
        self.assertEqual(ws.messages("whatsapp")["messages"][0]
                         ["text"], "hi")


class GmailCalendarTests(unittest.TestCase):
    def test_gmail_refresh_list_send(self):
        ws, http = make_ws(
            {"ARONIC_GMAIL_CLIENT_ID": "cid",
             "ARONIC_GMAIL_REFRESH_TOKEN": "rt"},
            {("POST", "oauth2.googleapis.com/token"):
             (200, {"access_token": "at"}),
             ("GET", "/messages?q="):
             (200, {"messages": [{"id": "g1"}]}),
             ("GET", "/messages/g1"):
             (200, {"snippet": "hello", "payload": {"headers": [
                 {"name": "Subject", "value": "Meeting"},
                 {"name": "From", "value": "ali@example.com"}]}}),
             ("POST", "/messages/send"): (200, {"id": "sent1"})})
        msgs = ws.messages("gmail", "meeting")["messages"]
        self.assertEqual(msgs[0]["subject"], "Meeting")
        out = ws.send("gmail", "ali@example.com", "kal milte hain",
                      approved=True, subject="Re: Meeting")
        self.assertEqual(out["id"], "sent1")

    def test_calendar_events_and_meet_create(self):
        ws, _ = make_ws(
            {"ARONIC_CALENDAR_ACCESS_TOKEN": "at"},
            {("GET", "/events?"):
             (200, {"items": [{"id": "e1", "summary": "Standup",
                                "start": {"dateTime":
                                          "2026-12-24T10:00:00Z"},
                                "hangoutLink": "https://meet/x",
                                "attendees": [
                                    {"email": "a@b.c"}]}]}),
             ("POST", "/events?conferenceDataVersion=1"):
             (200, {"id": "e2", "hangoutLink": "https://meet/y"})})
        out = ws.workflow_meetings()
        self.assertEqual(out["meetings"][0]["meet"], "https://meet/x")
        created = ws.connectors["calendar"].create_meet_event(
            "Call", "2026-12-25T10:00:00+00:00")
        self.assertEqual(created["meet"], "https://meet/y")

    def test_meetings_without_auth_honest(self):
        ws, _ = make_ws()
        out = ws.workflow_meetings()
        self.assertEqual(out["meetings"], [])
        self.assertIn("auth", out["note"])


class ProjectNotificationWorkflowTests(unittest.TestCase):
    def test_project_crud_progress_overdue(self):
        ws, _ = make_ws()
        p = ws.projects.create("ARONIC launch", deadline="2020-01-01")
        t = ws.projects.add_task(p["id"], "README")
        ws.projects.add_task(p["id"], "Video")
        ws.projects.toggle_task(p["id"], t["id"], True)
        listed = ws.projects.list()[0]
        self.assertEqual(listed["progress"], 50)
        self.assertTrue(listed["overdue"])
        ws.projects.update(p["id"], status="done")
        self.assertFalse(ws.projects.list()[0]["overdue"])
        self.assertEqual(ws.projects.delete(p["id"]), 1)

    def test_notifications_quiet_hours_and_prefs(self):
        ws, _ = make_ws()
        ws.notifications.prefs({"quiet_start": 23, "quiet_end": 7})
        self.assertTrue(ws.notifications.in_quiet_hours(
            __import__("datetime").datetime(2026, 1, 1, 2)))
        item = ws.notifications.add("Task done", platform="aronic")
        self.assertIsNotNone(item)
        ws.notifications.prefs({"platforms": {"slack": False}})
        self.assertIsNone(ws.notifications.add("x", platform="slack"))
        self.assertEqual(ws.notifications.mark_read(), 1)

    def test_summary_skips_unconnected(self):
        ws, _ = make_ws()
        out = ws.workflow_summary()
        self.assertEqual(out["count"], 0)
        self.assertIn("whatsapp", out["skipped"])

    def test_project_update_is_draft_only(self):
        ws, http = make_ws({"ARONIC_DISCORD_BOT_TOKEN": "x"})
        p = ws.projects.create("Demo")
        out = ws.workflow_project_update(p["id"], "discord", "9")
        self.assertEqual(out["draft"]["status"], "pending")
        self.assertEqual(http.calls, [])

    def test_voice_commands_roman_urdu(self):
        ws, _ = make_ws()
        self.assertEqual(ws.voice_command(
            "Aronic, kal ki meetings batao")["action"],
            "workflow_meetings")
        self.assertEqual(ws.voice_command(
            "mere pending tasks dikhao")["action"], "projects")
        self.assertIsNone(ws.voice_command("gana chalao")["action"])


class SecurityTests(unittest.TestCase):
    def test_disconnect_disables_and_reports_env(self):
        os.environ["ARONIC_DISCORD_BOT_TOKEN"] = "x"
        try:
            ws, _ = make_ws({"ARONIC_DISCORD_BOT_TOKEN": "x"})
            out = ws.disconnect("discord")
            self.assertTrue(out["disconnected"])
            self.assertIn("ARONIC_DISCORD_BOT_TOKEN",
                          out["env_vars_still_set"])
            self.assertEqual(ws.connectors["discord"].status()
                             ["status"], "disconnected")
        finally:
            os.environ.pop("ARONIC_DISCORD_BOT_TOKEN", None)

    def test_slack_messages_and_send(self):
        ws, _ = make_ws(
            {"ARONIC_SLACK_BOT_TOKEN": "xoxb"},
            {("POST", "conversations.history"):
             (200, {"ok": True, "messages": [
                 {"ts": "1", "user": "U1", "text": "hi"}]}),
             ("POST", "chat.postMessage"):
             (200, {"ok": True, "ts": "2"})})
        msgs = ws.messages("slack", "C1")["messages"]
        self.assertEqual(msgs[0]["text"], "hi")
        out = ws.send("slack", "C1", "jawab", approved=True)
        self.assertEqual(out["id"], "2")


if __name__ == "__main__":
    unittest.main()
