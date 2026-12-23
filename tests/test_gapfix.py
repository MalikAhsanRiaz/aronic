"""Gap-fix tests: webhook, OAuth, XSS surface, AI drafts, agent bridge.

All external APIs are mock HTTP. Live platform tests require Malik's
own accounts/tokens and are intentionally not claimed here.
"""
import hashlib
import hmac
import json
import os
import sys
import tempfile
import unittest
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

from aronic_core.credentials import CredentialStore
from aronic_core.workstation import ConnectorError, Workstation

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FakeKeyring:
    def __init__(self):
        self.data = {}

    def get_password(self, service, name):
        return self.data.get(name)

    def set_password(self, service, name, value):
        self.data[name] = value

    def delete_password(self, service, name):
        self.data.pop(name, None)


class FakeHTTP:
    def __init__(self, routes=None):
        self.routes = routes or {}
        self.calls = []

    def __call__(self, method, url, headers=None, body=None):
        self.calls.append((method, url, headers or {}, body))
        for (m, part), (status, payload) in self.routes.items():
            if m == method and part in url:
                return status, payload, {}
        return 404, {"error": {"message": "no mock route"}}, {}


def make_ws(env=None, routes=None, keyring=None, **kw):
    creds = CredentialStore(keyring_module=keyring, environ=env or {})
    http = FakeHTTP(routes)
    return Workstation(tempfile.mkdtemp(), credentials=creds,
                       http=http, **kw), http


