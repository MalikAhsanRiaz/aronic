"""Configurable AI providers with graceful fallback.

A provider is a callable ``(prompt, context) -> str``. ProviderChain tries
them in order (e.g. Gemini cloud, then local Ollama qwen3:8b, then demo),
records health, and never hides which provider answered.
"""
from __future__ import annotations
import time

PREFERRED_OLLAMA_MODEL = "qwen3:8b"
FAST_OLLAMA_MODELS = ("llama3.2:1b", "qwen2.5:1.5b", "llama3.2:latest", "qwen2.5:3b")

def _norm_model(name):
    n = str(name or "").strip().lower()
    return n[:-7] if n.endswith(":latest") else n

def pick_ollama_model(available, saved=""):
    # Purani saved setting jo installed nahi, kabhi select nahi hogi.
    names = [str(n) for n in (available or []) if n]
    by_norm = {}
    for n in names:
        by_norm.setdefault(_norm_model(n), n)
    for want in (PREFERRED_OLLAMA_MODEL, saved) + FAST_OLLAMA_MODELS:
        hit = by_norm.get(_norm_model(want))
        if hit:
            return hit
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
from urllib.parse import urlparse as _urlparse

import ipaddress as _ipaddr, re as _re

def _parse_base_url(u):
    """Base URL safai: userinfo/query/fragment/.. /control char nahi,
    port asal range mein. Warna None (fail-closed)."""
    u = str(u or '').strip().rstrip('/')
    if not u or len(u) > 200 or _re.search(r"[\s\\\x00-\x1f\x7f]", u):
        return None, None
    try:
        x = _urlparse(u)
        port = x.port  # ghalat port par ValueError
    except ValueError:
        return None, None
    if (not x.hostname or x.username or x.password or x.query
            or x.fragment or ".." in x.path.split("/")
            or (port is not None and not 1 <= port <= 65535)):
        return None, None
    return u, x

