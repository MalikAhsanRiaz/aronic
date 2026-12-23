"""Append-only JSONL audit log with secret redaction.

``AuditLog(path).record(event, **fields)`` appends one JSON object per
line with a UTC ISO-8601 ``timestamp`` and the ``event`` name.  Any field
whose key contains key/token/secret/password/pin (case-insensitive,
recursively in nested dicts/lists) is replaced with ``"***"`` before it
touches disk.  The file and its parent directory are created on first
record; ``recent(n)`` on a missing log returns ``[]``.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

_SECRET_HINTS = ("key", "token", "secret", "password", "pin")
REDACTED = "***"


def _redact(value, key: str = ""):
    if any(hint in key.lower() for hint in _SECRET_HINTS):
        return REDACTED
    if isinstance(value, dict):
        return {k: _redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact(v) for v in value]
    return value


class AuditLog:
    def __init__(self, path):
        self.path = Path(path)

    def record(self, event: str, **fields) -> dict:
        """Append one redacted event; returns the record written."""
        entry = {"timestamp": datetime.now(timezone.utc).isoformat(),
                 "event": str(event)}
        entry.update(_redact(fields))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False,
                                default=str) + "\n")
        return entry

    def recent(self, n: int = 20) -> list[dict]:
        """Return the last *n* records, oldest first ([] if no log)."""
        if n <= 0 or not self.path.is_file():
            return []
        records = []
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # skip a torn/foreign line, keep the rest
        return records[-n:]
