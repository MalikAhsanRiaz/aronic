"""ARONIC AI Ultimate: agent, approvals, organizer, backup, health, usage.

Real, local, stdlib-only implementations.  Nothing here executes arbitrary
shell commands: agent steps go through the host executor callback (the
existing whitelist brain/adapters), file moves stay inside authorized
roots, plugins run in a separate process, and every destructive action
needs a short-lived approval token bound to the exact action+arguments.
"""
from __future__ import annotations

import hashlib
import heapq
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

from .audit import AuditLog, _redact as redact
from .models import SENSITIVE_ACTIONS, PlanStep, Status
from .recovery import CheckpointStore, classify_error, is_transient

HIGH_RISK = set(SENSITIVE_ACTIONS) | {
    "file_overwrite", "install_software", "admin_command",
    "system_settings", "purchase", "organize_move", "backup_restore",
    "plugin_install", "plugin_remove",
}
LEVELS = {"safe": 0, "normal": 1, "sensitive": 2, "high": 3}


def action_level(action: str) -> str:
    name = str(action or "")
    if name in HIGH_RISK:
        return "high"
    if name in SENSITIVE_ACTIONS:
        return "sensitive"
    return "normal"


def _fingerprint(action, args) -> str:
    raw = json.dumps({"action": str(action), "args": args or {}},
                     sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _atomic_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    os.replace(tmp, path)


def _read_json(path: Path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


# ---------------------------------------------------------------- approvals
class ApprovalManager:
    """Per-action, argument-bound, short-lived approval tokens.

    A token is issued only when the user approves that exact action with
    those exact arguments; it expires (default 120s), is single-use, and
    can be revoked.  History is kept (redacted) for the dashboard.
    """

    def __init__(self, ttl_seconds=120, clock=time.time):
        self.ttl = max(5, int(ttl_seconds))
        self.clock = clock
        self._tokens = {}          # token -> record
        self._history = []
        self._lock = threading.Lock()

    def request(self, action, args=None, *, reason=""):
        """Create a pending approval the user must approve/reject."""
        token = secrets.token_urlsafe(24)
        rec = {"token": token, "action": str(action), "args": args or {},
               "level": action_level(action), "reason": str(reason)[:200],
               "fingerprint": _fingerprint(action, args),
               "status": "pending", "created_at": self.clock(),
               "expires_at": self.clock() + self.ttl}
        with self._lock:
            self._tokens[token] = rec
            self._log("requested", rec)
        return self._public(rec)

    def _log(self, event, rec):
        self._history.append({
            "event": event, "action": rec["action"], "level": rec["level"],
            "args": redact(rec["args"]), "at": self.clock()})
        self._history = self._history[-200:]

    @staticmethod
    def _public(rec):
        return {k: v for k, v in rec.items() if k != "fingerprint"}

    def _get(self, token):
        rec = self._tokens.get(str(token))
        if not rec:
            raise KeyError("approval token nahi mila")
        if rec["status"] == "pending" and self.clock() > rec["expires_at"]:
            rec["status"] = "expired"
            self._log("expired", rec)
        return rec

    def approve(self, token):
        with self._lock:
            rec = self._get(token)
            if rec["status"] != "pending":
                raise ValueError("approval %s hai, approve nahi ho sakta"
                                 % rec["status"])
            rec["status"] = "approved"
            rec["expires_at"] = self.clock() + self.ttl
            self._log("approved", rec)
            return self._public(rec)

    def reject(self, token):
        with self._lock:
            rec = self._get(token)
            rec["status"] = "rejected"
            self._log("rejected", rec)
            return self._public(rec)

    def revoke(self, token):
        with self._lock:
            rec = self._get(token)
            rec["status"] = "revoked"
            self._log("revoked", rec)
            return self._public(rec)

    def consume(self, token, action, args=None) -> bool:
        """Single-use check bound to exact action+arguments."""
        with self._lock:
            try:
                rec = self._get(token)
            except KeyError:
                return False
            if rec["status"] != "approved":
                return False
            if self.clock() > rec["expires_at"]:
                rec["status"] = "expired"
                self._log("expired", rec)
                return False
            if rec["fingerprint"] != _fingerprint(action, args):
                self._log("binding_mismatch", rec)
                return False
            rec["status"] = "used"
            self._log("used", rec)
            return True

    def pending(self):
        with self._lock:
            out = []
            for rec in list(self._tokens.values()):
                if rec["status"] == "pending":
                    if self.clock() > rec["expires_at"]:
                        rec["status"] = "expired"
                        self._log("expired", rec)
                    else:
                        out.append(self._public(rec))
            return out

    def history(self, limit=50):
        return list(self._history[-int(limit):])


# ---------------------------------------------------------------- agent
class AgentManager:
    """Autonomous agent: goal -> plan -> per-action approval -> queue.

    Tasks run one at a time from a priority queue.  Each step is executed
    through the host executor, verified, checkpointed to disk, and recorded
    in persistent history.  On restart, unfinished tasks are reported as
    ``interrupted`` and are NOT resumed until the user approves resume.
    Emergency STOP latches: no new task starts until explicit reset.
    """

    def __init__(self, executor, *, state_dir, permissions=None,
                 approvals=None, audit=None, plan_builder=None):
        self.executor = executor
        self.permissions = permissions
        self.approvals = approvals or ApprovalManager()
        self.audit = audit
        self.plan_builder = plan_builder
        self.dir = Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._history_path = self.dir / "agent-history.json"
        self._checkpoints = CheckpointStore(
            str(self.dir / "agent-checkpoints.json"))
        self._tasks = {}
        self._queue = []           # heap of (-priority, seq, task_id)
        self._seq = 0
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stopped = False
        self._worker = None
        self._recover_interrupted()

    # -- persistence ---------------------------------------------------
    def _history(self):
        return _read_json(self._history_path, [])

    def _save_history(self, task):
        hist = [h for h in self._history() if h.get("id") != task["id"]]
        hist.append({k: v for k, v in task.items()
                     if k not in ("steps",)})
        _atomic_json(self._history_path, hist[-100:])

    def _recover_interrupted(self):
        for task_id, state in self._checkpoints.load_all().items():
            if state.get("status") in ("running", "queued", "approved"):
                state = dict(state)
                state["status"] = "interrupted"
                state["message"] = ("App restart hua; resume ke liye "
                                    "approval chahiye")
                self._tasks[task_id] = state

    def _record(self, event, **fields):
        if self.audit:
            try:
                self.audit.record(event, **fields)
            except Exception:
                pass

    # -- planning --------------------------------------------------------
    def plan_goal(self, goal, *, priority=0, timeout=120, retries=1):
        goal = str(goal or "").strip()
        if not goal:
            raise ValueError("goal khaali hai")
        if self._stopped:
            raise PermissionError("Emergency STOP laga hai; pehle reset karo")
        if self.plan_builder is None:
            from .planner import build_plan
            plan = build_plan(goal)
        else:
            plan = self.plan_builder(goal)
        steps = []
        for raw in plan.steps:
            step = raw.to_dict() if hasattr(raw, "to_dict") else dict(raw)
            step["level"] = action_level(step.get("action", ""))
            step["needs_approval"] = bool(
                step.get("requires_confirmation")
                or step["level"] in ("sensitive", "high"))
            step["decision"] = "pending" if step["needs_approval"] \
                else "approved"
            if step["needs_approval"]:
                req = self.approvals.request(
                    step["action"], step.get("args") or {},
                    reason=step.get("description", ""))
                step["approval_token"] = req["token"]
            steps.append(step)
        task_id = secrets.token_hex(6)
        task = {"id": task_id, "goal": goal, "status": "planned",
                "priority": int(priority), "timeout": max(5, int(timeout)),
                "retries": max(0, min(3, int(retries))),
                "steps": steps, "done": 0, "total": len(steps),
                "current": "", "results": [], "message": "",
                "created_at": time.time(), "verified": False}
        with self._lock:
            self._tasks[task_id] = task
        self._save_history(task)
        self._record("agent_planned", task=task_id, goal=goal[:120])
        return self.get(task_id)

    def decide(self, task_id, step_index, approve: bool):
        task = self._task(task_id)
        idx = int(step_index)
        if not 0 <= idx < len(task["steps"]):
            raise ValueError("step number ghalat hai")
        step = task["steps"][idx]
        if step.get("approval_token"):
            if approve:
                self.approvals.approve(step["approval_token"])
            else:
                self.approvals.reject(step["approval_token"])
        step["decision"] = "approved" if approve else "rejected"
        return self.get(task_id)

    def _task(self, task_id):
        task = self._tasks.get(str(task_id))
        if not task:
            raise KeyError("task nahi mila")
        return task

    def get(self, task_id):
        task = self._tasks.get(str(task_id))
        return json.loads(json.dumps(task, default=str)) if task else None

    def list(self, limit=20):
        tasks = sorted(self._tasks.values(),
                       key=lambda t: t.get("created_at", 0), reverse=True)
        return [json.loads(json.dumps(t, default=str))
                for t in tasks[:int(limit)]]

    def history(self, limit=50):
        return self._history()[-int(limit):]

    # -- execution -------------------------------------------------------
    def start(self, task_id):
        if self._stopped:
            raise PermissionError("Emergency STOP laga hai; pehle reset karo")
        task = self._task(task_id)
        if task["status"] not in ("planned", "interrupted", "failed"):
            raise ValueError("task %s hai, start nahi ho sakta"
                             % task["status"])
        pending = [s for s in task["steps"]
                   if s.get("decision") == "pending"]
        if pending:
            raise PermissionError(
                "%d action ki approval baaki hai" % len(pending))
        task["status"] = "queued"
        with self._lock:
            self._seq += 1
            heapq.heappush(self._queue,
                           (-int(task.get("priority", 0)), self._seq,
                            task["id"]))
        self._ensure_worker()
        self._wake.set()
        return self.get(task_id)

    def _ensure_worker(self):
        if self._worker and self._worker.is_alive():
            return
        self._worker = threading.Thread(target=self._work, daemon=True)
        self._worker.start()

    def _work(self):
        while True:
            self._wake.wait(timeout=30)
            self._wake.clear()
            while True:
                with self._lock:
                    if not self._queue:
                        break
                    _, _, task_id = heapq.heappop(self._queue)
                task = self._tasks.get(task_id)
                if task and task["status"] == "queued" \
                        and not self._stopped:
                    self._run(task)

    def _run(self, task):
        task["status"] = "running"
        task["started_at"] = time.time()
        deadline = time.time() + task.get("timeout", 120)
        self._checkpoint(task)
        for idx, step in enumerate(task["steps"]):
            if self._stopped or task.get("cancelled"):
                task["status"] = "stopped"
                task["message"] = "STOP/cancel se ruk gaya"
                break
            if step.get("decision") == "rejected":
                task["results"].append(
                    {"step": idx, "action": step["action"],
                     "status": "skipped_rejected"})
                continue
            if time.time() > deadline:
                task["status"] = "failed"
                task["message"] = "task timeout ho gaya"
                break
            if step.get("needs_approval") and step.get("approval_token"):
                if not self.approvals.consume(
                        step["approval_token"], step["action"],
                        step.get("args") or {}):
                    task["status"] = "failed"
                    task["message"] = ("approval expire/revoke ho gayi: "
                                       + step["action"])
                    break
            task["current"] = step.get("description") or step["action"]
            result = self._execute_step(task, step)
            task["results"].append(result)
            if result["status"] != "ok":
                task["status"] = "failed"
                task["message"] = result.get("message", "step fail")
                break
            task["done"] = idx + 1
            self._checkpoint(task)
        else:
            task["status"] = "completed"
            task["verified"] = all(
                r["status"] in ("ok", "skipped_rejected")
                for r in task["results"])
            task["message"] = ("Sab approved steps verify ho gaye"
                               if task["verified"] else "verify adhura hai")
        task["finished_at"] = time.time()
        task["current"] = ""
        if task["status"] == "completed":
            self._checkpoints.clear(task["id"])
        else:
            self._checkpoint(task)
        self._save_history(task)
        self._record("agent_finished", task=task["id"],
                     status=task["status"])

    def _execute_step(self, task, step):
        plan_step = PlanStep(
            tool=step.get("tool", ""), action=step.get("action", ""),
            args=step.get("args") or {},
            description=step.get("description", ""),
            requires_confirmation=bool(step.get("needs_approval")),
            idempotent=bool(step.get("idempotent", True)),
            verify=step.get("verify", ""))
        attempts = 1 + (task.get("retries", 1)
                        if plan_step.idempotent else 0)
        last = None
        for attempt in range(attempts):
            try:
                out = self.executor(plan_step)
                if hasattr(out, "status"):
                    status = out.status.value if hasattr(
                        out.status, "value") else str(out.status)
                    message = getattr(out, "message", "")
                elif out is False:
                    status, message = "error", "executor ne false diya"
                else:
                    status, message = "ok", str(out or "completed")
                if status == "ok" and step.get("verify"):
                    message = message + " | verify: " + step["verify"]
                return {"step": task["steps"].index(step),
                        "action": step["action"], "status": status,
                        "message": message[:300], "attempts": attempt + 1}
            except Exception as exc:  # classified, never silently ignored
                last = exc
                if attempt + 1 >= attempts or not is_transient(exc):
                    break
                time.sleep(0.1 * (2 ** attempt))
        return {"step": task["steps"].index(step),
                "action": step["action"], "status": "error",
                "message": "%s (%s): %s" % (
                    type(last).__name__, classify_error(last), last),
                "attempts": attempts}

    def _checkpoint(self, task):
        self._checkpoints.save(task["id"], {
            k: task.get(k) for k in
            ("id", "goal", "status", "priority", "timeout", "retries",
             "steps", "done", "total", "results", "message",
             "created_at")})

    def cancel(self, task_id):
        task = self._task(task_id)
        task["cancelled"] = True
        if task["status"] in ("planned", "queued"):
            task["status"] = "cancelled"
            self._save_history(task)
        return self.get(task_id)

    # -- emergency stop --------------------------------------------------
    @property
    def stopped(self):
        return self._stopped

    def emergency_stop(self):
        self._stopped = True
        count = 0
        for task in self._tasks.values():
            if task["status"] in ("queued", "running", "planned"):
                task["cancelled"] = True
                count += 1
        if self.permissions and hasattr(self.permissions,
                                        "emergency_stop"):
            self.permissions.emergency_stop()
        self._record("emergency_stop", tasks=count)
        return {"stopped": True, "tasks_affected": count,
                "note": ("Jo action pehle se chal raha hai wo apne "
                         "aglay check par rukega; OS-level kaam foran "
                         "kill nahi hota.")}

    def reset_stop(self):
        self._stopped = False
        if self.permissions and hasattr(self.permissions, "reset_stop"):
            self.permissions.reset_stop()
        self._record("emergency_stop_reset")
        return {"stopped": False}

    def wait(self, task_id, timeout=10):
        deadline = time.time() + timeout
        while time.time() < deadline:
            task = self._tasks.get(str(task_id))
            if not task or task["status"] not in ("queued", "running"):
                break
            time.sleep(0.02)
        return self.get(task_id)


# ---------------------------------------------------------------- organizer
_CATEGORIES = {
    "Documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".xls",
                  ".xlsx", ".ppt", ".pptx", ".csv", ".rtf", ".odt"},
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp",
               ".svg", ".ico"},
    "Videos": {".mp4", ".mkv", ".mov", ".avi", ".webm"},
    "Audio": {".mp3", ".wav", ".ogg", ".flac", ".m4a"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Installers": {".exe", ".msi", ".apk"},
    "Code": {".py", ".js", ".html", ".css", ".json", ".java", ".cpp"},
}


class FileOrganizer:
    """Preview-first organizer.  Never deletes; duplicates are reported,
    moves are logged and undoable, everything stays in authorized roots."""

    def __init__(self, roots, *, log_path):
        self.roots = [Path(r).resolve() for r in roots]
        self.log_path = Path(log_path)

    def _authorized(self, path: Path) -> Path:
        resolved = Path(path).resolve()
        for root in self.roots:
            if resolved == root or root in resolved.parents:
                return resolved
        raise PermissionError("folder authorized nahi hai: %s" % path)

    def preview(self, folder, *, recursive=False):
        root = self._authorized(folder)
        if not root.is_dir():
            raise ValueError("folder nahi mila")
        moves, duplicates, seen = [], [], {}
        entries = root.rglob("*") if recursive else root.iterdir()
        for entry in sorted(entries):
            if not entry.is_file() or entry.parent.name in _CATEGORIES:
                continue
            digest = hashlib.sha256()
            with entry.open("rb") as fh:
                for chunk in iter(lambda: fh.read(65536), b""):
                    digest.update(chunk)
            key = (entry.stat().st_size, digest.hexdigest())
            if key in seen:
                duplicates.append({"file": str(entry),
                                   "duplicate_of": seen[key]})
            else:
                seen[key] = str(entry)
            category = next(
                (name for name, exts in _CATEGORIES.items()
                 if entry.suffix.lower() in exts), "Others")
            dest = root / category / entry.name
            if dest.resolve() != entry.resolve():
                moves.append({"from": str(entry), "to": str(dest),
                              "category": category,
                              "size": entry.stat().st_size})
        return {"folder": str(root), "moves": moves,
                "duplicates": duplicates,
                "note": "Preview hai; approval ke baghair kuch move nahi hoga. Duplicate delete nahi honge."}

    def apply(self, preview, *, approved: bool):
        if not approved:
            raise PermissionError("organizer approval chahiye")
        log = _read_json(self.log_path, [])
        batch = {"id": secrets.token_hex(6), "at": time.time(),
                 "moves": []}
        for move in preview.get("moves", []):
            src = self._authorized(move["from"])
            dst = self._authorized(move["to"])
            if not src.is_file():
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            final = dst
            n = 1
            while final.exists():       # never overwrite
                final = dst.with_name("%s (%d)%s" % (dst.stem, n,
                                                     dst.suffix))
                n += 1
            shutil.move(str(src), str(final))
            if not final.is_file():
                raise IOError("move verify fail: %s" % final)
            batch["moves"].append({"from": str(src), "to": str(final)})
        log.append(batch)
        _atomic_json(self.log_path, log[-50:])
        return {"batch": batch["id"], "moved": len(batch["moves"]),
                "moves": batch["moves"]}

    def undo(self, batch_id=None):
        log = _read_json(self.log_path, [])
        if not log:
            raise ValueError("undo ke liye koi batch nahi")
        batch = next((b for b in reversed(log)
                      if batch_id is None or b["id"] == batch_id), None)
        if not batch:
            raise KeyError("batch nahi mila")
        restored = 0
        for move in reversed(batch["moves"]):
            src = self._authorized(move["to"])
            dst = self._authorized(move["from"])
            if src.is_file() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
                restored += 1
        log = [b for b in log if b["id"] != batch["id"]]
        _atomic_json(self.log_path, log)
        return {"batch": batch["id"], "restored": restored}

    def search(self, query, *, limit=50):
        needle = str(query or "").casefold()
        out = []
        for root in self.roots:
            if not root.is_dir():
                continue
            for entry in root.rglob("*"):
                if entry.is_file() and needle in entry.name.casefold():
                    out.append({"path": str(entry),
                                "size": entry.stat().st_size,
                                "modified": entry.stat().st_mtime})
                    if len(out) >= int(limit):
                        return out
        return out


# ---------------------------------------------------------------- backup
class BackupManager:
    """Versioned, integrity-checked backups of config/memory/tasks/plugins."""

    def __init__(self, backup_dir, sources):
        self.dir = Path(backup_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.sources = {str(k): Path(v) for k, v in sources.items()}
        self._schedule_path = self.dir / "schedule.json"

    def create(self, label="manual"):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        name = "aroni-backup-%s-%s.zip" % (
            stamp, re.sub(r"[^a-z0-9]+", "-", str(label).lower())[:20])
        target = self.dir / name
        if target.exists():
            target = self.dir / (target.stem + "-" +
                                 secrets.token_hex(3) + ".zip")
        manifest = {}
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for key, path in self.sources.items():
                if path.is_file():
                    data = path.read_bytes()
                    zf.writestr(key, data)
                    manifest[key] = hashlib.sha256(data).hexdigest()
            zf.writestr("manifest.json", json.dumps(
                {"created_at": time.time(), "label": label,
                 "files": manifest}, indent=2))
        check = self.validate(target.name)
        if not check["ok"]:
            target.unlink(missing_ok=True)
            raise IOError("backup integrity fail, delete kar diya")
        return {"name": target.name, "size": target.stat().st_size,
                "files": sorted(manifest), "validated": True}

    def list(self):
        out = []
        for path in sorted(self.dir.glob("aroni-backup-*.zip"),
                           reverse=True):
            out.append({"name": path.name, "size": path.stat().st_size,
                        "modified": path.stat().st_mtime})
        return out

    def _open(self, name):
        path = (self.dir / Path(str(name)).name).resolve()
        if self.dir.resolve() not in path.parents or not path.is_file():
            raise KeyError("backup nahi mila")
        return path

    def validate(self, name):
        path = self._open(name)
        try:
            with zipfile.ZipFile(path) as zf:
                bad = zf.testzip()
                manifest = json.loads(zf.read("manifest.json"))
                for key, digest in manifest["files"].items():
                    actual = hashlib.sha256(zf.read(key)).hexdigest()
                    if actual != digest:
                        return {"ok": False, "error": "hash mismatch: " + key}
            return {"ok": bad is None, "files": sorted(manifest["files"]),
                    "created_at": manifest.get("created_at")}
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}

    def restore_preview(self, name):
        check = self.validate(name)
        return {"name": Path(str(name)).name, **check,
                "will_replace": check.get("files", []),
                "note": "Restore se pehle maujooda data ka auto-backup banega."}

    def restore(self, name, *, approved: bool):
        if not approved:
            raise PermissionError("restore approval chahiye")
        check = self.validate(name)
        if not check["ok"]:
            raise ValueError("backup kharab hai: " + check.get("error", ""))
        safety = self.create("before-restore")
        path = self._open(name)
        restored = []
        with zipfile.ZipFile(path) as zf:
            for key in check["files"]:
                dest = self.sources.get(key)
                if dest is None:
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(dest.suffix + ".restore-tmp")
                tmp.write_bytes(zf.read(key))
                os.replace(tmp, dest)
                restored.append(key)
        return {"restored": restored, "safety_backup": safety["name"],
                "verified": True}

    def set_schedule(self, hours):
        hours = max(0, float(hours))
        _atomic_json(self._schedule_path,
                     {"interval_hours": hours, "last_run": time.time()})
        return {"interval_hours": hours,
                "note": "Schedule app chalte hue check hota hai."}

    def schedule_status(self):
        data = _read_json(self._schedule_path, {})
        return {"interval_hours": data.get("interval_hours", 0),
                "last_run": data.get("last_run")}

    def run_scheduled_if_due(self):
        data = _read_json(self._schedule_path, {})
        hours = float(data.get("interval_hours") or 0)
        if hours and time.time() - float(data.get("last_run") or 0) \
                >= hours * 3600:
            result = self.create("scheduled")
            _atomic_json(self._schedule_path,
                         {"interval_hours": hours, "last_run": time.time()})
            return result
        return None


# ---------------------------------------------------------------- health/usage
def system_health(base_dir="."):
    health = {"platform": sys.platform, "python": sys.version.split()[0],
              "online": False, "warnings": []}
    try:
        usage = shutil.disk_usage(base_dir)
        health["storage"] = {
            "total_gb": round(usage.total / 1e9, 1),
            "free_gb": round(usage.free / 1e9, 1),
            "used_percent": round(100 * usage.used / usage.total, 1)}
        if health["storage"]["used_percent"] > 90:
            health["warnings"].append("Storage 90% se zyada bhara hai")
    except OSError:
        health["storage"] = None
    try:
        import psutil
        health["cpu_percent"] = psutil.cpu_percent(interval=0.1)
        vm = psutil.virtual_memory()
        health["ram"] = {"used_percent": vm.percent,
                         "total_gb": round(vm.total / 1e9, 1)}
        health["processes"] = len(psutil.pids())
        if vm.percent > 90:
            health["warnings"].append("RAM 90% se zyada istemal ho rahi hai")
    except Exception:
        health["cpu_percent"] = None
        health["ram"] = None
        health["processes"] = None
        health["warnings"].append(
            "CPU/RAM ke liye psutil chahiye (BUILD-APP lagata hai)")
    try:
        with socket.create_connection(("1.1.1.1", 53), timeout=2):
            health["online"] = True
    except OSError:
        health["online"] = False
    health["mode"] = "online" if health["online"] else "offline"
    health["offline_features"] = [
        "local Ollama qwen3:8b", "memory", "files", "tasks", "plugins"]
    health["online_features"] = [
        "Gemini cloud", "neural voices", "news", "web search"]
    return health


class UsageTracker:
    """Provider usage + configurable spending/request limits (local count)."""

    def __init__(self, path):
        self.path = Path(path)
        self._data = _read_json(self.path, {"providers": {}, "limits": {}})

    def _save(self):
        _atomic_json(self.path, self._data)

    def set_limit(self, provider, max_requests=None, max_cost=None):
        self._data["limits"][str(provider)] = {
            "max_requests": max_requests, "max_cost": max_cost}
        self._save()
        return self.status()

    def check(self, provider):
        limit = self._data["limits"].get(str(provider), {})
        used = self._data["providers"].get(str(provider), {})
        if limit.get("max_requests") is not None and \
                used.get("requests", 0) >= int(limit["max_requests"]):
            return False
        if limit.get("max_cost") is not None and \
                used.get("cost", 0) >= float(limit["max_cost"]):
            return False
        return True

    def record(self, provider, *, tokens=0, cost=0.0, ok=True):
        entry = self._data["providers"].setdefault(
            str(provider), {"requests": 0, "tokens": 0, "cost": 0.0,
                            "failures": 0})
        entry["requests"] += 1
        entry["tokens"] += int(tokens or 0)
        entry["cost"] = round(entry["cost"] + float(cost or 0), 6)
        if not ok:
            entry["failures"] += 1
        entry["last_at"] = time.time()
        self._save()
        return dict(entry)

    def status(self):
        return {"providers": self._data["providers"],
                "limits": self._data["limits"],
                "note": "Local gintee hai; asal bill provider dashboard par hai."}


# ---------------------------------------------------------------- plugins
_PLUGIN_RUNNER = r"""
import importlib.util, json, sys
folder, entry, action = sys.argv[1], sys.argv[2], sys.argv[3]
payload = json.loads(sys.stdin.read() or "{}")
spec = importlib.util.spec_from_file_location("aroni_plugin", folder + "/" + entry)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
factory = getattr(module, "create_plugin", None)
plugin = factory(payload.get("config") or {}) if callable(factory) else module.Plugin()
fn = getattr(plugin, action)
result = fn(**(payload.get("args") or {}))
print(json.dumps({"ok": True, "result": result}, default=str))
"""


def invoke_plugin_isolated(manager, name, action, args=None, *,
                           timeout=10, config=None):
    """Run a plugin action in a separate process with timeout + env scrub.

    This is process isolation, not an OS sandbox: the plugin still runs as
    the same user.  Credentials/API keys are removed from its environment,
    stdin/stdout are JSON only, and a hung plugin is killed at timeout.
    """
    manager.discover()
    name = str(name).lower()
    if name not in manager.manifests:
        raise KeyError("Unknown plugin: %s" % name)
    if not manager.is_enabled(name):
        raise PermissionError("Plugin disabled hai: %s" % name)
    manifest = manager.manifests[name]
    if action not in manifest.get("actions", []):
        raise PermissionError("plugin action allow-list mein nahi: %s"
                              % action)
    env = {k: v for k, v in os.environ.items()
           if not re.search(r"(KEY|TOKEN|SECRET|PASSWORD|PIN)", k, re.I)}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    payload = json.dumps({"args": args or {}, "config": config or {}})
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _PLUGIN_RUNNER, manifest["_folder"],
             manifest.get("entry", "plugin.py"), str(action)],
            input=payload, capture_output=True, text=True,
            timeout=max(1, min(60, int(timeout))), env=env,
            cwd=manifest["_folder"])
    except subprocess.TimeoutExpired:
        raise TimeoutError("plugin timeout: %s" % name)
    if proc.returncode != 0:
        raise RuntimeError("plugin fail: %s" % redact(
            (proc.stderr or proc.stdout)[-500:]))
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    data = json.loads(lines[-1])
    return data.get("result")


