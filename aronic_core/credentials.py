"""Credential store: environment first, OS keyring second, never plaintext.

``get(name)`` looks up ``ARONIC_<NAME>`` in the environment, then the OS
keyring (the ``keyring`` package, lazy-imported).  ``set``/``delete``
only ever use the keyring; if it is unavailable they raise RuntimeError
rather than writing a secret to a plaintext file.

For tests, inject a fake keyring module (with get_password /
set_password / delete_password) as ``keyring_module`` -- passing ``None``
explicitly means "no keyring" -- and/or an ``environ`` dict.
"""
from __future__ import annotations

import os
import re

_UNSET = object()


class CredentialStore:
    def __init__(self, service: str = "ARONIC AI",
                 keyring_module=_UNSET, environ=None, **aliases):
        if "keyring" in aliases and keyring_module is _UNSET:
            keyring_module = aliases.pop("keyring")
        if "env" in aliases and environ is None:
            environ = aliases.pop("env")
        if aliases:
            raise TypeError(f"unexpected arguments: {sorted(aliases)}")
        self.service = service
        self._environ = os.environ if environ is None else environ
        if keyring_module is _UNSET:
            try:
                import keyring as _keyring  # optional dependency
                self._keyring = _keyring
            except Exception:
                self._keyring = None
        else:
            self._keyring = keyring_module

    @staticmethod
    def env_var(name: str) -> str:
        return "ARONIC_" + re.sub(r"[^A-Z0-9]+", "_",
                                   str(name).upper()).strip("_")

    def available(self) -> bool:
        """True when an OS-keyring backend is present and usable."""
        kr = self._keyring
        return bool(kr is not None
                    and hasattr(kr, "get_password")
                    and hasattr(kr, "set_password"))

    def get(self, name: str) -> str | None:
        """Env var ARONIC_<NAME> first, then keyring, else None."""
        value = self._environ.get(self.env_var(name))
        if value:
            return value
        if self.available():
            try:
                return self._keyring.get_password(self.service, name)
            except Exception:
                return None
        return None

    def _require_keyring(self):
        if not self.available():
            raise RuntimeError(
                "OS keyring is not available (install the 'keyring' "
                "package); refusing to store credentials in plaintext. "
                "Set the ARONIC_<NAME> environment variable instead.")
        return self._keyring

    def set(self, name: str, value: str) -> None:
        """Store via keyring only; RuntimeError if keyring unavailable."""
        self._require_keyring().set_password(self.service, name, value)

    def delete(self, name: str) -> None:
        """Delete from keyring; RuntimeError if keyring unavailable.

        Environment variables are never modified.
        """
        kr = self._require_keyring()
        if not hasattr(kr, "delete_password"):
            raise RuntimeError("keyring backend cannot delete passwords")
        kr.delete_password(self.service, name)