def _is_private_host(host):
    """Loopback/private/link-local/reserved — IP ki har shakal mein
    (2130706433, 0x7f000001, 0177.0.0.1 bhi loopback hain)."""
    h = str(host or '').strip().lower().rstrip('.')
    if h in ('localhost',) or h.endswith(('.localhost', '.local',
                                          '.internal', '.home.arpa')):
        return True
    try:
        ip = _ipaddr.ip_address(h)
    except ValueError:
        # Sirf number/hex wala host resolver IP samajh sakta hai.
        if _re.fullmatch(r"(0x[0-9a-f]+|\d+)(\.(0x[0-9a-f]+|\d+))*", h):
            return True
        return False  # aam hostname; DNS rebinding yahan nahi rukta
    if isinstance(ip, _ipaddr.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return not ip.is_global

def _valid_ollama_url(u):
    u, x = _parse_base_url(u)
    if not u:
        return None
    return u if x.scheme == 'http' and x.hostname in (
        '127.0.0.1', 'localhost', '::1') else None

def _valid_cloud_url(u):
    u, x = _parse_base_url(u)
    if not u:
        return None
    # Cloud key Authorization header mein jati hai: private/metadata
    # (169.254.169.254) ya LAN host par kabhi na bhejo (SSRF + key leak).
    return u if x.scheme == 'https' and not _is_private_host(
        x.hostname) else None

class _NoRedirect(_urlreq.HTTPRedirectHandler):
    # Redirect par Authorization doosray host tak ja sakta tha;
    # provider ko seedha jawab dena chahiye, redirect nahi.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

_OPENER = _urlreq.build_opener(_NoRedirect)
_MAX_RESPONSE = 2_000_000

def _read_json(resp):
    raw = resp.read(_MAX_RESPONSE + 1)
    if len(raw) > _MAX_RESPONSE:
        raise ValueError("provider jawab bohat bara hai")
    return _json.loads(raw.decode("utf-8") or "{}")

COST_DISCLOSURE = ("Cloud provider istemal par provider apni fees/limits "
    "laga sakta hai. Local Ollama mode mein data PC se bahir nahi jata "
    "aur koi per-request fees nahi.")

class ProviderRegistry:
    """Configurable providers. Keys come from env/keyring, never config."""
    def __init__(self, config=None, http=None, environ=None, credential_store=None):
        self.config = {"mode": "local", "provider": "ollama",
                       "model": PREFERRED_OLLAMA_MODEL, "timeout": 30,
                       "ollama_url": "http://127.0.0.1:11434",
                       "cloud_url": "https://api.openai.com/v1",
                       "retries": 2}
        if config:
            cfg={k:v for k,v in config.items() if k in self.config}
            # Persisted config bhi validate ho — kharab URL default par wapis.
            if cfg.get('mode') not in ('local','cloud'): cfg.pop('mode',None)
            if 'ollama_url' in cfg:
                v=_valid_ollama_url(cfg['ollama_url'])
                if v: cfg['ollama_url']=v[:200]
                else: cfg.pop('ollama_url')
            if 'cloud_url' in cfg:
                v=_valid_cloud_url(cfg['cloud_url'])
                if v: cfg['cloud_url']=v[:200]
                else: cfg.pop('cloud_url')
            if 'provider' in cfg: cfg['provider']=str(cfg['provider'])[:40] or 'ollama'
            if 'model' in cfg: cfg['model']=str(cfg['model'])[:80] or PREFERRED_OLLAMA_MODEL
            try: cfg['timeout']=max(1,min(300,int(cfg.get('timeout',30))))
            except Exception: cfg['timeout']=30
            try: cfg['retries']=max(0,min(5,int(cfg.get('retries',2))))
            except Exception: cfg['retries']=2
            self.config.update(cfg)
        self.http = http; self.environ = environ if environ is not None else _os.environ
        self.credential_store = credential_store
    def cloud_key(self):
        key = self.environ.get("ARONIC_CLOUD_API_KEY", "")
        if not key and self.credential_store is not None:
            try:
                key = self.credential_store.get("cloud_api_key") or ""
            except Exception:
                key = ""
        return key
    def public_config(self):
        return {**self.config, "cost_disclosure": COST_DISCLOSURE,
                "cloud_key_configured": bool(self.cloud_key()),
                "local_privacy": self.config["mode"] == "local"}
    def switch(self, mode=None, provider=None, model=None, timeout=None, cloud_url=None, ollama_url=None, retries=None):
        new=dict(self.config)  # pehle sab validate, phir apply
        if mode is not None:
            if mode not in ("local", "cloud"):
                raise ValueError("mode local ya cloud ho")
            new["mode"] = mode
            new["provider"] = "ollama" if mode == "local" else (provider or "cloud")
        if provider: new["provider"] = str(provider)[:40]
        if model: new["model"] = str(model)[:80]
        if timeout is not None:
            new["timeout"] = max(1, min(300, int(timeout)))
        if cloud_url:
            u=_valid_cloud_url(cloud_url)
            if not u: raise ValueError("cloud URL https ho")
            new["cloud_url"]=u[:200]
        if ollama_url:
            u=_valid_ollama_url(ollama_url)
            if not u: raise ValueError("Ollama URL local ho")
            new["ollama_url"]=u[:200]
        if retries is not None:
            new["retries"]=max(0,min(5,int(retries)))
        self.config=new
        return self.public_config()
    def _get(self, url):
        if self.http: return self.http("GET", url, timeout=self.config["timeout"])
        req = _urlreq.Request(url, headers={"Accept": "application/json"})
        with _OPENER.open(req, timeout=self.config["timeout"]) as r:
            return r.status, _read_json(r)
    def test_connection(self):
        if self.config["mode"] == "local":
            try:
                status, data = self._get(self.config["ollama_url"] + "/api/tags")
                models = [m.get("name") for m in data.get("models", []) if isinstance(m, dict) and m.get("name")]
                return {"ok": status == 200, "provider": "ollama",
                        "model": pick_ollama_model(models, self.config["model"]),
                        "models": models, "cost_disclosure": COST_DISCLOSURE}
            except Exception as exc:
                return {"ok": False, "provider": "ollama",
                        "error": "%s: %s" % (type(exc).__name__, exc)}
        if not self.cloud_key():
            return {"ok": False, "provider": self.config["provider"],
                    "error": "cloud API key configured nahi (env/keyring)",
                    "cost_disclosure": COST_DISCLOSURE}
        try:
            status,data=self._cloud("GET","/models")
            models=[m.get("id") for m in data.get("data",[]) if isinstance(m,dict)]
            return {"ok":status==200,"provider":self.config["provider"],
                    "models":models,"model":self.config["model"],
                    "cost_disclosure":COST_DISCLOSURE}
        except Exception as exc:
            return {"ok":False,"provider":self.config["provider"],
                    "error":"%s: %s"%(type(exc).__name__,exc),
                    "cost_disclosure":COST_DISCLOSURE}
    def _cloud(self, method, path, payload=None):
        key=self.cloud_key()
        if not key: raise PermissionError("cloud API key configured nahi")
        if self.http:
            return self.http(method,self.config["cloud_url"]+path,
                timeout=self.config["timeout"],json=payload,
                headers={"Authorization":"Bearer "+key})
        data=_json.dumps(payload).encode() if payload is not None else None
        # DNS rebinding guard: host resolve+validate, connection usi
        # public IP par pin, TLS hostname asal host se verify. Redirect
        # follow nahi hota (Authorization kahin aur na jaye).
        from .netguard import pinned_request
        status, _hdrs, raw = pinned_request(
            method, self.config["cloud_url"]+path,
            headers={"Authorization":"Bearer "+key,
                     "Content-Type":"application/json"},
            body=data, timeout=self.config["timeout"],
            max_bytes=_MAX_RESPONSE)
        return status, _json.loads(raw.decode("utf-8") or "{}")
    def models(self):
        if self.config["mode"]=="local":
            t=self.test_connection(); return {"ok":t.get("ok",False),"models":t.get("models",[]),
                "selected":t.get("model",""),"error":t.get("error",""),
                "install":"Ollama install karke: ollama pull "+PREFERRED_OLLAMA_MODEL}
        t=self.test_connection(); return {"ok":t.get("ok",False),"models":t.get("models",[]),
            "selected":self.config["model"],"error":t.get("error",""),
            "cost_disclosure":COST_DISCLOSURE}
    def ask(self, prompt, *, cloud_consent=False):
        """Local first. Local fail par cloud sirf explicit consent se."""
        prompt=str(prompt or "").strip()
        if not prompt: raise ValueError("prompt khaali hai")
        if self.config["mode"]=="local":
            try:
                detected = self.test_connection()
                if detected.get("models"):
                    self.config["model"] = pick_ollama_model(
                        detected["models"], self.config["model"])
                elif detected.get("error"):
                    raise RuntimeError(detected["error"])
                else:
                    raise RuntimeError(
                        "Ollama chal raha hai lekin model koi nahi — "
                        "ollama pull " + PREFERRED_OLLAMA_MODEL)
            except RuntimeError as exc:
                if not cloud_consent:
                    return {"ok":False,"provider":"ollama",
                        "needs_cloud_consent":True,
                        "error":"Local AI fail: %s. Cloud istemal "
                        "karun? Pehle ijazat do."%exc,
                        "cost_disclosure":COST_DISCLOSURE}
            except Exception:
                pass
            try:
                if self.http:
                    status,data=self.http("POST",self.config["ollama_url"]+"/api/generate",
                        timeout=self.config["timeout"],json={"model":self.config["model"],"prompt":prompt,"stream":False})
                else:
                    req=_urlreq.Request(self.config["ollama_url"]+"/api/generate",
                        data=_json.dumps({"model":self.config["model"],"prompt":prompt,"stream":False}).encode(),
                        headers={"Content-Type":"application/json"})
                    with _OPENER.open(req,timeout=self.config["timeout"]) as r:
                        status,data=r.status,_read_json(r)
                if status!=200: raise RuntimeError("Ollama HTTP %s"%status)
                return {"ok":True,"provider":"ollama","model":self.config["model"],
                        "reply":str(data.get("response","")),"usage":data.get("eval_count")}
            except Exception as exc:
                if not cloud_consent:
                    return {"ok":False,"provider":"ollama","needs_cloud_consent":True,
                        "error":"Local AI fail: %s. Cloud istemal karun? Pehle ijazat do."%exc,
                        "cost_disclosure":COST_DISCLOSURE}
        # cloud explicit mode ya consent
        last=None
        for attempt in range(self.config.get("retries",2)+1):
            try:
                status,data=self._cloud("POST","/chat/completions",
                    {"model":self.config["model"],"messages":[{"role":"user","content":prompt}]})
                if status>=500 and attempt<self.config.get("retries",2): continue
                if status!=200: raise RuntimeError("cloud HTTP %s"%status)
                reply=data["choices"][0]["message"]["content"]
                return {"ok":True,"provider":self.config["provider"],"model":self.config["model"],
                        "reply":str(reply),"usage":data.get("usage"),
                        "cost_disclosure":COST_DISCLOSURE}
            except Exception as exc: last=exc
        return {"ok":False,"provider":self.config["provider"],
                "error":"%s: %s"%(type(last).__name__,last),
                "cost_disclosure":COST_DISCLOSURE}
    def diagnostics(self):
        return {"config":self.public_config(),"test":self.test_connection(),
                "privacy":"Local mode mein cloud par data nahi jata; fail par pehle ijazat mangi jati hai."}
    def guard_local(self, destination):
        """Local mode must never silently send data to cloud."""
        if self.config["mode"] == "local" and destination == "cloud":
            raise PermissionError(
                "local mode mein data cloud par nahi bheja jayega; "
                "pehle khud cloud mode chuno")
        return True
