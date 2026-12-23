"""Local plugin discovery for ARONIC AI.

Plugins live in a local ``plugins/<name>/`` folder with ``plugin.json``
(name, version, api_version, actions, permissions, entry) and a Python
entry file exposing ``create_plugin(config)`` or ``Plugin`` class.
Only folders inside the configured plugins directory are loaded, actions
must be allow-listed in the manifest, and enable/disable state persists
in ``plugins-state.json`` beside them. This is local trusted code, not a
sandbox: only install plugins you trust.
"""
from __future__ import annotations
import importlib.util, json, re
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
                if int(data.get("api_version", 0)) != API_VERSION:
                    raise ValueError("api_version compatible nahi")
                actions = [str(a) for a in data.get("actions", []) if str(a).strip()]
                if not actions:
                    raise ValueError("actions khaali hain")
                entry = str(data.get("entry", "plugin.py"))
                if Path(entry).name != entry or not (folder / entry).is_file():
                    raise ValueError("entry file nahi mili")
                data["_folder"] = str(folder)
                self.manifests[name] = data
            except Exception as exc:
                self.errors[folder.name] = f"{type(exc).__name__}: {exc}"
        return [self.health(n) for n in sorted(self.manifests)]

    def is_enabled(self, name):
        return bool(self._state.get(str(name).lower(), {}).get("enabled", True))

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
        return self.health(name)

    def set_config(self, name, config):
        name = str(name).lower()
        if not isinstance(config, dict):
            raise ValueError("config object chahiye")
        self._state.setdefault(name, {})["config"] = config
        self._save_state()

    def load(self, name):
        name = str(name).lower()
        if not self.manifests:
            self.discover()
        if name not in self.manifests:
            raise KeyError(f"Unknown plugin: {name}")
        if not self.is_enabled(name):
            raise PermissionError(f"Plugin disabled hai: {name}")
        if self.registry.get(name):
            return self.health(name)
        mf = self.manifests[name]
        entry_path = Path(mf["_folder"]) / mf.get("entry", "plugin.py")
        spec = importlib.util.spec_from_file_location(f"aronic_plugin_{name}", entry_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)  # local trusted plugin code
        config = self._state.get(name, {}).get("config", {})
        factory = getattr(module, "create_plugin", None)
        adapter = factory(config) if callable(factory) else getattr(module, "Plugin")()
        self.registry.register(name, adapter, actions=mf["actions"],
                               description=mf.get("description", ""))
        return self.health(name)

    def unload(self, name):
        return self.registry.unregister(str(name).lower())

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
        if not self.registry.get(name):
            self.load(name)
        return self.registry.invoke(name, action, **kwargs)

    def health(self, name):
        name = str(name).lower()
        mf = self.manifests.get(name, {})
        loaded = self.registry.get(name) is not None
        return {"name": name, "version": mf.get("version", ""),
                "enabled": self.is_enabled(name), "loaded": loaded,
                "actions": mf.get("actions", []),
                "permissions": mf.get("permissions", []),
                "description": mf.get("description", ""),
                "id": name, "config_schema": mf.get("config_schema", {}),
                "install": mf.get("install", ""),
                "error": self.errors.get(name, ""),
                "status": "ok" if loaded else ("disabled" if not self.is_enabled(name) else "not_loaded")}

    def list(self):
        if not self.manifests and not self.errors and self.dir.is_dir():
            self.discover()
        return [self.health(n) for n in sorted(self.manifests)]
