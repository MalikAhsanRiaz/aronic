"""Professional-edition hardening helpers (stdlib only).

Credential migration, remote-session handling, conversation
summarization and honest readiness reporting.  Secrets are never
returned by migration/status helpers and never written to plaintext
files: the OS keyring (via credentials.CredentialStore) is the only
persistent home, otherwise migration reports ``pending`` and the
caller keeps the existing copy instead of losing it.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import time

# localStorage keys that hold secrets and must never sit in the
# plaintext settings backup again.
SECRET_SETTING_KEYS = {
    "aronic-gemini-key": "gemini_api_keys",
}
_SECRET_HINT = re.compile(r"(api[-_]?key|secret|token|password|passwd)",
                          re.IGNORECASE)


def is_secret_setting(key) -> bool:
    key = str(key or "")
    if key in SECRET_SETTING_KEYS:
        return True
    # aronic-gemini-key-index / cooldowns are bookkeeping, not secrets.
    if key.endswith(("-index", "-cooldowns", "-reply-cache")):
        return False
    return bool(_SECRET_HINT.search(key))


def strip_secret_settings(items):
    """Return (clean_items, removed_key_names) without secret values."""
    clean, removed = {}, []
    for key, value in dict(items or {}).items():
        if is_secret_setting(key):
            removed.append(str(key))
        else:
            clean[key] = value
    return clean, removed


def migrate_secret_settings(items, store):
    """Move secret settings into the credential store.

    Returns a report with counts only -- never secret values.  When
    the keyring is unavailable nothing is deleted anywhere; the
    report says ``pending`` so the caller keeps the old copy.
    """
    items = dict(items or {})
    found = {k: v for k, v in items.items()
             if k in SECRET_SETTING_KEYS and isinstance(v, str) and v.strip()}
    if not found:
        return {"ok": True, "migrated": 0, "pending": 0,
                "keyring_available": bool(store and store.persistent_available())}
    if not store or not store.persistent_available():
        return {"ok": False, "migrated": 0, "pending": len(found),
                "keyring_available": False,
                "note": "Koi mehfooz jagah available nahi; keys purani jagah "
                        "mehfooz hain, plaintext backup mein nahi jayengi. "
                        "baad mein migration hoga."}
    migrated = 0
    for key, value in found.items():
        store.set(SECRET_SETTING_KEYS[key], value.strip())
        migrated += 1
    return {"ok": True, "migrated": migrated, "pending": 0,
            "keyring_available": True,
            "note": "Keys mehfooz jagah (keyring/vault) chali gayin; browser aur "
                    "plaintext backup se hata di gayin."}


class RemoteSessions:
    """Short-lived, hashed, revocable sessions for LAN remote access.

    The raw token only ever lives in the client's HttpOnly cookie;
    the server stores its SHA-256 hash with an expiry.
    """

    def __init__(self, ttl_seconds=8 * 3600):
        self.ttl = max(60, int(ttl_seconds))
        self._sessions = {}  # hash -> expires_at

    @staticmethod
    def _hash(token):
        return hashlib.sha256(str(token).encode("utf-8")).hexdigest()

    def issue(self):
        token = secrets.token_urlsafe(32)
        self._sessions[self._hash(token)] = time.time() + self.ttl
        return token

    def valid(self, token):
        if not token:
            return False
        expires = self._sessions.get(self._hash(token))
        if not expires:
            return False
        if expires <= time.time():
            self._sessions.pop(self._hash(token), None)
            return False
        return True

    def revoke(self, token):
        return self._sessions.pop(self._hash(token), None) is not None

    def revoke_all(self):
        count = len(self._sessions)
        self._sessions.clear()
        return count

    def active(self):
        now = time.time()
        self._sessions = {k: v for k, v in self._sessions.items()
                          if v > now}
        return len(self._sessions)


def summarize_conversation(messages, max_points=6):
    """Extractive summary: no invented facts, secret lines dropped."""
    points = []
    seen = set()
    for msg in messages or []:
        if isinstance(msg, dict):
            role = str(msg.get("role") or msg.get("from") or "")
            text = str(msg.get("text") or msg.get("content") or "")
        else:
            role, text = "", str(msg)
        text = " ".join(text.split()).strip()
        if len(text) < 12 or _SECRET_HINT.search(text):
            continue
        norm = text.casefold()
        if norm in seen:
            continue
        seen.add(norm)
        points.append({"role": role or "note", "text": text[:240]})
    # Keep the most recent points; older context matters less.
    points = points[-max(1, int(max_points)):]
    return {"ok": True, "points": points, "count": len(points),
            "method": "extractive (koi fact invent nahi hota)"}


def readiness(*, lan, tls, keyring_available, sessions_active=0):
    """Honest remote/security readiness -- no fake green ticks."""
    warnings = []
    if lan and not tls:
        warnings.append(
            "LAN remote HTTP par hai; PIN aur data WiFi par saaf ja "
            "sakte hain. --tls-cert/--tls-key do ya Tailscale use karo.")
    if not keyring_available:
        warnings.append(
            "OS keyring available nahi; API keys keyring mein migrate "
            "nahi hongi (pip install keyring).")
    return {
        "ok": True,
        "edition": "professional",
        "remote": {"lan": bool(lan), "tls": bool(tls),
                   "auth": "PIN + hashed session cookie" if lan
                           else "local only (127.0.0.1)",
                   "sessions_active": int(sessions_active)},
        "credentials": {"keyring_available": bool(keyring_available),
                        "plaintext_backup_secrets": False},
        "warnings": warnings,
    }
