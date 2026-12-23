"""User-controlled preference memory persisted as JSON.

``remember``/``recall``/``forget``/``all`` over a single JSON object at
*path* (parent dirs created on first write, atomic replace).  Keys that
look like secrets -- containing key/token/secret/password/pin -- are
refused with ValueError: secrets belong in credentials.CredentialStore,
never in preference memory.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

_SECRET_HINTS = ("key", "token", "secret", "password", "pin")


def _check_key(key: str) -> str:
    key = str(key)
    if any(hint in key.lower() for hint in _SECRET_HINTS):
        raise ValueError(
            f"refusing to store secret-like key {key!r} in preference "
            "memory; use the credential store instead")
    return key


class PreferenceMemory:
    def __init__(self, path):
        self.path = Path(path)
        self._data: dict = {}
        if self.path.is_file():
            try:
                loaded = json.loads(
                    self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self._data = loaded
            except (OSError, json.JSONDecodeError):
                self._data = {}  # corrupt file: start clean, don't crash

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent),
                                   suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def remember(self, key: str, value):
        """Store *value* under *key* and persist; returns the value."""
        self._data[_check_key(key)] = value
        self._save()
        return value

    def recall(self, key: str, default=None):
        return self._data.get(_check_key(key), default)

    def forget(self, key: str) -> bool:
        """Remove *key*; True if it existed."""
        key = _check_key(key)
        if key not in self._data:
            return False
        del self._data[key]
        self._save()
        return True

    def all(self) -> dict:
        return dict(self._data)
