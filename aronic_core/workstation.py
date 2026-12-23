"""ARONIC AI Personal AI Agent Workstation.

Real connector framework for WhatsApp Business Cloud API, Discord bot
API, Slack Web API, Gmail API, Microsoft Graph (Outlook), Google
Calendar/Meet and an optional iMessage bridge (Apple device required;
there is no supported iMessage API on Windows).

Honesty rules enforced here:
* A platform is only ``connected`` after its official API answers a
  health check with the user's own credentials.  No credentials ->
  ``auth_required``; disabled -> ``disconnected``; iMessage without a
  bridge -> ``unavailable``.  Nothing is simulated.
* Tokens come from environment variables (``ARONIC_<NAME>``) or the OS
  keyring via :class:`CredentialStore`.  They are never written to a
  plaintext file, never returned by ``status()`` and never logged.
* Sending always needs explicit approval (``approved=True``) and is
  duplicate-protected: the same platform+recipient+body inside the
  ledger window is refused instead of being sent twice.  Sends are
  never blindly retried; only idempotent GETs retry once on 5xx.
* 429 responses mark the connector ``rate_limited`` until the
  Retry-After window passes.

HTTP is injectable (``http=callable(method, url, headers, body) ->
(status, dict, headers)``) so tests use a mock transport and are
clearly distinguished from live integration tests, which need the
user's own accounts/tokens.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

from .credentials import CredentialStore

VERSION = "5.0.0"
NAME = "ARONIC AI"


def _now():
    return datetime.now(timezone.utc)


def _iso(dt=None):
    return (dt or _now()).isoformat()


class ConnectorError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def urllib_http(method, url, headers=None, body=None, timeout=20):
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        elif isinstance(body, str):
            data = body.encode("utf-8")
        else:
            data = body
    req = urllib.request.Request(url, data=data, headers=hdrs,
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read().decode("utf-8", "replace")
            return res.status, (json.loads(raw) if raw else {}), \
                dict(res.headers.items())
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {"error": raw[:300]}
        return exc.code, payload, dict(exc.headers.items())
    except Exception as exc:  # DNS/offline/timeout: service unavailable
        raise ConnectorError("network error: %s" % exc) from exc


class JsonStore:
    """Small atomic JSON state file (no secrets ever stored here)."""

    def __init__(self, path, default=None):
        self.path = path
        self.default = default if default is not None else {}
        self.lock = threading.Lock()
        self.data = self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, type(self.default)) \
                else json.loads(json.dumps(self.default))
        except Exception:
            return json.loads(json.dumps(self.default))

    def save(self):
        folder = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(folder, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)


# ----------------------------------------------------------------------
# Connectors
# ----------------------------------------------------------------------
class BaseConnector:
    platform = "base"
    label = "Base"
    # credential names (env: ARONIC_<NAME>, else OS keyring)
    required = ()
    optional = ()
    setup_hint = ""

    def __init__(self, credentials, http=None, state=None):
        self.creds = credentials
        self.http = http or urllib_http
        self.state = state if state is not None else {}
        self.last_error = None
        self.last_sync = None
        self.rate_limited_until = 0

    # -- config -------------------------------------------------------
    def config(self, name):
        return self.creds.get(name)

    def missing(self):
        return [n for n in self.required if not self.config(n)]

    @property
    def enabled(self):
        return self.state.get("enabled", {}).get(self.platform, True)

    def status(self, probe=False):
        base = {"platform": self.platform, "label": self.label,
                "setup": self.setup_hint,
                "last_sync": self.last_sync,
                "last_error": self.last_error}
        if not self.enabled:
            return {**base, "status": "disconnected",
                    "note": "user ne band kiya hai"}
        missing = self.missing()
        if missing:
            return {**base, "status": "auth_required",
                    "missing": ["ARONIC_" + m.upper() for m in missing],
                    "note": "credentials nahi hain; koi fake data nahi"}
        if time.time() < self.rate_limited_until:
            return {**base, "status": "rate_limited",
                    "retry_after_s": int(self.rate_limited_until
                                         - time.time())}
        if probe:
            try:
                info = self.health()
                self.last_sync = _iso()
                self.last_error = None
                return {**base, "status": "connected",
                        "last_sync": self.last_sync, "info": info}
            except ConnectorError as exc:
                self.last_error = str(exc)[:300]
                st = "auth_required" if exc.status in (401, 403) \
                    else "unavailable"
                return {**base, "status": st,
                        "last_error": self.last_error}
        return {**base, "status": "configured",
                "note": "credentials hain; health check se connected "
                        "confirm hoga"}

    def health(self):  # pragma: no cover - overridden
        raise ConnectorError("health not implemented")

    # -- http ---------------------------------------------------------
    def request(self, method, url, headers=None, body=None,
                retry_get=True):
        if not self.enabled:
            raise ConnectorError("%s band hai" % self.label)
        if time.time() < self.rate_limited_until:
            raise ConnectorError("%s rate limited hai" % self.label,
                                 status=429)
        status, payload, resp_headers = self.http(
            method, url, headers or {}, body)
        if status == 429:
            retry = 60
            for key, val in (resp_headers or {}).items():
                if key.lower() == "retry-after":
                    try:
                        retry = max(1, int(float(val)))
                    except (TypeError, ValueError):
                        pass
            self.rate_limited_until = time.time() + retry
            raise ConnectorError("%s rate limit (429)" % self.label,
                                 status=429)
        if status >= 500 and method == "GET" and retry_get:
            return self.request(method, url, headers, body,
                                retry_get=False)
        if status >= 400:
            msg = ""
            if isinstance(payload, dict):
                err = payload.get("error")
                msg = err.get("message") if isinstance(err, dict) \
                    else (err or payload.get("message") or "")
            raise ConnectorError(
                "%s API %s: %s" % (self.label, status, msg or "error"),
                status=status)
        self.last_sync = _iso()
        return payload

    def bearer(self, token):
        return {"Authorization": "Bearer %s" % token}

    # -- generic surface (overridden where the API supports it) -------
    def list_messages(self, query="", limit=10):
        raise ConnectorError(
            "%s par messages parhna supported API se available nahi"
            % self.label)

    def send_message(self, recipient, text):
        raise ConnectorError("%s par send supported nahi" % self.label)


class WhatsAppConnector(BaseConnector):
    platform = "whatsapp"
    label = "WhatsApp"
    required = ("whatsapp_token", "whatsapp_phone_number_id")
    setup_hint = ("WhatsApp Business Platform (Meta) chahiye: app + "
                  "phone number id + permanent token. Personal "
                  "WhatsApp account ki koi official API nahi hai; "
                  "desktop automation alag maujood hai.")
    base = "https://graph.facebook.com/v21.0"

    def health(self):
        pid = self.config("whatsapp_phone_number_id")
        data = self.request(
            "GET", "%s/%s?fields=display_phone_number,verified_name"
            % (self.base, pid),
            self.bearer(self.config("whatsapp_token")))
        return {"phone": data.get("display_phone_number"),
                "name": data.get("verified_name")}

    def list_messages(self, query="", limit=10):
        # Cloud API has no inbox/history endpoint. Incoming messages
        # arrive via webhook; the workstation stores those events.
        raise ConnectorError(
            "WhatsApp Cloud API mein purani chats parhne ka endpoint "
            "nahi hai; incoming messages webhook se ate hain")

    def send_message(self, recipient, text):
        pid = self.config("whatsapp_phone_number_id")
        data = self.request(
            "POST", "%s/%s/messages" % (self.base, pid),
            self.bearer(self.config("whatsapp_token")),
            {"messaging_product": "whatsapp", "to": str(recipient),
             "type": "text", "text": {"body": text}})
        msgs = data.get("messages") or [{}]
        return {"id": msgs[0].get("id"), "status": "sent"}


class DiscordConnector(BaseConnector):
    platform = "discord"
    label = "Discord"
    required = ("discord_bot_token",)
    setup_hint = ("Discord developer portal se bot banao, bot ko "
                  "server mein invite karo (Message Content intent "
                  "on karo), token ARONIC_DISCORD_BOT_TOKEN mein do.")
    base = "https://discord.com/api/v10"

    def _headers(self):
        return {"Authorization": "Bot %s"
                % self.config("discord_bot_token")}

    def health(self):
        data = self.request("GET", self.base + "/users/@me",
                            self._headers())
        return {"bot": data.get("username"), "id": data.get("id")}

    def list_messages(self, query="", limit=10):
        channel = query.strip()
        if not channel.isdigit():
            raise ConnectorError(
                "Discord ke liye channel id do (query mein)")
        data = self.request(
            "GET", "%s/channels/%s/messages?limit=%d"
            % (self.base, channel, max(1, min(50, limit))),
            self._headers())
        return [{"platform": self.platform, "id": m.get("id"),
                 "from": (m.get("author") or {}).get("username"),
                 "text": m.get("content", ""),
                 "at": m.get("timestamp")} for m in data]

    def send_message(self, recipient, text):
        data = self.request(
            "POST", "%s/channels/%s/messages" % (self.base, recipient),
            self._headers(), {"content": text[:2000]})
        return {"id": data.get("id"), "status": "sent"}


class SlackConnector(BaseConnector):
    platform = "slack"
    label = "Slack"
    required = ("slack_bot_token",)
    setup_hint = ("Slack app banao, scopes: channels:read, "
                  "channels:history, chat:write; workspace mein "
                  "install karke bot token (xoxb-) do.")
    base = "https://slack.com/api"

    def _call(self, method, payload=None, http_method="POST"):
        data = self.request(
            http_method, "%s/%s" % (self.base, method),
            self.bearer(self.config("slack_bot_token")), payload)
        if isinstance(data, dict) and data.get("ok") is False:
            raise ConnectorError("Slack: %s" % data.get("error"))
        return data

    def health(self):
        data = self._call("auth.test", {})
        return {"team": data.get("team"), "user": data.get("user")}

    def list_messages(self, query="", limit=10):
        channel = query.strip()
        if not channel:
            chans = self._call("conversations.list",
                               {"limit": 20}).get("channels") or []
            return [{"platform": self.platform, "id": c.get("id"),
                     "from": c.get("name"),
                     "text": "channel #%s" % c.get("name"),
                     "at": None} for c in chans[:limit]]
        data = self._call("conversations.history",
                          {"channel": channel, "limit": limit})
        return [{"platform": self.platform, "id": m.get("ts"),
                 "from": m.get("user"), "text": m.get("text", ""),
                 "at": m.get("ts")}
                for m in data.get("messages") or []]

    def send_message(self, recipient, text):
        data = self._call("chat.postMessage",
                          {"channel": recipient, "text": text})
        return {"id": data.get("ts"), "status": "sent"}


class _OAuthRefresh:
    """Refresh-token -> access-token for Google/Microsoft."""

    token_url = ""
    prefix = ""

    def access_token(self):
        direct = self.config(self.prefix + "_access_token")
        if direct:
            return direct
        cid = self.config(self.prefix + "_client_id")
        secret = self.config(self.prefix + "_client_secret")
        refresh = self.config(self.prefix + "_refresh_token")
        if not (cid and refresh):
            raise ConnectorError(
                "%s OAuth credentials adhooray hain" % self.label,
                status=401)
        body = urllib.parse.urlencode({
            "client_id": cid, "client_secret": secret or "",
            "refresh_token": refresh, "grant_type": "refresh_token"})
        status, payload, _ = self.http(
            "POST", self.token_url,
            {"Content-Type": "application/x-www-form-urlencoded"}, body)
        if status >= 400 or not payload.get("access_token"):
            raise ConnectorError(
                "%s token refresh fail (%s)" % (self.label, status),
                status=status)
        return payload["access_token"]


class GmailConnector(_OAuthRefresh, BaseConnector):
    platform = "gmail"
    label = "Gmail"
    required = ()  # access token OR client id + refresh token
    setup_hint = ("Google Cloud project + Gmail API on karo, OAuth "
                  "consent + desktop client banao, refresh token lo. "
                  "Env: ARONIC_GMAIL_CLIENT_ID / _CLIENT_SECRET / "
                  "_REFRESH_TOKEN (ya short-lived _ACCESS_TOKEN).")
    prefix = "gmail"
    token_url = "https://oauth2.googleapis.com/token"
    base = "https://gmail.googleapis.com/gmail/v1/users/me"

    def missing(self):
        if self.config("gmail_access_token"):
            return []
        return [n for n in ("gmail_client_id", "gmail_refresh_token")
                if not self.config(n)]

    def _headers(self):
        return self.bearer(self.access_token())

    def health(self):
        data = self.request("GET", self.base + "/profile",
                            self._headers())
        return {"email": data.get("emailAddress"),
                "messages": data.get("messagesTotal")}

    def list_messages(self, query="", limit=10):
        q = urllib.parse.quote(query or "in:inbox")
        data = self.request(
            "GET", "%s/messages?q=%s&maxResults=%d"
            % (self.base, q, max(1, min(25, limit))), self._headers())
        out = []
        for ref in data.get("messages") or []:
            msg = self.request(
                "GET", "%s/messages/%s?format=metadata&metadataHeaders="
                "Subject&metadataHeaders=From" % (self.base, ref["id"]),
                self._headers())
            headers = {h["name"].lower(): h["value"] for h in
                       (msg.get("payload") or {}).get("headers") or []}
            out.append({"platform": self.platform, "id": ref["id"],
                        "from": headers.get("from"),
                        "subject": headers.get("subject"),
                        "text": msg.get("snippet", ""), "at": None})
        return out

    def send_message(self, recipient, text, subject="ARONIC AI"):
        raw = base64.urlsafe_b64encode(
            ("To: %s\r\nSubject: %s\r\nContent-Type: text/plain; "
             "charset=utf-8\r\n\r\n%s" % (recipient, subject, text))
            .encode("utf-8")).decode("ascii")
        data = self.request("POST", self.base + "/messages/send",
                            self._headers(), {"raw": raw})
        return {"id": data.get("id"), "status": "sent"}


class OutlookConnector(_OAuthRefresh, BaseConnector):
    platform = "outlook"
    label = "Outlook"
    setup_hint = ("Azure app registration + Microsoft Graph delegated "
                  "scopes Mail.Read/Mail.Send. Env: "
                  "ARONIC_OUTLOOK_CLIENT_ID / _REFRESH_TOKEN "
                  "(ya _ACCESS_TOKEN).")
    prefix = "outlook"
    token_url = ("https://login.microsoftonline.com/common/oauth2/"
                 "v2.0/token")
    base = "https://graph.microsoft.com/v1.0/me"

    def missing(self):
        if self.config("outlook_access_token"):
            return []
        return [n for n in ("outlook_client_id",
                            "outlook_refresh_token")
                if not self.config(n)]

    def _headers(self):
        return self.bearer(self.access_token())

    def health(self):
        data = self.request("GET", self.base, self._headers())
        return {"email": data.get("mail")
                or data.get("userPrincipalName")}

    def list_messages(self, query="", limit=10):
        url = "%s/messages?$top=%d&$select=subject,from,bodyPreview," \
              "receivedDateTime" % (self.base, max(1, min(25, limit)))
        if query:
            url += "&$search=" + urllib.parse.quote('"%s"' % query)
        data = self.request("GET", url, self._headers())
        return [{"platform": self.platform, "id": m.get("id"),
                 "from": ((m.get("from") or {}).get("emailAddress")
                          or {}).get("address"),
                 "subject": m.get("subject"),
                 "text": m.get("bodyPreview", ""),
                 "at": m.get("receivedDateTime")}
                for m in data.get("value") or []]

    def send_message(self, recipient, text, subject="ARONIC AI"):
        self.request("POST", self.base + "/sendMail", self._headers(), {
            "message": {"subject": subject,
                        "body": {"contentType": "Text",
                                 "content": text},
                        "toRecipients": [{"emailAddress":
                                           {"address": recipient}}]},
            "saveToSentItems": True})
        return {"id": None, "status": "sent"}


class CalendarConnector(_OAuthRefresh, BaseConnector):
    platform = "calendar"
    label = "Google Calendar / Meet"
    setup_hint = ("Google Calendar API + OAuth (calendar.events scope). "
                  "Env: ARONIC_CALENDAR_CLIENT_ID / _CLIENT_SECRET / "
                  "_REFRESH_TOKEN (ya _ACCESS_TOKEN). Meet link event "
                  "mein conferenceData se banta hai.")
    prefix = "calendar"
    token_url = "https://oauth2.googleapis.com/token"
    base = ("https://www.googleapis.com/calendar/v3/calendars/primary")

    def missing(self):
        if self.config("calendar_access_token"):
            return []
        return [n for n in ("calendar_client_id",
                            "calendar_refresh_token")
                if not self.config(n)]

    def _headers(self):
        return self.bearer(self.access_token())

    def health(self):
        data = self.request(
            "GET", "https://www.googleapis.com/calendar/v3/calendars/"
                   "primary", self._headers())
        return {"calendar": data.get("summary")}

    def list_events(self, days=2, limit=20):
        start = _now()
        end = start + timedelta(days=max(1, days))
        url = ("%s/events?timeMin=%s&timeMax=%s&singleEvents=true"
               "&orderBy=startTime&maxResults=%d" % (
                   self.base,
                   urllib.parse.quote(start.isoformat()),
                   urllib.parse.quote(end.isoformat()), limit))
        data = self.request("GET", url, self._headers())
        return [{"id": e.get("id"), "title": e.get("summary"),
                 "start": (e.get("start") or {}).get("dateTime")
                 or (e.get("start") or {}).get("date"),
                 "meet": e.get("hangoutLink"),
                 "attendees": [a.get("email") for a in
                               e.get("attendees") or []]}
                for e in data.get("items") or []]

    def list_messages(self, query="", limit=10):
        return [{"platform": self.platform, "id": e["id"],
                 "from": e["start"], "subject": e["title"],
                 "text": ("Meet: %s" % e["meet"]) if e["meet"] else "",
                 "at": e["start"]}
                for e in self.list_events(limit=limit)]

    def create_meet_event(self, title, start_iso, minutes=30,
                          attendees=None):
        start = datetime.fromisoformat(start_iso)
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        body = {"summary": title,
                "start": {"dateTime": start.isoformat()},
                "end": {"dateTime": (start + timedelta(
                    minutes=minutes)).isoformat()},
                "conferenceData": {"createRequest": {
                    "requestId": uuid.uuid4().hex,
                    "conferenceSolutionKey": {"type": "hangoutsMeet"}}},
                "attendees": [{"email": a} for a in attendees or []]}
        data = self.request(
            "POST", self.base + "/events?conferenceDataVersion=1",
            self._headers(), body)
        return {"id": data.get("id"), "meet": data.get("hangoutLink"),
                "status": "created"}


class IMessageConnector(BaseConnector):
    platform = "imessage"
    label = "iMessage"
    required = ("imessage_bridge_url",)
    setup_hint = ("Windows par iMessage ki koi official API nahi. "
                  "Apple device (Mac) par apna bridge chalao aur "
                  "ARONIC_IMESSAGE_BRIDGE_URL + _BRIDGE_TOKEN do; "
                  "baghair bridge ke ye unavailable rahega.")

    def status(self, probe=False):
        if not self.config("imessage_bridge_url"):
            return {"platform": self.platform, "label": self.label,
                    "status": "unavailable", "setup": self.setup_hint,
                    "note": "Apple device bridge lazmi hai",
                    "last_sync": None, "last_error": None}
        return super().status(probe=probe)

    def _headers(self):
        token = self.config("imessage_bridge_token")
        return self.bearer(token) if token else {}

    def health(self):
        base = self.config("imessage_bridge_url").rstrip("/")
        return self.request("GET", base + "/health", self._headers())

    def list_messages(self, query="", limit=10):
        base = self.config("imessage_bridge_url").rstrip("/")
        data = self.request(
            "GET", "%s/messages?limit=%d" % (base, limit),
            self._headers())
        return data.get("messages") or []

    def send_message(self, recipient, text):
        base = self.config("imessage_bridge_url").rstrip("/")
        return self.request("POST", base + "/send", self._headers(),
                            {"to": recipient, "text": text})


CONNECTOR_CLASSES = (WhatsAppConnector, DiscordConnector, SlackConnector,
                     GmailConnector, OutlookConnector, CalendarConnector,
                     IMessageConnector)


# ----------------------------------------------------------------------
# Projects, notifications, drafts
# ----------------------------------------------------------------------
class ProjectStore:
    def __init__(self, path):
        self.store = JsonStore(path, {"projects": []})

    def _projects(self):
        return self.store.data.setdefault("projects", [])

    def list(self):
        today = _now().date().isoformat()
        out = []
        for p in self._projects():
            tasks = p.get("tasks") or []
            done = sum(1 for t in tasks if t.get("done"))
            out.append({**p, "progress": (
                round(100 * done / len(tasks)) if tasks else 0),
                "overdue": bool(p.get("deadline")
                                and p["deadline"] < today
                                and p.get("status") != "done")})
        return out

    def create(self, title, priority="normal", deadline=None,
               notes=""):
        if not str(title or "").strip():
            raise ValueError("project title khaali hai")
        project = {"id": uuid.uuid4().hex[:12],
                   "title": str(title).strip(), "priority": priority,
                   "deadline": deadline, "notes": notes,
                   "status": "active", "tasks": [],
                   "created": _iso(), "history": ["created " + _iso()]}
        with self.store.lock:
            self._projects().append(project)
            self.store.save()
        return project

    def _get(self, pid):
        for p in self._projects():
            if p["id"] == pid:
                return p
        raise ValueError("project nahi mila")

    def update(self, pid, **fields):
        with self.store.lock:
            p = self._get(pid)
            for key in ("title", "priority", "deadline", "notes",
                        "status"):
                if key in fields and fields[key] is not None:
                    p[key] = fields[key]
            p["history"].append("updated " + _iso())
            self.store.save()
            return p

    def delete(self, pid):
        with self.store.lock:
            before = len(self._projects())
            self.store.data["projects"] = [
                p for p in self._projects() if p["id"] != pid]
            self.store.save()
            return before - len(self.store.data["projects"])

    def add_task(self, pid, title, deadline=None):
        if not str(title or "").strip():
            raise ValueError("task title khaali hai")
        with self.store.lock:
            p = self._get(pid)
            task = {"id": uuid.uuid4().hex[:10],
                    "title": str(title).strip(), "done": False,
                    "deadline": deadline, "subtasks": []}
            p["tasks"].append(task)
            self.store.save()
            return task

    def toggle_task(self, pid, task_id, done=True):
        with self.store.lock:
            p = self._get(pid)
            for t in p["tasks"]:
                if t["id"] == task_id:
                    t["done"] = bool(done)
                    self.store.save()
                    return t
        raise ValueError("task nahi mila")

    def summary(self):
        projects = self.list()
        return {"total": len(projects),
                "active": sum(1 for p in projects
                              if p["status"] == "active"),
                "overdue": [p["title"] for p in projects
                            if p["overdue"]],
                "pending_tasks": sum(
                    1 for p in projects for t in p["tasks"]
                    if not t.get("done"))}


class NotificationCenter:
    def __init__(self, path):
        self.store = JsonStore(path, {
            "items": [], "prefs": {"quiet_start": None,
                                   "quiet_end": None,
                                   "platforms": {}}})

    def prefs(self, update=None):
        with self.store.lock:
            if update:
                self.store.data["prefs"].update(update)
                self.store.save()
            return self.store.data["prefs"]

    def in_quiet_hours(self, when=None):
        prefs = self.store.data["prefs"]
        start, end = prefs.get("quiet_start"), prefs.get("quiet_end")
        if start is None or end is None:
            return False
        hour = (when or datetime.now()).hour
        if start <= end:
            return start <= hour < end
        return hour >= start or hour < end

    def add(self, title, body="", platform="aronic", priority="normal"):
        prefs = self.store.data["prefs"]
        if prefs.get("platforms", {}).get(platform) is False:
            return None
        item = {"id": uuid.uuid4().hex[:12], "title": title,
                "body": body, "platform": platform,
                "priority": priority, "read": False, "at": _iso(),
                "quiet": self.in_quiet_hours()
                and priority != "urgent"}
        with self.store.lock:
            self.store.data["items"].append(item)
            self.store.data["items"] = self.store.data["items"][-200:]
            self.store.save()
        return item

    def list(self, unread_only=False, limit=50):
        items = self.store.data["items"][::-1]
        if unread_only:
            items = [i for i in items if not i["read"]]
        return items[:limit]

    def mark_read(self, nid=None):
        with self.store.lock:
            count = 0
            for item in self.store.data["items"]:
                if nid is None or item["id"] == nid:
                    if not item["read"]:
                        count += 1
                    item["read"] = True
            self.store.save()
            return count


# ----------------------------------------------------------------------
# Workstation service: comm center + workflows + security
# ----------------------------------------------------------------------
class Workstation:
    def __init__(self, state_dir, credentials=None, http=None,
                 environ=None):
        os.makedirs(state_dir, exist_ok=True)
        self.state_dir = state_dir
        self.creds = credentials or CredentialStore(environ=environ)
        self.state = JsonStore(os.path.join(state_dir,
                                            "workstation.json"),
                               {"enabled": {}, "drafts": [],
                                "send_ledger": [], "webhook_inbox": [],
                                "prefs": {}})
        self.connectors = {cls.platform: cls(self.creds, http=http,
                                             state=self.state.data)
                           for cls in CONNECTOR_CLASSES}
        self.projects = ProjectStore(os.path.join(state_dir,
                                                  "projects.json"))
        self.notifications = NotificationCenter(
            os.path.join(state_dir, "notifications.json"))

    # -- status / security ---------------------------------------------
    def status(self, probe=False):
        platforms = [c.status(probe=probe)
                     for c in self.connectors.values()]
        return {"ok": True, "name": NAME, "version": VERSION,
                "platforms": platforms,
                "connected": [p["platform"] for p in platforms
                              if p["status"] == "connected"],
                "projects": self.projects.summary(),
                "unread_notifications": len(
                    self.notifications.list(unread_only=True)),
                "pending_drafts": len(self.drafts(status="pending")),
                "prefs": self.state.data.get("prefs") or {}}

    def set_enabled(self, platform, enabled):
        if platform not in self.connectors:
            raise ValueError("platform theek nahi")
        with self.state.lock:
            self.state.data.setdefault("enabled", {})[platform] = \
                bool(enabled)
            self.state.save()
        return self.connectors[platform].status()

    def disconnect(self, platform):
        """Disable + delete keyring tokens. Env vars are the user's;
        we report them instead of pretending to revoke them."""
        if platform not in self.connectors:
            raise ValueError("platform theek nahi")
        conn = self.connectors[platform]
        names = list(conn.required) + list(conn.optional) + [
            conn.platform + suffix for suffix in
            ("_access_token", "_refresh_token", "_bot_token", "_token",
             "_bridge_token")]
        deleted, env_left = [], []
        for name in sorted(set(names)):
            if os.environ.get(CredentialStore.env_var(name)):
                env_left.append(CredentialStore.env_var(name))
            try:
                self.creds.delete(name)
                deleted.append(name)
            except Exception:
                pass
        self.set_enabled(platform, False)
        return {"platform": platform, "disconnected": True,
                "keyring_deleted": deleted,
                "env_vars_still_set": env_left,
                "note": "env var khud hatana hoga; provider dashboard "
                        "se token revoke bhi karo"}

    def set_prefs(self, prefs):
        with self.state.lock:
            self.state.data.setdefault("prefs", {}).update(prefs or {})
            self.state.save()
            return self.state.data["prefs"]

    # -- messages --------------------------------------------------------
    def _connector(self, platform):
        try:
            return self.connectors[platform]
        except KeyError:
            raise ValueError("platform theek nahi: %s" % platform)

    def messages(self, platform, query="", limit=10):
        conn = self._connector(platform)
        if platform == "whatsapp":
            inbox = self.state.data.get("webhook_inbox") or []
            return {"platform": platform, "messages": inbox[-limit:],
                    "note": "webhook se aye messages; Cloud API mein "
                            "history endpoint nahi"}
        return {"platform": platform,
                "messages": conn.list_messages(query, limit)}

    def search(self, query, limit=10):
        results, errors = [], {}
        for platform, conn in self.connectors.items():
            if conn.missing() or not conn.enabled:
                continue
            try:
                results.extend(self.messages(platform, query,
                                             limit)["messages"])
            except Exception as exc:
                errors[platform] = str(exc)[:200]
        return {"query": query, "results": results, "errors": errors}

    def draft(self, platform, recipient, text, subject=None):
        self._connector(platform)
        if not str(recipient or "").strip() \
                or not str(text or "").strip():
            raise ValueError("recipient aur text lazmi hain")
        item = {"id": uuid.uuid4().hex[:12], "platform": platform,
                "recipient": str(recipient), "text": str(text),
                "subject": subject, "status": "pending",
                "created": _iso()}
        with self.state.lock:
            self.state.data.setdefault("drafts", []).append(item)
            self.state.save()
        return item

    def drafts(self, status=None):
        items = self.state.data.get("drafts") or []
        return [d for d in items
                if status is None or d["status"] == status]

    def _send_once(self, platform, recipient, text, subject=None):
        key = hashlib.sha256(("%s|%s|%s" % (platform, recipient, text))
                             .encode("utf-8")).hexdigest()
        ledger = self.state.data.setdefault("send_ledger", [])
        cutoff = time.time() - 24 * 3600
        if any(e["key"] == key and e["at"] > cutoff for e in ledger):
            raise ConnectorError(
                "duplicate rok diya: yehi message pehle bheja ja "
                "chuka hai (24h ledger)")
        conn = self._connector(platform)
        if subject and platform in ("gmail", "outlook"):
            result = conn.send_message(recipient, text, subject)
        else:
            result = conn.send_message(recipient, text)
        with self.state.lock:
            ledger.append({"key": key, "platform": platform,
                           "at": time.time()})
            self.state.data["send_ledger"] = ledger[-500:]
            self.state.save()
        return result

    def send(self, platform, recipient, text, approved=False,
             subject=None):
        if not approved:
            raise PermissionError(
                "bhejne se pehle approval lazmi hai; draft bana kar "
                "approve karo")
        result = self._send_once(platform, recipient, text, subject)
        self.notifications.add("Message bheja gaya",
                               "%s -> %s" % (platform, recipient),
                               platform=platform)
        return {"ok": True, "platform": platform, **result}

    def decide_draft(self, draft_id, approve):
        with self.state.lock:
            draft = next((d for d in self.state.data.get("drafts") or []
                          if d["id"] == draft_id), None)
            if draft is None:
                raise ValueError("draft nahi mila")
            if draft["status"] != "pending":
                raise ValueError("draft pehle hi %s hai"
                                 % draft["status"])
            draft["status"] = "approved" if approve else "rejected"
            self.state.save()
        if not approve:
            return {"ok": True, "draft": draft, "sent": False}
        result = self.send(draft["platform"], draft["recipient"],
                           draft["text"], approved=True,
                           subject=draft.get("subject"))
        with self.state.lock:
            draft["status"] = "sent"
            draft["result"] = result
            self.state.save()
        return {"ok": True, "draft": draft, "sent": True,
                "result": result}

    def whatsapp_webhook(self, payload):
        """Store incoming WhatsApp Cloud API webhook messages."""
        saved = []
        for entry in (payload or {}).get("entry") or []:
            for change in entry.get("changes") or []:
                value = change.get("value") or {}
                for msg in value.get("messages") or []:
                    item = {"platform": "whatsapp", "id": msg.get("id"),
                            "from": msg.get("from"),
                            "text": (msg.get("text") or {}).get(
                                "body", ""),
                            "at": msg.get("timestamp")}
                    saved.append(item)
        with self.state.lock:
            inbox = self.state.data.setdefault("webhook_inbox", [])
            inbox.extend(saved)
            self.state.data["webhook_inbox"] = inbox[-200:]
            self.state.save()
        return {"saved": len(saved)}

    # -- workflows -------------------------------------------------------
    @staticmethod
    def _summarize(items, limit=12):
        lines = []
        for m in items[:limit]:
            who = m.get("from") or m.get("subject") or m["platform"]
            text = (m.get("subject") or "") + " " + (m.get("text") or "")
            lines.append("- [%s] %s: %s" % (m["platform"], who,
                                             text.strip()[:160]))
        return lines

    def workflow_summary(self):
        """Consolidated summary from connected platforms only."""
        collected, skipped = [], {}
        for platform, conn in self.connectors.items():
            if conn.missing() or not conn.enabled:
                skipped[platform] = "auth_required/disconnected"
                continue
            try:
                collected.extend(
                    self.messages(platform, "", 10)["messages"])
            except Exception as exc:
                skipped[platform] = str(exc)[:160]
        lines = self._summarize(collected)
        summary = ("Aaj ki important communications (%d):\n%s"
                   % (len(collected), "\n".join(lines))) if lines else \
            "Koi connected platform se message nahi mila."
        self.notifications.add("Communications summary tayyar",
                               "%d messages" % len(collected))
        return {"summary": summary, "count": len(collected),
                "skipped": skipped}

    def workflow_meetings(self, days=2):
        conn = self.connectors["calendar"]
        if conn.missing():
            return {"meetings": [], "note": "Calendar auth required",
                    "setup": conn.setup_hint}
        events = conn.list_events(days=days)
        briefs = [{"title": e["title"], "start": e["start"],
                   "meet": e["meet"],
                   "brief": "Attendees: %s" % (
                       ", ".join(e["attendees"]) or "—")}
                  for e in events]
        return {"meetings": briefs,
                "projects": self.projects.summary()}

    def workflow_pending_replies(self):
        found = self.search("is:unread", limit=10)
        drafts = []
        for m in found["results"][:5]:
            if m.get("from"):
                drafts.append(self.draft(
                    m["platform"], m["from"],
                    "Assalam o alaikum, aap ke message ka shukriya. "
                    "Main jald tafseel se jawab deta hoon. — Malik"))
        return {"pending": found["results"], "drafts": drafts,
                "note": "drafts approval ke baghair nahi jayenge"}

    def workflow_project_update(self, project_id, platform, recipient):
        project = next((p for p in self.projects.list()
                        if p["id"] == project_id), None)
        if project is None:
            raise ValueError("project nahi mila")
        text = ("Project update: %s\nProgress: %s%%\nStatus: %s\n%s"
                % (project["title"], project["progress"],
                   project["status"], project.get("notes") or ""))
        draft = self.draft(platform, recipient, text,
                           subject="Project update: %s"
                           % project["title"])
        return {"draft": draft,
                "note": "approve karo to bheja jayega"}

    # -- voice -------------------------------------------------------------
    def voice_command(self, text):
        """Map Urdu/English/Roman Urdu phrases to workstation actions."""
        t = re.sub(r"\s+", " ", str(text or "").lower()).strip()
        t = re.sub(r"^(hey\s+)?aronic[,\s]+", "", t)
        routes = [
            (r"(whatsapp).*(check|dekho|parho)|check.*whatsapp",
             "messages", {"platform": "whatsapp"}),
            (r"(email|gmail|mail).*(summar|khulasa)|summar.*email",
             "workflow_summary", {}),
            (r"(meeting|meetings).*(kal|tomorrow|aaj|today)|kal.*meeting",
             "workflow_meetings", {}),
            (r"(pending|baqi).*(task|kaam)|mere.*task",
             "projects", {}),
            (r"(pending|baqi).*(reply|jawab)|reply.*pending",
             "workflow_pending_replies", {}),
            (r"(notification|alert).*(dekho|check|show)",
             "notifications", {}),
            (r"(summary|khulasa).*(communication|message|aaj)",
             "workflow_summary", {}),
        ]
        for pattern, action, args in routes:
            if re.search(pattern, t):
                if action == "messages":
                    return {"action": action,
                            "result": self.messages(args["platform"])}
                if action == "projects":
                    return {"action": action,
                            "result": {"projects": self.projects.list(),
                                       "summary":
                                       self.projects.summary()}}
                if action == "notifications":
                    return {"action": action, "result": {
                        "items": self.notifications.list()}}
                return {"action": action,
                        "result": getattr(self, action)()}
        return {"action": None,
                "note": "workstation command samajh nahi aya; aam "
                        "brain handle karega"}
