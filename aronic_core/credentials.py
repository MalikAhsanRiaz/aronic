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

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import tempfile
import threading


def app_data_dir():
    """Stable user-profile folder: reinstall/CLEAN-OLD se nahi hatta.

    Windows: %APPDATA%\ARONIC AI, baqi: ~/.aronic-ai.
    ARONIC_DATA_DIR override tests/portable ke liye hai.
    """
    override = os.environ.get("ARONIC_DATA_DIR")
    if override:
        return override
    appdata = os.environ.get("APPDATA")
    if appdata:
        return os.path.join(appdata, "ARONIC AI")
    return os.path.join(os.path.expanduser("~"), ".aronic-ai")


def _dpapi(data, protect):
    """Windows DPAPI (user account se bandha) — sirf win32 par."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    src = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    dst = Blob()
    fn = (ctypes.windll.crypt32.CryptProtectData if protect
          else ctypes.windll.crypt32.CryptUnprotectData)
    if not fn(ctypes.byref(src), None, None, None, None, 0,
              ctypes.byref(dst)):
        raise OSError("DPAPI fail")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(dst.pbData)


class _Vault:
    """Keyring na ho to encrypted local vault (plaintext kabhi nahi).

    Windows par DPAPI; baqi jagah random key file (0600) se
    HMAC-SHA256 keystream + authentication tag. File profile
    folder mein hai, app folder/reinstall se alag.
    """

    def __init__(self, folder):
        self.folder = folder
        self.path = os.path.join(folder, "credentials.vault.json")
        self._lock = threading.Lock()

    def _key(self):
        path = os.path.join(self.folder, "credentials.key")
        try:
            with open(path, "rb") as fh:
                key = fh.read()
            if len(key) >= 32:
                return key[:32]
        except OSError:
            pass
        os.makedirs(self.folder, exist_ok=True)
        key = secrets.token_bytes(32)
        fd, tmp = tempfile.mkstemp(dir=self.folder, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(key)
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return key

    def _crypt(self, name, data, protect):
        if sys.platform == "win32":
            return _dpapi(data, protect)
        key = self._key()
        if protect:
            nonce = secrets.token_bytes(16)
            stream = b""
            counter = 0
            while len(stream) < len(data):
                stream += hmac.new(
                    key, nonce + name.encode() + counter.to_bytes(4, "big"),
                    hashlib.sha256).digest()
                counter += 1
            cipher = bytes(a ^ b for a, b in zip(data, stream))
            tag = hmac.new(key, nonce + name.encode() + cipher,
                           hashlib.sha256).digest()
            return nonce + tag + cipher
        nonce, tag, cipher = data[:16], data[16:48], data[48:]
        expect = hmac.new(key, nonce + name.encode() + cipher,
                          hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expect):
            raise ValueError("vault kharab hai")
        stream = b""
        counter = 0
        while len(stream) < len(cipher):
            stream += hmac.new(
                key, nonce + name.encode() + counter.to_bytes(4, "big"),
                hashlib.sha256).digest()
            counter += 1
        return bytes(a ^ b for a, b in zip(cipher, stream))

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
            items = data.get("items") if isinstance(data, dict) else None
            return dict(items) if isinstance(items, dict) else {}
        except Exception:
            return {}

    def _save(self, items):
        os.makedirs(self.folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.folder, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"version": 1, "items": items}, fh)
                fh.flush()
                os.fsync(fh.fileno())
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def get(self, name):
        raw = self._load().get(name)
        if not raw:
            return None
        try:
            return self._crypt(name, base64.b64decode(raw), False).decode()
        except Exception:
            return None

    def set(self, name, value):
        with self._lock:
            items = self._load()
            items[name] = base64.b64encode(
                self._crypt(name, str(value).encode(), True)).decode()
            self._save(items)

    def delete(self, name):
        with self._lock:
            items = self._load()
            if items.pop(name, None) is not None:
                self._save(items)

_UNSET = object()


class CredentialStore:
    def __init__(self, service: str = "ARONIC AI",
                 keyring_module=_UNSET, environ=None, vault_dir=_UNSET,
                 **aliases):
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
        # Asal app mein vault hamesha profile folder mein; tests mein
        # keyring_module=None ka matlab jaan boojh kar koi persistence
        # nahi (warna test asal ghar mein likh deta).
        if vault_dir is _UNSET:
            vault_dir = (app_data_dir()
                         if keyring_module is _UNSET else None)
        self._vault = _Vault(vault_dir) if vault_dir else None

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

    def persistent_available(self) -> bool:
        """Restart ke baad bhi key milegi? Keyring ya vault, koi ek."""
        return self.available() or self._vault is not None

    def storage_backend(self) -> str:
        return "os_keyring" if self.available() else (
            "encrypted_vault" if self._vault is not None else "none")

    def get(self, name: str) -> str | None:
        """Env, phir keyring, phir encrypted vault."""
        value = self._environ.get(self.env_var(name))
        if value:
            return value
        if self.available():
            try:
                got = self._keyring.get_password(self.service, name)
                if got:
                    return got
            except Exception:
                pass
        if self._vault is not None:
            return self._vault.get(name)
        return None

    def _require_keyring(self):
        if not self.available():
            raise RuntimeError(
                "OS keyring is not available (install the 'keyring' "
                "package); refusing to store credentials in plaintext. "
                "Set the ARONIC_<NAME> environment variable instead.")
        return self._keyring

    def set(self, name: str, value: str) -> None:
        """Keyring pehle; na ho to encrypted vault. Plaintext kabhi nahi.

        Pehle keyring bundle na ho to key sirf session memory mein
        rehti thi aur har restart par dobara configure karna parta
        tha — vault wahi khaami band karta hai.
        """
        if self.available():
            try:
                self._keyring.set_password(self.service, name, value)
                return
            except Exception:
                pass  # backend hai magar kaam nahi kar raha: vault
        if self._vault is not None:
            self._vault.set(name, value)
            return
        self._require_keyring()

    def delete(self, name: str) -> None:
        """Keyring aur vault dono se hatao. Env kabhi nahi badalta."""
        done = False
        if self.available() and hasattr(self._keyring, "delete_password"):
            try:
                self._keyring.delete_password(self.service, name)
                done = True
            except Exception:
                pass
        if self._vault is not None:
            self._vault.delete(name)
            done = True
        if not done:
            self._require_keyring()
