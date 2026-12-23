"""Configurable AI providers with graceful fallback.

A provider is a callable ``(prompt, context) -> str``. ProviderChain tries
them in order (e.g. Gemini cloud, then local Ollama qwen3:8b, then demo),
records health, and never hides which provider answered.
"""
from __future__ import annotations
import time

PREFERRED_OLLAMA_MODEL = "qwen3:8b"
FAST_OLLAMA_MODELS = ("llama3.2:1b", "qwen2.5:1.5b", "llama3.2:latest", "qwen2.5:3b")

def pick_ollama_model(available, saved=""):
    names = [str(n) for n in (available or []) if n]
    if PREFERRED_OLLAMA_MODEL in names:
        return PREFERRED_OLLAMA_MODEL
    if saved and saved in names:
        return saved
    for m in FAST_OLLAMA_MODELS:
        if m in names:
            return m
    return names[0] if names else ""

class ProviderChain:
    def __init__(self, providers):
        # providers: [(name, callable), ...]
        self.providers = [(str(n), fn) for n, fn in providers if callable(fn)]
        self.health = {n: {"ok": None, "failures": 0, "last_error": ""} for n, _ in self.providers}

    def ask(self, prompt, context=None):
        errors = []
        for name, fn in self.providers:
            started = time.time()
            try:
                reply = fn(prompt, context or {})
                if reply is None or str(reply).strip() == "":
                    raise ValueError("empty reply")
                self.health[name].update(ok=True, last_error="",
                                         latency_ms=int((time.time()-started)*1000))
                return {"ok": True, "provider": name, "reply": str(reply),
                        "errors": errors}
            except Exception as exc:
                self.health[name]["ok"] = False
                self.health[name]["failures"] += 1
                self.health[name]["last_error"] = f"{type(exc).__name__}: {exc}"
                errors.append({"provider": name, "error": self.health[name]["last_error"]})
        return {"ok": False, "provider": "", "reply": "", "errors": errors}

    def status(self):
        return [{"name": n, **self.health[n]} for n, _ in self.providers]

# --- Provider architecture: local-first, cloud only when chosen ---
import json as _json, os as _os, urllib.request as _urlreq

COST_DISCLOSURE = ("Cloud provider istemal par provider apni fees/limits "
    "laga sakta hai. Local Ollama mode mein data PC se bahir nahi jata "
    "aur koi per-request fees nahi.")

class ProviderRegistry:
    """Configurable providers. Keys come from env/keyring, never config."""
    def __init__(self, config=None, http=None, environ=None):
        self.config = {"mode": "local", "provider": "ollama",
                       "model": PREFERRED_OLLAMA_MODEL, "timeout": 30,
                       "ollama_url": "http://127.0.0.1:11434"}
        if config: self.config.update({k: v for k, v in config.items()
            if k in self.config})
        self.http = http; self.environ = environ if environ is not None else _os.environ
    def public_config(self):
        return {**self.config, "cost_disclosure": COST_DISCLOSURE,
                "cloud_key_configured": bool(
                    self.environ.get("ARONIC_CLOUD_API_KEY")),
                "local_privacy": self.config["mode"] == "local"}
    def switch(self, mode=None, provider=None, model=None, timeout=None):
        if mode is not None:
            if mode not in ("local", "cloud"):
                raise ValueError("mode local ya cloud ho")
            self.config["mode"] = mode
            self.config["provider"] = "ollama" if mode == "local" else (provider or "cloud")
        if provider: self.config["provider"] = str(provider)[:40]
        if model: self.config["model"] = str(model)[:80]
        if timeout is not None:
            self.config["timeout"] = max(1, min(300, int(timeout)))
        return self.public_config()
    def _get(self, url):
        if self.http: return self.http("GET", url, timeout=self.config["timeout"])
        req = _urlreq.Request(url, headers={"Accept": "application/json"})
        with _urlreq.urlopen(req, timeout=self.config["timeout"]) as r:
            return r.status, _json.loads(r.read().decode("utf-8") or "{}")
    def test_connection(self):
        if self.config["mode"] == "local":
            try:
                status, data = self._get(self.config["ollama_url"] + "/api/tags")
                models = [m.get("name") for m in data.get("models", [])]
                return {"ok": status == 200, "provider": "ollama",
                        "model": pick_ollama_model(models, self.config["model"]),
                        "models": models, "cost_disclosure": COST_DISCLOSURE}
            except Exception as exc:
                return {"ok": False, "provider": "ollama",
                        "error": "%s: %s" % (type(exc).__name__, exc)}
        if not self.environ.get("ARONIC_CLOUD_API_KEY"):
            return {"ok": False, "provider": self.config["provider"],
                    "error": "cloud API key configured nahi (env/keyring)",
                    "cost_disclosure": COST_DISCLOSURE}
        return {"ok": True, "provider": self.config["provider"],
                "note": "key configured hai; asal call par provider jawab dega",
                "cost_disclosure": COST_DISCLOSURE}
    def guard_local(self, destination):
        """Local mode must never silently send data to cloud."""
        if self.config["mode"] == "local" and destination == "cloud":
            raise PermissionError(
                "local mode mein data cloud par nahi bheja jayega; "
                "pehle khud cloud mode chuno")
        return True
