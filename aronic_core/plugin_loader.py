"""Local plugin discovery for ARONIC AI.

Plugins live in a local ``plugins/<name>/`` folder with ``plugin.json``
(name, version, api_version, actions, permissions, entry) and a Python
entry file exposing ``create_plugin(config)`` or ``Plugin`` class.
Only folders inside the configured plugins directory are loaded, actions
must be allow-listed in the manifest, and enable/disable state persists
in ``plugins-state.json`` beside them. Plugin code NEVER runs in this
process: ``load`` only validates the manifest/integrity, and ``invoke``
runs each action in an isolated worker process (resource limits,
timeout, scrubbed environment — see ultimate_pro.PluginWorker). That is
process isolation, honestly not an OS sandbox.
"""
from __future__ import annotations
import json, re
from pathlib import Path
from .plugins import PluginRegistry

API_VERSION = 1
_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{1,40}$")
_ACTION = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
_PERMISSION = re.compile(r"^[a-z][a-z0-9_.-]{0,60}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SECRET_KEY = re.compile(r"(key|token|secret|password|passwd|credential)", re.I)

def _has_secret_key(obj, depth=0):
    # Nested config {"a": {"api_key": ...}} bhi plaintext state mein
    # nahi jana chahiye — sirf top-level check bypass ho jata tha.
    if depth > 6:
        return True
    if isinstance(obj, dict):
        return any(_SECRET_KEY.search(str(k)) or _has_secret_key(v, depth + 1)
                   for k, v in obj.items())
    if isinstance(obj, (list, tuple)):
        return any(_has_secret_key(v, depth + 1) for v in obj)
    return False

class PluginManager:
    def __init__(self, plugins_dir):
        self.dir = Path(plugins_dir)
        self.registry = PluginRegistry()
        self.manifests = {}
        self.errors = {}
        self._state_path = self.dir / "plugins-state.json"
        self._state = self._load_state()
        self._loaded = set()  # validated; code runs in worker only

    def _load_state(self):
        try:
            d = json.loads(self._state_path.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_state(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        if self._state_path.is_symlink():
            # Symlink state file plugins folder se bahir likhwa sakti thi.
            raise PermissionError("plugins-state.json symlink allowed nahi")
        self._state_path.write_text(json.dumps(self._state, indent=2), encoding="utf-8")

    def discover(self):
        self.manifests, self.errors = {}, {}
        if not self.dir.is_dir():
            self.errors["_dir"] = "plugins folder nahi hai"
            return []
        for folder in sorted(self.dir.iterdir()):
            mf = folder / "plugin.json"
            if not folder.is_dir() or not mf.is_file():
                continue
            try:
                if folder.is_symlink() or mf.is_symlink():
                    raise ValueError("symlink plugin allowed nahi")
                if mf.stat().st_size > 65536:
                    raise ValueError("plugin.json bohat bara hai")
                data = json.loads(mf.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("plugin.json object ho")
                name = str(data.get("name", "")).lower()
                if not _NAME.match(name) or name != folder.name.lower():
                    raise ValueError("plugin name folder se match nahi")
                if name in self.manifests:
                    # Case-insensitive do folder ek doosray ko shadow na karen.
                    raise ValueError("plugin name duplicate hai")
                if data.get("api_version") != API_VERSION or isinstance(data.get("api_version"), bool):
                    raise ValueError("api_version compatible nahi")
                if not isinstance(data.get("actions"), list) or not all(isinstance(a, str) for a in data["actions"]):
                    raise ValueError("actions list ho")
                actions = [a.strip() for a in data["actions"] if a.strip()]
                # "_private"/"__dunder__"/"a.b" action worker mein
                # getattr se andar ki cheez bula sakta tha.
                if len(actions) > 50 or len(set(actions)) != len(actions) \
                        or not all(_ACTION.match(a) for a in actions):
                    raise ValueError("actions naam theek nahi")
                data["actions"] = actions
                perms = data.get("permissions", [])
                if not isinstance(perms, list) or len(perms) > 50 or not all(
                        isinstance(x, str) and _PERMISSION.match(x) for x in perms):
                    raise ValueError("permissions list theek nahi")
                # Env sirf apni service ka: worker bhi yahi check karta
                # hai, manifest level par bhi band karo (defense in depth).
                env = data.get("env", [])
                svc = name.replace("_plugin", "").upper()
                if not isinstance(env, list) or len(env) > 20 or not all(
                        isinstance(x, str)
                        and re.fullmatch(r"ARONIC_[A-Z0-9_]+", x)
                        and x.startswith("ARONIC_" + svc + "_") for x in env):
                    raise ValueError("env sirf apni service ka ho")
                if data.get("sha256") and not _SHA256.match(
                        str(data["sha256"]).strip().lower()):
                    raise ValueError("sha256 format theek nahi")
                for field in ("version", "description", "install"):
                    if field in data and not isinstance(data[field], str):
                        raise ValueError(field + " text ho")
                if "config_schema" in data and not isinstance(
                        data["config_schema"], dict):
                    raise ValueError("config_schema object ho")
                if not folder.resolve().is_relative_to(self.dir.resolve()):
                    raise ValueError("plugin folder bahir hai")
                if not actions:
                    raise ValueError("actions khaali hain")
                entry = str(data.get("entry", "plugin.py"))
                if Path(entry).name != entry or not entry.endswith(".py") or not (folder / entry).is_file() or (folder / entry).is_symlink():
                    raise ValueError("entry file nahi mili")
                data["_folder"] = str(folder)
                self.manifests[name] = data
            except Exception as exc:
                self.errors[folder.name] = f"{type(exc).__name__}: {exc}"
        return [self.health(n) for n in sorted(self.manifests)]

    def is_enabled(self, name):
        st = self._state.get(str(name).lower(), {})
        return bool(st.get("enabled", True)) if isinstance(st, dict) else True

    def set_enabled(self, name, enabled):
        name = str(name).lower()
        if name not in self.manifests:
            self.discover()
        if name not in self.manifests:
            raise KeyError(f"Unknown plugin: {name}")
        self._state.setdefault(name, {})["enabled"] = bool(enabled)
        self._save_state()
        if not enabled:
            self.registry.unregister(name)
            self._loaded.discard(name)
        return self.health(name)

    def set_config(self, name, config):
        name = str(name).lower()
        if not self.manifests:
            self.discover()
        if name not in self.manifests:
            raise KeyError(f"Unknown plugin: {name}")
        if not isinstance(config, dict):
            raise ValueError("config object chahiye")
        if _has_secret_key(config):
            raise ValueError("secret config mein nahi, keyring/env istemal karo")
        self._state.setdefault(name, {})["config"] = config
        self._save_state()

    def load(self, name):
        """Validate manifest + integrity. Does NOT execute plugin code."""
        name = str(name).lower()
        self.discover()  # purana manifest/integrity hash na chale
        if name not in self.manifests:
            raise KeyError(f"Unknown plugin: {name}")
        if not self.is_enabled(name):
            raise PermissionError(f"Plugin disabled hai: {name}")
        mf = self.manifests[name]
        expected = str(mf.get("sha256") or "").strip().lower()
        if expected:
            from .ultimate_pro import plugin_integrity_hash
            import hmac as _hmac
            actual = plugin_integrity_hash(Path(mf["_folder"]))
            if not _hmac.compare_digest(expected, actual):
                raise PermissionError(
                    "plugin integrity check fail: files badli hui hain")
        self._loaded.add(name)
        return self.health(name)

    def unload(self, name):
        name = str(name).lower()
        was = name in self._loaded
        self._loaded.discard(name)
        return self.registry.unregister(name) or was

    def load_all_enabled(self):
        self.discover()
        for name in list(self.manifests):
            if self.is_enabled(name):
                try:
                    self.load(name)
                except Exception as exc:
                    self.errors[name] = f"{type(exc).__name__}: {exc}"
        return self.list()

    def authorize(self, name, action, args=None, *, approved=False,
                  approval_token=None, approvals=None):
        """Central plugin permission gate — har rasta yahin se guzre.

        Manifest permissions hon to ya to user ki is-waqt ki wazeh
        approval (approved=True, sirf UI confirm se) ya exact
        plugin+action+args+permissions se bandha single-use token
        chahiye. Direct invoke se marketplace gate bypass nahi hota.
        """
        name = str(name).lower()
        if name not in self.manifests:
            self.discover()
        mf = self.manifests.get(name)
        if not mf:
            raise KeyError(f"Unknown plugin: {name}")
        perms = list(mf.get("permissions") or [])
        if not perms:
            return True
        if approval_token and approvals is not None:
            bound = {"plugin": name, "action": str(action),
                     "args": args or {}, "permissions": perms}
            if approvals.consume(approval_token, "plugin_invoke", bound):
                return True
            raise PermissionError("plugin approval token valid nahi")
        if approved:
            return True
        raise PermissionError(
            "plugin permissions ke liye approval chahiye: "
            + ", ".join(perms))

    def invoke(self, name, action, *, approved=False,
               approval_token=None, approvals=None, **kwargs):
        name = str(name).lower()
        self.load(name)
        self.authorize(name, action, kwargs, approved=approved,
                       approval_token=approval_token,
                       approvals=approvals)
        from .ultimate_pro import PluginWorker
        config = self._state.get(name, {}).get("config", {})
        return PluginWorker().run(self, name, action, kwargs,
                                  config=config)

    def health(self, name):
        name = str(name).lower()
        mf = self.manifests.get(name, {})
        loaded = name in self._loaded or self.registry.get(name) is not None
        return {"name": name, "version": mf.get("version", ""),
                "enabled": self.is_enabled(name), "loaded": loaded,
                "actions": mf.get("actions", []),
                "permissions": mf.get("permissions", []),
                "description": mf.get("description", ""),
                "id": name, "config_schema": mf.get("config_schema", {}),
                "install": mf.get("install", ""),
                "error": self.errors.get(name, ""),
                "execution": "isolated worker process",
                "status": "ok" if loaded else ("disabled" if not self.is_enabled(name) else "not_loaded")}

    def list(self):
        if not self.manifests and not self.errors and self.dir.is_dir():
            self.discover()
        return [self.health(n) for n in sorted(self.manifests)]