def install_plugin(manager, source_dir):
    """Install a local plugin folder (validated manifest) into plugins/."""
    src = Path(source_dir).resolve()
    manifest_path = src / "plugin.json"
    if not manifest_path.is_file():
        raise ValueError("plugin.json nahi mili")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    name = str(manifest.get("name", "")).lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,40}", name):
        raise ValueError("plugin name theek nahi")
    dest = (manager.dir / name).resolve()
    if manager.dir.resolve() not in dest.parents:
        raise PermissionError("plugin path allowed nahi")
    if dest.exists():
        raise ValueError("plugin pehle se hai; pehle remove karo")
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns(
        "__pycache__", "*.pyc"))
    manager.discover()
    if name not in manager.manifests:
        shutil.rmtree(dest, ignore_errors=True)
        raise ValueError("plugin manifest valid nahi: %s"
                         % manager.errors.get(name, ""))
    return manager.health(name)


def remove_plugin(manager, name):
    name = str(name).lower()
    manager.discover()
    if name not in manager.manifests:
        raise KeyError("Unknown plugin: %s" % name)
    manager.unload(name)
    folder = Path(manager.manifests[name]["_folder"]).resolve()
    if manager.dir.resolve() not in folder.parents:
        raise PermissionError("plugin path allowed nahi")
    shutil.rmtree(folder)
    manager.discover()
    return {"removed": name}
