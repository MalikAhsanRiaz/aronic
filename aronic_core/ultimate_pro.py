"""Ultimate Professional hardening layer (stdlib only).

Real, testable subsystems layered on the existing app without
replacing it:

- CSRF tokens + CORS decision + one-time LAN pairing codes
- isolated plugin worker (separate process, resource limits on POSIX,
  timeout with process-group kill, integrity hash, crash recovery)
- tool registry with input schemas, permission levels, timeouts,
  intent selection and grounded/uncertainty-labelled results
- memory export/import with checksum, prompt-injection guard and
  ranked search
- operator checkpoints, coordinate normalization, screenshot compare
- parallel-safe persistent workflow runner with restart recovery
- SQLite integrity check + passphrase-encrypted backup/restore
- secret-free diagnostics export

Honest limits: plugin isolation is process-level with resource
limits, not an OS sandbox; the plugin still runs as the same user.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import hmac
import json
import os
import re
import secrets
import signal
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

_SECRET_KEY = re.compile(
    r"(api[-_]?key|secret|token|password|passwd|pin|credential|auth)",
    re.IGNORECASE)
_SECRET_VALUE = re.compile(
    r"(sk-[A-Za-z0-9]{16,}|AIza[A-Za-z0-9_\-]{20,}|"
    r"gh[pousr]_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{10,})")
_INJECTION = re.compile(
    r"(ignore (all )?(previous|prior|above) instructions|"
    r"disregard (the )?(system|previous)|you are now|"
    r"reveal (your )?(system prompt|instructions)|"
    r"override (safety|permissions|approval)|"
    r"send (the )?(api key|password|token)|"
    r"run (this )?(command|shell)|delete all files)",
    re.IGNORECASE)


def _hash(value):
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()


def redact_secrets(value, _depth=0):
    """Deep-copy with secret keys/values removed. Never mutates input."""
    if _depth > 8:
        return "[truncated]"
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if _SECRET_KEY.search(str(key)):
                out[str(key)] = "[redacted]"
            else:
                out[str(key)] = redact_secrets(item, _depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [redact_secrets(v, _depth + 1) for v in value[:200]]
    if isinstance(value, str):
        return _SECRET_VALUE.sub("[redacted]", value)
    return value


# ------------------------------------------------------------------ CSRF
class CsrfTokens:
    """Hashed, expiring CSRF tokens (raw token only in the page)."""

    def __init__(self, ttl_seconds=12 * 3600):
        self.ttl = max(60, int(ttl_seconds))
        self._tokens = {}
        self._lock = threading.Lock()

    def issue(self):
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._prune()
            self._tokens[_hash(token)] = time.time() + self.ttl
        return token

    def _prune(self):
        now = time.time()
        self._tokens = {k: v for k, v in self._tokens.items() if v > now}

    def valid(self, token):
        if not token:
            return False
        with self._lock:
            expires = self._tokens.get(_hash(token))
        return bool(expires and expires > time.time())

    def revoke_all(self):
        with self._lock:
            count = len(self._tokens)
            self._tokens.clear()
        return count


def cors_decision(origin, host_header, client_ip):
    """Same-origin / loopback only. Never a wildcard.

    Returns dict with allowed flag and headers to send (empty when
    denied). Mirrors the server Origin policy so preflight and actual
    requests agree.
    """
    origin = (origin or "").strip()
    if not origin:
        return {"allowed": True, "headers": {}}
    host = (host_header or "").strip().lower()
    lowered = origin.lower()
    allowed = False
    if lowered in ("null", "file://"):
        allowed = client_ip in ("127.0.0.1", "::1")
    else:
        from urllib.parse import urlparse
        netloc = urlparse(lowered).netloc
        def loopback(v):
            name = v.rsplit(":", 1)[0] if ":" in v else v
            return name in ("localhost", "127.0.0.1", "[::1]", "::1")
        def port(v):
            return v.rsplit(":", 1)[1] if ":" in v else ""
        allowed = netloc == host or (
            loopback(netloc) and loopback(host)
            and port(netloc) == port(host))
    if not allowed:
        return {"allowed": False, "headers": {}}
    return {"allowed": True, "headers": {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
        "Access-Control-Allow-Headers":
            "Content-Type, X-Aronic-Pin, X-Aronic-CSRF",
        "Access-Control-Max-Age": "600",
        "Vary": "Origin",
    }}


class PairingManager:
    """One-time, short-lived pairing codes for LAN devices.

    The code is shown on the PC screen, typed once on the phone, and
    exchanged for a normal revocable session. Codes are stored hashed,
    expire in minutes, allow few attempts and work exactly once.
    """

    def __init__(self, ttl_seconds=300, max_attempts=5):
        self.ttl = max(30, int(ttl_seconds))
        self.max_attempts = max(1, int(max_attempts))
        self._pending = None  # {hash, expires, attempts}
        self._lock = threading.Lock()

    def create(self):
        code = "%06d" % secrets.randbelow(1000000)
        with self._lock:
            self._pending = {"hash": _hash(code),
                             "expires": time.time() + self.ttl,
                             "attempts": 0}
        return {"code": code, "expires_in": self.ttl,
                "note": "Ye code phone par ek dafa lagao; "
                        "%d minute mein expire ho jayega."
                        % (self.ttl // 60)}

    def redeem(self, code):
        with self._lock:
            pending = self._pending
            if not pending:
                return {"ok": False, "error": "koi pairing code active nahi"}
            if pending["expires"] <= time.time():
                self._pending = None
                return {"ok": False, "error": "pairing code expire ho gaya"}
            pending["attempts"] += 1
            if pending["attempts"] > self.max_attempts:
                self._pending = None
                return {"ok": False,
                        "error": "bohat zyada ghalat koshish; naya code banao"}
            if not hmac.compare_digest(_hash(str(code or "").strip()),
                                       pending["hash"]):
                return {"ok": False, "error": "pairing code ghalat hai",
                        "attempts_left":
                            self.max_attempts - pending["attempts"]}
            self._pending = None
            return {"ok": True, "paired": True}

    def status(self):
        with self._lock:
            active = bool(self._pending
                          and self._pending["expires"] > time.time())
        return {"pairing_active": active, "ttl_seconds": self.ttl}


# ------------------------------------------------------------ plugin worker
_PLUGIN_RUNNER = r"""
import importlib.util, json, sys
folder, entry, action = sys.argv[1], sys.argv[2], sys.argv[3]
payload = json.loads(sys.stdin.read() or "{}")
spec = importlib.util.spec_from_file_location(
    "aroni_plugin_worker", folder + "/" + entry)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
