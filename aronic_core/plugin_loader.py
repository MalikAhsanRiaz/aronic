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
                data = json.loads(mf.read_text(encoding="utf-8"))
                name = str(data.get("name", "")).lower()
                if not _NAME.match(name) or name != folder.name.lower():
                    raise ValueError("plugin name folder se match nahi")
                if data.get("api_version") != API_VERSION or isinstance(data.get("api_version"), bool):
                    raise ValueError("api_version compatible nahi")
                if not isinstance(data.get("actions"), list) or not all(isinstance(a, str) for a in data["actions"]):
                    raise ValueError("actions list ho")
                actions = [a for a in data["actions"] if a.strip()]
                data["actions"] = actions
                if folder.is_symlink() or mf.is_symlink():
                    raise ValueError("symlink plugin allowed nahi")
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
        if any(re.search(r"(key|token|secret|password)", str(k), re.I) for k in config):
            raise ValueError("secret config mein nahi, keyring/env istemal karo")
        self._state.setdefault(name, {})["config"] = config
        self._save_state()

    def load(self, name):
        """Validate manifest + integrity. Does NOT execute plugin code."""
        name = str(name).lower()
        if not self.manifests:
            self.discover()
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

    def invoke(self, name, action, **kwargs):
        name = str(name).lower()
        self.load(name)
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
