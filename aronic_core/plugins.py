"""Explicit allow-list plugin registry; registration never imports code by name."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable

@dataclass(frozen=True)
class Plugin:
    name: str
    adapter: Any
    actions: frozenset[str]
    description: str = ""

class PluginRegistry:
    def __init__(self):
        self._plugins = {}

    def register(self, name, adapter, *, actions, description=""):
        name = str(name).strip().lower()
        if not name or not callable(getattr(adapter, "__class__", None)):
            raise ValueError("A plugin name and adapter object are required")
        allowed = frozenset(str(a).strip() for a in actions if str(a).strip())
        if not allowed: raise ValueError("At least one explicit action is required")
        if name in self._plugins: raise ValueError(f"Plugin already registered: {name}")
        self._plugins[name] = Plugin(name, adapter, allowed, str(description))
        return self._plugins[name]

    def unregister(self, name):
        return self._plugins.pop(str(name).lower(), None) is not None

    def get(self, name):
        return self._plugins.get(str(name).lower())

    def invoke(self, plugin, action, **kwargs):
        item = self.get(plugin)
        if item is None: raise KeyError(f"Unknown plugin: {plugin}")
        if action not in item.actions: raise PermissionError(f"Action not allow-listed: {action}")
        method = getattr(item.adapter, action, None)
        if not callable(method): raise AttributeError(f"Plugin action is not callable: {action}")
        return method(**kwargs)

    def list(self):
        return [{"name":p.name,"actions":sorted(p.actions),"description":p.description}
                for p in self._plugins.values()]