class WebhookTests(unittest.TestCase):
    ENV = {"ARONIC_WHATSAPP_VERIFY_TOKEN": "verify-me",
           "ARONIC_WHATSAPP_APP_SECRET": "app-secret"}

    def payload(self):
        return {"entry": [{"changes": [{"value": {
            "contacts": [{"wa_id": "92300",
                          "profile": {"name": "<b>Ali</b>"}}],
            "messages": [{"id": "wamid.1", "from": "92300",
                          "type": "text",
                          "text": {"body": "salaam"},
                          "timestamp": "1"}],
            "statuses": [{"id": "wamid.2", "status": "delivered",
                          "recipient_id": "92300",
                          "timestamp": "2"}]}}]}]}

    def test_challenge_ok_and_wrong_token_rejected(self):
        ws, _ = make_ws(self.ENV)
        self.assertEqual(ws.whatsapp_verify_challenge({
            "hub.mode": "subscribe", "hub.verify_token": "verify-me",
            "hub.challenge": "12345"}), "12345")
        with self.assertRaises(PermissionError):
            ws.whatsapp_verify_challenge({
                "hub.mode": "subscribe", "hub.verify_token": "no",
                "hub.challenge": "12345"})

    def test_signature_and_replay_dedupe(self):
        ws, _ = make_ws(self.ENV)
        raw = json.dumps(self.payload()).encode()
        sig = "sha256=" + hmac.new(b"app-secret", raw,
                                   hashlib.sha256).hexdigest()
        first = ws.whatsapp_webhook_signed(raw, sig)
        self.assertEqual(first["saved"], 2)
        replay = ws.whatsapp_webhook_signed(raw, sig)
        self.assertEqual(replay["saved"], 0)
        self.assertEqual(replay["duplicates"], 2)
        self.assertEqual(len(ws.messages("whatsapp")["messages"]), 2)

    def test_bad_signature_and_missing_secret_rejected(self):
        ws, _ = make_ws(self.ENV)
        with self.assertRaises(PermissionError):
            ws.whatsapp_webhook_signed(b"{}", "sha256=deadbeef")
        ws2, _ = make_ws()
        with self.assertRaises(PermissionError):
            ws2.whatsapp_webhook_signed(b"{}", "sha256=x")

    def test_public_route_bypasses_pin_but_internal_does_not(self):
        with open(os.path.join(ROOT, "aronic.py"),
                  encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('path == "/webhooks/whatsapp"', src)
        self.assertIn("X-Hub-Signature-256", src)
        self.assertIn('path.startswith(("/api/v4/", "/api/v5/", "/api/agent"', src)
        self.assertNotIn('action == "webhook"', src)


class OAuthTests(unittest.TestCase):
    def test_gmail_full_flow_state_exchange_refresh_revoke(self):
        keyring = FakeKeyring()
        ws, http = make_ws(
            {"ARONIC_GMAIL_CLIENT_ID": "cid",
             "ARONIC_GMAIL_CLIENT_SECRET": "cs"},
            {("POST", "oauth2.googleapis.com/token"):
             (200, {"access_token": "at1", "refresh_token": "rt1",
                    "expires_in": 3600}),
             ("POST", "oauth2.googleapis.com/revoke"): (200, {})},
            keyring=keyring)
        start = ws.oauth_start(
            "gmail", "http://127.0.0.1:8765/oauth/callback/gmail")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(
            start["authorization_url"]).query)
        self.assertEqual(q["access_type"], ["offline"])
        self.assertIn("gmail.readonly", q["scope"][0])
        out = ws.oauth_callback("gmail", "code1", q["state"][0])
        self.assertTrue(out["refresh_token_stored"])
        self.assertEqual(keyring.data["gmail_refresh_token"], "rt1")
        # cached access token: no second token call
        self.assertEqual(ws.connectors["gmail"].access_token(), "at1")
        self.assertEqual(len(http.calls), 1)
        # state is single-use
        with self.assertRaises(PermissionError):
            ws.oauth_callback("gmail", "code1", q["state"][0])
        disc = ws.disconnect("gmail")
        self.assertTrue(disc["oauth_revoke"]["revoked"])
        self.assertNotIn("gmail_refresh_token", keyring.data)

    def test_expired_access_token_refreshes(self):
        ws, http = make_ws(
            {"ARONIC_GMAIL_CLIENT_ID": "cid",
             "ARONIC_GMAIL_REFRESH_TOKEN": "rt"},
            {("POST", "oauth2.googleapis.com/token"):
             (200, {"access_token": "fresh", "expires_in": 3600})})
        conn = ws.connectors["gmail"]
        conn._token_cache = {"access_token": "old", "expires_at": 0}
        self.assertEqual(conn.access_token(), "fresh")
        self.assertEqual(len(http.calls), 1)

    def test_outlook_and_calendar_auth_urls(self):
        ws, _ = make_ws({"ARONIC_OUTLOOK_CLIENT_ID": "cid",
                         "ARONIC_CALENDAR_CLIENT_ID": "cid"})
        for platform in ("outlook", "calendar"):
            start = ws.oauth_start(
                platform, "http://127.0.0.1/oauth/callback/" + platform)
            self.assertIn("response_type=code",
                          start["authorization_url"])
            self.assertNotIn("cid", json.dumps(ws.status()))

    def test_refresh_token_never_plaintext_without_keyring(self):
        ws, _ = make_ws(
            {"ARONIC_GMAIL_CLIENT_ID": "cid"},
            {("POST", "oauth2.googleapis.com/token"):
             (200, {"access_token": "at", "refresh_token": "rt",
                    "expires_in": 60})},
            keyring=None)
        start = ws.oauth_start("gmail", "http://127.0.0.1/cb")
        state = urllib.parse.parse_qs(urllib.parse.urlparse(
            start["authorization_url"]).query)["state"][0]
        with self.assertRaises(RuntimeError):
            ws.oauth_callback("gmail", "code", state)


class XssSurfaceTests(unittest.TestCase):
    def test_no_innerhtml_anywhere(self):
        with open(os.path.join(ROOT, "index.html"),
                  encoding="utf-8") as fh:
            html = fh.read()
        for sink in ("innerHTML", "insertAdjacentHTML",
                     "document.write", "outerHTML"):
            self.assertNotIn(sink, html)
        self.assertIn("textContent", html)
        self.assertIn("replaceChildren", html)

    def test_external_fields_rendered_as_text(self):
        with open(os.path.join(ROOT, "index.html"),
                  encoding="utf-8") as fh:
            html = fh.read()
        for marker in ("Recipient: ", "Source: ", "p.setup",
                       "p.last_error", "x.text", "st.description"):
            self.assertIn(marker, html)


