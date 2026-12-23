"""Configurable AI providers with graceful fallback (V4).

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