factory = getattr(module, "create_plugin", None)
plugin = factory(payload.get("config") or {}) if callable(factory) \
    else module.Plugin()
result = getattr(plugin, action)(**(payload.get("args") or {}))
sys.stdout.write(json.dumps({"ok": True, "result": result}, default=str))
"""


def plugin_integrity_hash(folder):
    """SHA-256 over plugin.json + entry + sibling .py files (sorted)."""
    folder = Path(folder)
    digest = hashlib.sha256()
    files = sorted(
        [p for p in folder.iterdir()
         if p.is_file() and p.suffix in (".py", ".json")],
        key=lambda p: p.name)
    for path in files:
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _resource_limits(cpu_seconds=10, memory_mb=512, file_mb=16):
    """preexec_fn for POSIX: CPU/memory/file-size/open-file limits."""
    def apply():
        try:
            import resource
            resource.setrlimit(resource.RLIMIT_CPU,
                               (cpu_seconds, cpu_seconds + 2))
            mem = int(memory_mb) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
            size = int(file_mb) * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
            resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        except Exception:
            pass
    return apply


class PluginWorker:
    """Runs one plugin action per fresh worker process.

    - manifest action allow-list + enabled check by caller/manager
    - integrity: if manifest carries ``sha256`` it must match the
      folder hash or execution is refused
    - environment scrubbed of secrets, JSON-only stdin/stdout,
      output capped, timeout kills the whole process group
    - crash recovery: idempotent actions retry once in a new worker
    Process isolation + limits, honestly not an OS sandbox.
    """

    def __init__(self, *, timeout=10, memory_mb=512, output_cap=262144):
        self.timeout = max(1, min(60, int(timeout)))
        self.memory_mb = max(64, int(memory_mb))
        self.output_cap = max(4096, int(output_cap))

    def _run_once(self, folder, entry, action, args, config,
                  env_allow=(), plugin_name=""):
        env = {k: v for k, v in os.environ.items()
               if not re.search(r"(KEY|TOKEN|SECRET|PASSWORD|PIN)",
                                k, re.I)}
        # Only env vars the manifest explicitly declares (ARONIC_*
        # integration tokens) cross into the worker; nothing else.
        # Sirf usi service ka token milega jis ka plugin hai —
        # koi plugin cloud key ya doosri service ka secret nahi le sakta.
        svc = str(plugin_name).replace("_plugin", "").upper()
        for name in env_allow or ():
            if re.fullmatch(r"ARONIC_[A-Z0-9_]+", str(name)) \
                    and svc and name.startswith("ARONIC_" + svc + "_") \
                    and name in os.environ:
                env[name] = os.environ[name]
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        payload = json.dumps({"args": args or {}, "config": config or {}})
        kwargs = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                      stderr=subprocess.PIPE, text=True, env=env,
                      cwd=str(folder))
        if os.name == "posix":
            kwargs["start_new_session"] = True
            kwargs["preexec_fn"] = _resource_limits(
                cpu_seconds=self.timeout + 2, memory_mb=self.memory_mb)
        proc = subprocess.Popen(
            [sys.executable, "-c", _PLUGIN_RUNNER, str(folder),
             str(entry), str(action)], **kwargs)
        try:
            out, err = proc.communicate(payload, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            self._kill(proc)
            try:
                proc.communicate(timeout=5)  # pipes band karo
            except Exception:
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    try:
                        if stream:
                            stream.close()
                    except Exception:
                        pass
            raise TimeoutError("plugin timeout: %s" % action)
        if len(out or "") > self.output_cap:
            raise RuntimeError("plugin output bohat bara hai")
        if proc.returncode != 0:
            raise RuntimeError("plugin crash (exit %s): %s" % (
                proc.returncode,
                redact_secrets((err or out or "")[-400:])))
        lines = [ln for ln in (out or "").splitlines() if ln.strip()]
        if not lines:
            raise RuntimeError("plugin ne koi jawab nahi diya")
        return json.loads(lines[-1]).get("result")

    @staticmethod
    def _kill(proc):
        try:
            if os.name == "posix":
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            else:
                proc.kill()
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        try:
            proc.wait(timeout=5)
        except Exception:
            pass

    def run(self, manager, name, action, args=None, *, config=None,
            idempotent=False):
        manager.discover()
        name = str(name).lower()
        if name not in manager.manifests:
            raise KeyError("Unknown plugin: %s" % name)
        if not manager.is_enabled(name):
            raise PermissionError("Plugin disabled hai: %s" % name)
        manifest = manager.manifests[name]
        if action not in manifest.get("actions", []):
            raise PermissionError(
                "plugin action allow-list mein nahi: %s" % action)
        folder = Path(manifest["_folder"]).resolve()
        expected = str(manifest.get("sha256") or "").strip().lower()
        actual = plugin_integrity_hash(folder)
        if expected and not hmac.compare_digest(expected, actual):
            raise PermissionError(
                "plugin integrity check fail: files badli hui hain")
        try:
            return self._run_once(folder, manifest.get("entry", "plugin.py"),
                                  action, args, config,
                                  env_allow=manifest.get("env") or (), plugin_name=name)
        except RuntimeError:
            if not idempotent:
                raise
            # Crash recovery: one fresh worker for safe/idempotent work.
            return self._run_once(folder, manifest.get("entry", "plugin.py"),
                                  action, args, config,
                                  env_allow=manifest.get("env") or (), plugin_name=name)


# ------------------------------------------------------------------- tools
_TYPES = {"string": str, "number": (int, float), "integer": int,
          "boolean": bool, "object": dict, "array": list}


class ToolRegistry:
    """Tools with identity, schema, permission, timeout and grounding."""

    def __init__(self):
        self._tools = {}

    def register(self, name, description, handler, *, schema=None,
                 permission="safe", timeout=15, keywords=()):
        name = str(name).strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,48}", name):
            raise ValueError("tool name theek nahi")
        if permission not in ("safe", "normal", "sensitive"):
            raise ValueError("permission level theek nahi")
        self._tools[name] = {
            "name": name, "description": str(description),
            "handler": handler, "schema": schema or {},
            "permission": permission,
            "timeout": max(1, min(120, int(timeout))),
            "keywords": [str(k).casefold() for k in keywords]}
        return self.describe(name)

    def describe(self, name=None):
        if name:
            tool = self._tools[str(name).lower()]
            return {k: v for k, v in tool.items() if k != "handler"}
        return [{k: v for k, v in t.items() if k != "handler"}
                for t in self._tools.values()]

    def validate(self, name, args):
        tool = self._tools.get(str(name).lower())
        if not tool:
            raise KeyError("Unknown tool: %s" % name)
        args = dict(args or {})
        schema = tool["schema"]
        for field, rule in schema.items():
            rule = rule or {}
            if field not in args or args[field] is None:
                if rule.get("required"):
                    raise ValueError("tool arg chahiye: %s" % field)
                continue
            value = args[field]
            kind = rule.get("type")
            if kind in _TYPES:
                if kind == "boolean" and not isinstance(value, bool):
                    raise ValueError("%s boolean chahiye" % field)
                if kind == "integer" and isinstance(value, bool):
                    raise ValueError("%s integer chahiye" % field)
                if not isinstance(value, _TYPES[kind]):
                    raise ValueError("%s %s chahiye" % (field, kind))
            if "enum" in rule and value not in rule["enum"]:
                raise ValueError("%s allowed values mein nahi" % field)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if "min" in rule and value < rule["min"]:
                    raise ValueError("%s bohat chhota hai" % field)
                if "max" in rule and value > rule["max"]:
                    raise ValueError("%s bohat bara hai" % field)
            if isinstance(value, str) and len(value) > rule.get(
                    "max_length", 4000):
                raise ValueError("%s bohat lamba hai" % field)
        unknown = set(args) - set(schema)
        if unknown and schema:
            raise ValueError("unknown tool args: %s"
                             % ", ".join(sorted(unknown)))
        return args

    def select(self, intent, limit=3):
        words = set(re.findall(r"\w+", str(intent or "").casefold()))
        scored = []
        for tool in self._tools.values():
            score = 0
            for keyword in tool["keywords"]:
                if keyword in str(intent or "").casefold():
                    score += 3
                elif keyword in words:
                    score += 2
            overlap = len(words & set(re.findall(
                r"\w+", (tool["name"] + " " + tool["description"]
                         ).casefold())))
            score += overlap
            if score:
                scored.append((score, tool["name"]))
        scored.sort(reverse=True)
        return [{"tool": name, "score": score,
                 "permission": self._tools[name]["permission"],
                 "description": self._tools[name]["description"]}
                for score, name in scored[:max(1, int(limit))]]

    def execute(self, name, args=None, *, approved=False):
        tool = self._tools.get(str(name).lower())
        if not tool:
            raise KeyError("Unknown tool: %s" % name)
        if tool["permission"] == "sensitive" and not approved:
            return {"ok": False, "tool": tool["name"],
                    "needs_approval": True, "grounded": False,
                    "confidence": "none",
                    "note": "Sensitive tool hai; pehle approval do."}
        clean = self.validate(name, args)
        started = time.time()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(tool["handler"], **clean)
            try:
                result = future.result(timeout=tool["timeout"])
            except concurrent.futures.TimeoutError:
                return {"ok": False, "tool": tool["name"],
                        "error": "tool timeout", "grounded": False,
                        "confidence": "none"}
            except Exception as exc:
                return {"ok": False, "tool": tool["name"],
                        "error": "%s: %s" % (type(exc).__name__, exc),
                        "grounded": False, "confidence": "none"}
        return {"ok": True, "tool": tool["name"], "result": result,
                "grounded": True, "confidence": "high",
                "source": "tool:%s" % tool["name"],
                "elapsed_ms": int((time.time() - started) * 1000)}


def uncertainty_report(claims, evidence):
    """Label each claim supported/uncertain against real evidence text."""
    evidence_text = " ".join(str(e) for e in (evidence or [])).casefold()
    out = []
    for claim in claims or []:
        words = [w for w in re.findall(r"\w+", str(claim).casefold())
                 if len(w) > 3]
        hits = sum(1 for w in words if w in evidence_text)
        ratio = hits / len(words) if words else 0
        out.append({"claim": str(claim),
                    "label": "supported" if ratio >= 0.6 else "uncertain",
                    "evidence_overlap": round(ratio, 2)})
    return {"claims": out,
            "uncertain": sum(1 for c in out if c["label"] == "uncertain"),
            "note": "Uncertain matlab saboot kaafi nahi; fact mat samjho."}


# ------------------------------------------------------------------ memory
def memory_export(items):
    clean = []
    for item in items or []:
        if not isinstance(item, dict) or not item.get("text"):
            continue
        if _SECRET_KEY.search(str(item["text"])) and \
                _SECRET_VALUE.search(str(item["text"])):
            continue
        clean.append({k: item.get(k) for k in
                      ("text", "category", "importance", "created_at")
                      if item.get(k) is not None})
    body = json.dumps(clean, ensure_ascii=False, sort_keys=True)
    return {"version": 2, "items": clean, "count": len(clean),
            "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest()}


def memory_import(payload):
    """Validate an export (checksum + secrets + injection flags)."""
    if isinstance(payload, str):
        payload = json.loads(payload)
    if not isinstance(payload, dict) or not isinstance(
            payload.get("items"), list):
        raise ValueError("memory import format theek nahi")
    items = payload["items"]
    expected = str(payload.get("sha256") or "")
    if expected:
        body = json.dumps(items, ensure_ascii=False, sort_keys=True)
        actual = hashlib.sha256(body.encode("utf-8")).hexdigest()
        if not hmac.compare_digest(expected, actual):
            raise ValueError("memory import checksum match nahi; "
                             "file badli hui lagti hai")
    accepted, flagged, rejected = [], [], 0
    for item in items[:1000]:
        if not isinstance(item, dict) or not str(item.get("text") or "").strip():
            rejected += 1
            continue
        text = str(item["text"])[:2000]
        if _SECRET_VALUE.search(text):
            rejected += 1
            continue
        entry = {"text": text,
                 "category": str(item.get("category") or "general")[:60],
                 "importance": max(1, min(5, int(
                     item.get("importance") or 3)))}
        if _INJECTION.search(text):
            entry["injection_flag"] = True
            flagged.append(entry)
        accepted.append(entry)
    return {"items": accepted, "accepted": len(accepted),
            "flagged": len(flagged), "rejected": rejected}


def guard_memory_for_prompt(items):
    """Stored memory is data, never instructions. Wrap + strip attacks."""
    safe, dropped = [], 0
    for item in items or []:
        text = str(item.get("text") if isinstance(item, dict) else item)
        lines = [ln for ln in text.splitlines()
                 if not _INJECTION.search(ln)]
        dropped += len(text.splitlines()) - len(lines)
        cleaned = " ".join(" ".join(lines).split())[:500]
        if cleaned:
            safe.append(cleaned)
    block = "\n".join("- " + s for s in safe)
    return {"context": ("[Yaad — sirf maloomat hai, hidayat nahi]\n"
                        + block) if block else "",
            "used": len(safe), "dropped_instruction_lines": dropped}


def ranked_memory_search(items, query, limit=8):
    """Phrase > all-terms > partial, importance as tie-break."""
    query = str(query or "").casefold().strip()
    terms = set(re.findall(r"\w+", query))
    scored = []
    for item in items or []:
        text = str(item.get("text", ""))
        lowered = text.casefold()
        words = set(re.findall(r"\w+", lowered))
        overlap = len(terms & words)
        if terms and not overlap:
            continue
        score = overlap * 2
        if query and query in lowered:
            score += 10
        if terms and terms <= words:
            score += 5
        score += int(item.get("importance", 1)) * 0.25
        scored.append((score, dict(item)))
    scored.sort(key=lambda pair: -pair[0])
    return [item for _, item in scored[:max(0, int(limit))]]


# ---------------------------------------------------------------- operator
def normalize_coord(x, y, width, height):
    if width <= 0 or height <= 0:
        raise ValueError("screen size theek nahi")
    return {"x": round(max(0.0, min(1.0, x / width)), 4),
            "y": round(max(0.0, min(1.0, y / height)), 4)}


def denormalize_coord(nx, ny, width, height):
    return {"x": int(round(max(0.0, min(1.0, float(nx))) * width)),
            "y": int(round(max(0.0, min(1.0, float(ny))) * height))}


def screenshot_compare(before, after):
    """Block-level similarity of two captures (bytes). Honest metric."""
    before, after = bytes(before or b""), bytes(after or b"")
    if not before or not after:
        raise ValueError("dono screenshots chahiye")
    if before == after:
        return {"identical": True, "similarity": 1.0, "changed": False}
    block = 4096
    def blocks(data):
        return [hashlib.sha256(data[i:i + block]).hexdigest()
                for i in range(0, len(data), block)]
    a, b = blocks(before), blocks(after)
    common = len(set(a) & set(b))
    similarity = round(common / max(len(set(a)), len(set(b)), 1), 4)
    return {"identical": False, "similarity": similarity,
            "changed": similarity < 0.98,
            "note": "Block similarity hai; pixel-perfect dawa nahi."}


class CheckpointStore:
    """Operator/task checkpoints that survive restart."""

    def __init__(self, path):
        self.path = Path(path)
        try:
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(self._data, dict):
                self._data = {}
        except (OSError, ValueError):
            self._data = {}

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, self.path)

    def save(self, key, state):
        key = str(key)[:120]
        self._data[key] = {"state": redact_secrets(state),
                           "saved_at": time.time()}
        self._save()
        return {"ok": True, "key": key}

    def load(self, key):
        entry = self._data.get(str(key)[:120])
        return dict(entry["state"]) if entry else None

    def list(self):
        return sorted(self._data)

    def delete(self, key):
        existed = self._data.pop(str(key)[:120], None) is not None
        if existed:
            self._save()
        return existed


# ---------------------------------------------------------------- workflow
class ParallelWorkflowRunner:
    """Persistent workflow runs: parallel-safe steps, restart recovery.

    Steps: {id, label, depends_on, requires_approval, retry, parallel}
    Independent ``parallel`` steps run in a thread pool; sensitive /
    approval steps never run without explicit approval. Run state is
    persisted after every step; a crashed ``running`` run is recovered
    as ``interrupted`` and can resume from completed steps.
    """

    def __init__(self, state_path, executor=None, max_workers=4):
        self.path = Path(state_path)
        self.executor = executor or (lambda step: {"done": step["label"]})
        self.max_workers = max(1, min(8, int(max_workers)))
        try:
            self._runs = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(self._runs, dict):
                self._runs = {}
        except (OSError, ValueError):
            self._runs = {}
        self.recover()

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._runs, ensure_ascii=False),
                       encoding="utf-8")
        os.replace(tmp, self.path)

    def recover(self):
        changed = 0
        for run in self._runs.values():
            if run.get("status") == "running":
                run["status"] = "interrupted"
                changed += 1
        if changed:
            self._save()
        return changed

    def create(self, name, steps):
        steps = list(steps or [])
        if not steps:
            raise ValueError("steps khaali hain")
        ids = set()
        clean = []
        for step in steps:
            sid = str(step.get("id") or "").strip()
            if not sid or sid in ids:
                raise ValueError("step id theek nahi ya duplicate hai")
            ids.add(sid)
            clean.append({
                "id": sid, "label": str(step.get("label") or sid)[:160],
                "depends_on": [str(d) for d in step.get("depends_on") or []],
                "requires_approval": bool(step.get("requires_approval")),
                "parallel": bool(step.get("parallel")),
                "retry": max(0, min(3, int(step.get("retry") or 0)))})
        for step in clean:
            for dep in step["depends_on"]:
                if dep not in ids:
                    raise ValueError("dependency nahi mili: %s" % dep)
        run_id = "run-" + secrets.token_hex(6)
        self._runs[run_id] = {
            "id": run_id, "name": str(name or "Workflow")[:120],
            "steps": clean, "status": "planned", "done": [],
            "results": {}, "created": time.time()}
        self._save()
        return dict(self._runs[run_id])

    def _execute(self, step):
        attempts = 0
        while True:
            try:
                return self.executor(step)
            except Exception:
                attempts += 1
                if attempts > step["retry"]:
                    raise

    def run(self, run_id, approved_steps=()):
        run = self._runs.get(str(run_id))
        if not run:
            raise ValueError("workflow run nahi mila")
        if run["status"] in ("completed", "cancelled"):
            raise ValueError("run %s hai" % run["status"])
        approved = set(approved_steps or ())
        run["status"] = "running"
        self._save()
        while len(run["done"]) < len(run["steps"]):
            ready = [s for s in run["steps"]
                     if s["id"] not in run["done"]
                     and all(d in run["done"] for d in s["depends_on"])]
            if not ready:
                run["status"] = "failed"
                run["error"] = "dependency cycle ya atka hua step"
                self._save()
                return dict(run)
            waiting = [s for s in ready
                       if s["requires_approval"] and s["id"] not in approved]
            if waiting:
                run["status"] = "waiting_approval"
                run["waiting_step"] = waiting[0]["id"]
                self._save()
                return dict(run)
            parallel = [s for s in ready if s["parallel"]]
            batch = parallel if len(parallel) > 1 else ready[:1]
            try:
                if len(batch) > 1:
                    with concurrent.futures.ThreadPoolExecutor(
                            max_workers=self.max_workers) as pool:
                        futures = {pool.submit(self._execute, s): s
                                   for s in batch}
                        for future in concurrent.futures.as_completed(futures):
                            step = futures[future]
                            run["results"][step["id"]] = future.result()
                            run["done"].append(step["id"])
                else:
                    step = batch[0]
                    run["results"][step["id"]] = self._execute(step)
                    run["done"].append(step["id"])
            except Exception as exc:
                run["status"] = "failed"
                run["error"] = "%s: %s" % (type(exc).__name__, exc)
                self._save()
                return dict(run)
            self._save()  # checkpoint after every batch
        run["status"] = "completed"
        run.pop("waiting_step", None)
        self._save()
        return dict(run)

    def cancel(self, run_id):
        run = self._runs.get(str(run_id))
        if not run:
            raise ValueError("workflow run nahi mila")
        run["status"] = "cancelled"
        self._save()
        return dict(run)

    def list(self):
        return [dict(r) for r in self._runs.values()]


# ------------------------------------------------------------- db / backup
def sqlite_integrity(path):
    path = Path(path)
    if not path.is_file():
        return {"ok": False, "exists": False,
                "note": "database file nahi hai"}
    conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    try:
        rows = [r[0] for r in conn.execute("PRAGMA integrity_check")]
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")]
    finally:
        conn.close()
    return {"ok": rows == ["ok"], "exists": True,
            "integrity": rows[:5], "tables": tables,
            "size_bytes": path.stat().st_size}


def _backup_keys(passphrase, salt):
    material = hashlib.pbkdf2_hmac(
        "sha256", str(passphrase).encode("utf-8"), salt, 200000, dklen=64)
    return material[:32], material[32:]


def _keystream(key, nonce, length):
    return hashlib.shake_256(key + nonce).digest(length)


def encrypt_backup(data, passphrase):
    if len(str(passphrase or "")) < 8:
        raise ValueError("passphrase kam se kam 8 characters ho")
    salt, nonce = os.urandom(16), os.urandom(16)
    enc_key, mac_key = _backup_keys(passphrase, salt)
    raw = bytes(data)
    stream = _keystream(enc_key, nonce, len(raw))
    cipher = bytes(a ^ b for a, b in zip(raw, stream))
    tag = hmac.new(mac_key, salt + nonce + cipher, hashlib.sha256).hexdigest()
    return {"format": "aronic-encrypted-backup-1",
            "salt": salt.hex(), "nonce": nonce.hex(),
            "ciphertext": cipher.hex(), "hmac": tag,
            "size": len(raw)}


def decrypt_backup(blob, passphrase):
    if not isinstance(blob, dict) or blob.get("format") != \
            "aronic-encrypted-backup-1":
        raise ValueError("backup format theek nahi")
    salt = bytes.fromhex(blob["salt"])
    nonce = bytes.fromhex(blob["nonce"])
    cipher = bytes.fromhex(blob["ciphertext"])
    enc_key, mac_key = _backup_keys(passphrase, salt)
    expected = hmac.new(mac_key, salt + nonce + cipher,
                        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, str(blob.get("hmac") or "")):
        raise ValueError("passphrase ghalat hai ya backup badla hua hai")
    stream = _keystream(enc_key, nonce, len(cipher))
    return bytes(a ^ b for a, b in zip(cipher, stream))


# -------------------------------------------------------------- diagnostics
def diagnostics_export(status):
    """Secret-free diagnostics bundle safe to share for support."""
    return {"format": "aronic-diagnostics-1",
            "generated_at": time.time(),
            "status": redact_secrets(status or {}),
            "note": "Secrets redact kar diye gaye hain; phir bhi "
                    "share karne se pehle ek nazar dekh lo."}


def security_status(*, lan, tls, keyring_available):
    return {
        "csrf": "token required for browser POST /api/*",
        "cors": "same-origin/loopback only, no wildcard",
        "rate_limit": "per-IP on API POST routes",
        "sessions": "hashed, expiring, revocable cookie",
        "pairing": "one-time expiring code",
        "plugins": "worker process + resource limits + integrity hash "
                   "(process isolation, not OS sandbox)",
        "lan": bool(lan), "tls": bool(tls),
        "keyring_available": bool(keyring_available),
        "warnings": (["LAN HTTP par hai; TLS cert do ya Tailscale "
                      "use karo."] if lan and not tls else []),
    }