class AiDraftTests(unittest.TestCase):
    def test_context_draft_no_assumed_name_and_dedupe(self):
        ws, _ = make_ws()
        msg = {"platform": "gmail", "id": "m1",
               "from": "ali@example.com", "subject": "Kal meeting?",
               "text": "Kal meeting kitne baje hai?"}
        text = ws.ai_reply_text(msg)
        self.assertIn("meeting", text.lower())
        self.assertNotIn("Ali", text)
        d1 = ws.draft("gmail", msg["from"], text, source=msg,
                      source_id="m1")
        d2 = ws.draft("gmail", msg["from"], text, source=msg,
                      source_id="m1")
        self.assertEqual(d1["id"], d2["id"])
        self.assertEqual(d1["source"]["subject"], "Kal meeting?")

    def test_injected_ai_drafter_used(self):
        ws, _ = make_ws(ai_drafter=lambda m: "AI draft: " + m["text"])
        self.assertEqual(ws.ai_reply_text({"text": "hi"}),
                         "AI draft: hi")

    def test_pending_replies_source_and_no_send(self):
        ws, http = make_ws(
            {"ARONIC_GMAIL_ACCESS_TOKEN": "at"},
            {("GET", "/messages?q="): (200, {"messages": [{"id": "g1"}]}),
             ("GET", "/messages/g1"): (200, {
                 "snippet": "Kal meeting confirm karo",
                 "payload": {"headers": [
                     {"name": "Subject", "value": "Meeting"},
                     {"name": "From", "value": "ali@example.com"}]}})})
        out = ws.workflow_pending_replies()
        self.assertEqual(len(out["drafts"]), 1)
        self.assertEqual(out["drafts"][0]["recipient"],
                         "ali@example.com")
        self.assertIn("Meeting", out["drafts"][0]["text"])
        self.assertEqual(out["drafts"][0]["source"]["from"],
                         "ali@example.com")
        self.assertFalse(any(c[0] == "POST" for c in http.calls))


class AgentBridgeTests(unittest.TestCase):
    def test_cross_platform_plan_sensitive_send_gated(self):
        ws, http = make_ws(
            {"ARONIC_DISCORD_BOT_TOKEN": "x"},
            {("POST", "/channels/9/messages"): (200, {"id": "m1"})})
        plan = ws.agent_plan_steps(
            "important emails summary karo aur discord channel 9 par "
            "message bhejo: kal meeting hai")
        actions = [s.action for s in plan.steps]
        self.assertIn("connector_summary", actions)
        send = [s for s in plan.steps
                if s.action == "connector_send"][0]
        self.assertTrue(send.requires_confirmation)
        self.assertFalse(send.idempotent)
        with self.assertRaises(PermissionError):
            ws.agent_execute(send, approved=False)
        self.assertEqual(http.calls, [])
        out = ws.agent_execute(send, approved=True)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(len(http.calls), 1)

    def test_agent_messages_and_meetings_plan(self):
        ws, _ = make_ws()
        plan = ws.agent_plan_steps("kal ki meetings batao")
        self.assertEqual(plan.steps[0].action, "connector_meetings")
        self.assertIsNone(ws.agent_plan_steps("gana chalao"))

    def test_network_failure_is_error_not_fake_connected(self):
        def boom(method, url, headers=None, body=None):
            raise ConnectorError("network error: offline")
        ws, _ = make_ws({"ARONIC_DISCORD_BOT_TOKEN": "x"})
        ws.connectors["discord"].http = boom
        p = [x for x in ws.status(probe=True)["platforms"]
             if x["platform"] == "discord"][0]
        self.assertEqual(p["status"], "unavailable")
        self.assertIn("offline", p["last_error"])

    def test_platform_panels_status_fields(self):
        ws, _ = make_ws()
        for p in ws.status()["platforms"]:
            for field in ("setup", "permissions", "sync_status",
                          "unread", "last_sync"):
                self.assertIn(field, p)
        self.assertIn("timeline", ws.status())
        self.assertIn("health", ws.status())


if __name__ == "__main__":
    unittest.main()
