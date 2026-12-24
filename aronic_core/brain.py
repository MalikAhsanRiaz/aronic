"""AronicBrain: command -> plan -> permission gate -> adapters -> audit.

The planner, permission manager and audit log live in sibling modules
(``planner.py`` / ``permissions.py`` / ``audit.py``) and are lazy-imported
only when not injected, so this module imports and tests cleanly before
they exist.  Their exact shapes are adapted defensively:

* planner: a callable ``(command) -> Plan|dict|list[PlanStep]``, a module
  with ``plan``/``build_plan``/``make_plan``/``create_plan``/
  ``plan_command``, or a ``Planner``/``AronicPlanner`` class.
* permissions: an object with ``check``/``authorize``/``is_allowed``/
  ``can_execute`` (called with the step, and ``confirmed=`` if accepted),
  optionally ``emergency_stop()``/``stop()`` for the stop latch.
* audit: an object with ``log``/``record``/``write``/``append`` taking an
  event dict, or a plain callable taking the event dict.

If the planner is unavailable, ``handle`` returns a clear error result
and executes nothing.  If permissions/audit are unavailable, a
conservative built-in gate is used instead (sensitive actions still need
confirmation) and the gap is reported in ``warnings`` -- execution is
never silently ungated.

Execution rules: sensitive steps need ``confirmed=True`` or
``confirm_fn(step) -> True``; idempotent steps are retried once on ERROR;
execution stops after NEEDS_CONFIRMATION / DENIED / STOPPED; an emergency
stop command sets the latch and executes nothing else.
"""
from __future__ import annotations

import asyncio
import inspect
import re
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from .models import (SENSITIVE_ACTIONS, ActionResult, Plan, PlanStep,
                     Status)

_EMERGENCY_PHRASES = (
    "emergency stop", "aroni stop", "stop aroni", "aronic stop", "stop aronic", "stop everything",
    "sab rok do", "sab band karo", "ruk jao", "rukjao",
)
_SECRET_KEY = re.compile(r"(key|token|secret|password|passwd|auth|pin)",
                         re.IGNORECASE)

# Canonical action -> adapter method aliases, per tool.
_ACTION_ALIASES: dict[str, dict[str, str]] = {
    "browser": {"browser_open": "open_url", "browser_search": "open_search",
                "open": "open_url", "search": "open_search"},
    "youtube": {"youtube_search": "search", "youtube_play": "play",
                "youtube_control": "control", "open": "open"},
    "whatsapp": {"whatsapp_open": "open", "whatsapp_send": "send_message",
                 "send_message": "send_message", "send": "send_message",
                 "whatsapp_read": "read_unread", "read": "read_unread",
                 "verify": "verify"},
    "services": {"service_open": "open", "service_search": "search",
                 "service_inbox": "inbox", "email_send": "send_email",
                 "send_email": "send_email", "verify": "verify"},
    "desktop": {"open_app": "open_app", "close_app": "close_app",
                "window_control": "window_control",
                "type_text": "type_text", "click": "click",
                "scroll": "scroll", "volume": "volume",
                "brightness": "brightness"},
    "vision": {"screenshot": "capture", "screen_read": "read_text",
               "verify": "verify_after_action"},
    "files": {"file_create": "create", "file_rename": "rename",
              "file_move": "move", "file_copy": "copy",
              "file_delete": "delete", "file_search": "search",
              "file_open": "read_text"},
}
_TOOL_ALIASES = {"file": "files", "system": "desktop", "service": "services",
                 "yt": "youtube", "wa": "whatsapp"}


class _VisionTools:
    """Default vision tool: screenshot + OCR + verify in one object."""

    def __init__(self):
        from .vision import OCRAdapter, ScreenshotAdapter, verify_after_action
        self._screenshot = ScreenshotAdapter()
        self._ocr = OCRAdapter()
        self.verify_after_action = verify_after_action

    def capture(self, path: str = "screenshot.png") -> ActionResult:
        return self._screenshot.capture(path)

    def read_text(self, image_path: str = "screenshot.png") -> ActionResult:
        return self._ocr.read_text(image_path)


def _default_adapters() -> dict[str, Any]:
    from .adapters import (BrowserAdapter, DesktopAdapter, ServicesAdapter,
                           WhatsAppAdapter, YouTubeAdapter)
    adapters: dict[str, Any] = {
        "browser": BrowserAdapter(),
        "youtube": YouTubeAdapter(),
        "whatsapp": WhatsAppAdapter(),
        "services": ServicesAdapter(),
        "desktop": DesktopAdapter(),
        "vision": _VisionTools(),
    }
    # Sibling files module, if present yet; absence just means file steps
    # report NOT_AVAILABLE rather than crashing the brain.
    try:
        from . import files as files_module  # type: ignore
        for attr in ("FileManager", "FilesAdapter", "FileAdapter"):
            cls = getattr(files_module, attr, None)
            if cls is not None:
                try:
                    adapters["files"] = cls()
                except TypeError:
                    # FileManager(root): bound file ops to the home
                    # folder; delete stays permission-gated.
                    from pathlib import Path
                    adapters["files"] = cls(Path.home())
                break
        else:
            adapters["files"] = files_module
    except Exception:
        pass
    return adapters


def _redact(args: dict[str, Any]) -> dict[str, Any]:
    return {k: ("***" if _SECRET_KEY.search(str(k)) else v)
            for k, v in (args or {}).items()}


def _call_with_supported_kwargs(fn: Callable[..., Any],
                                kwargs: dict[str, Any]) -> Any:
    """Call ``fn`` passing only the kwargs its signature accepts."""
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return fn(**kwargs)
    if any(p.kind == p.VAR_KEYWORD for p in params.values()):
        return fn(**kwargs)
    return fn(**{k: v for k, v in kwargs.items() if k in params})


class ConversationContext:
    """Short-term multi-turn context + long-term memory retrieval."""
    def __init__(self, memory=None, max_turns=12):
        self.memory=memory; self.max_turns=max_turns; self.turns=[]
    def add(self, role, text):
        self.turns.append({"role":str(role),"text":str(text)[:2000]})
        self.turns=self.turns[-self.max_turns:]
    def relevant_memory(self, query, limit=5):
        if not self.memory: return []
        try: return self.memory.search(query, limit=limit)
        except Exception: return []
    def prompt_context(self, query=""):
        lines=[f"{t['role']}: {t['text']}" for t in self.turns]
        mem=self.relevant_memory(query)
        if mem: lines.append("Yaad: "+", ".join(m.get("text","") for m in mem))
        return "\n".join(lines)

class AronicBrain:
    """Orchestrates planning, permission gating and adapter execution."""

    def __init__(self, planner_fn: Any = None, permissions: Any = None,
                 audit: Any = None, adapters: Optional[dict] = None,
                 confirm_fn: Optional[Callable[[PlanStep], bool]] = None, memory=None, providers=None):
        self.planner_fn = planner_fn
        self.permissions = permissions
        self.audit = audit
        self.confirm_fn = confirm_fn
        self.adapters = _default_adapters()
        if adapters:
            self.adapters.update(adapters)
        self._stopped = False
        self._planner_resolved = planner_fn is not None
        self._permissions_resolved = permissions is not None
        self._audit_resolved = audit is not None
        self.warnings: list[str] = []
        self.context = ConversationContext(memory=memory)
        self.providers = providers
        # Mind: samajh/context/clarification/seekhna (deterministic pehle)
        try:
            from .mind import AronicMind
            self.mind = AronicMind(memory=memory)
        except Exception:
            self.mind = None

    # -- sibling resolution (lazy, defensive) --------------------------------
    def _resolve_planner(self) -> Any:
        if self._planner_resolved:
            return self.planner_fn
        self._planner_resolved = True
        try:
            from . import planner as planner_module  # type: ignore
        except Exception:
            self.planner_fn = None
            return None
        for attr in ("plan", "build_plan", "make_plan", "create_plan",
                     "plan_command"):
            fn = getattr(planner_module, attr, None)
            if callable(fn):
                self.planner_fn = fn
                return fn
        for attr in ("Planner", "AronicPlanner", "CommandPlanner"):
            cls = getattr(planner_module, attr, None)
            if cls is not None:
                try:
                    instance = cls()
                except Exception:
                    continue
                for method in ("plan", "build_plan", "make_plan",
                               "create_plan", "plan_command"):
                    fn = getattr(instance, method, None)
                    if callable(fn):
                        self.planner_fn = fn
                        return fn
        self.planner_fn = None
        return None

    def _resolve_permissions(self) -> Any:
        if self._permissions_resolved:
            return self.permissions
        self._permissions_resolved = True
        try:
            from . import permissions as permissions_module  # type: ignore
        except Exception:
            self.warnings.append(
                "permissions module unavailable; using built-in "
                "conservative confirmation gate")
            return None
        for attr in ("PermissionManager", "Permissions",
                     "PermissionGate"):
            cls = getattr(permissions_module, attr, None)
            if cls is not None:
                try:
                    self.permissions = cls()
                    return self.permissions
                except Exception:
                    continue
        self.warnings.append(
            "permissions module has no known manager class; using "
            "built-in conservative confirmation gate")
        return None

    def _resolve_audit(self) -> Any:
        if self._audit_resolved:
            return self.audit
        self._audit_resolved = True
        try:
            from . import audit as audit_module  # type: ignore
        except Exception:
            self.warnings.append("audit module unavailable; actions "
                                 "will not be audit-logged")
            return None
        for attr in ("AuditLog", "AuditLogger", "Audit"):
            cls = getattr(audit_module, attr, None)
            if cls is not None:
                try:
                    self.audit = cls()
                    return self.audit
                except TypeError:
                    # e.g. AuditLog(path): default under the user's home.
                    try:
                        from pathlib import Path
                        self.audit = cls(
                            Path.home() / ".aronic" / "audit.jsonl")
                        return self.audit
                    except Exception:
                        continue
                except Exception:
                    continue
        self.warnings.append("audit module has no known logger class; "
                             "actions will not be audit-logged")
        return None

    # -- audit ------------------------------------------------------------------
    def _audit_event(self, command: str, step: Optional[PlanStep],
                     result: ActionResult) -> None:
        audit = self._resolve_audit()
        if audit is None:
            return
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "command": command,
            "tool": step.tool if step else "",
            "action": step.action if step else "",
            "args": _redact(step.args) if step else {},
            "status": result.status.value,
            "message": result.message,
        }
        try:
            if callable(audit) and not any(
                    hasattr(audit, m)
                    for m in ("log", "record", "write", "append")):
                audit(event)
                return
            for method in ("log", "record", "write", "append"):
                fn = getattr(audit, method, None)
                if callable(fn):
                    # Sibling shape: record(event: str, **fields).
                    try:
                        params = inspect.signature(fn).parameters
                    except (TypeError, ValueError):
                        params = {}
                    if "event" in params and any(
                            p.kind == p.VAR_KEYWORD
                            for p in params.values()):
                        label = (f"{event['tool']}.{event['action']}"
                                 if event["tool"] else event["status"])
                        fn(label, **event)
                        return
                    try:
                        fn(event)
                    except TypeError:
                        _call_with_supported_kwargs(fn, event)
                    return
        except Exception as exc:  # audit failure must not crash execution
            self.warnings.append(f"audit logging failed: {exc}")

    # -- permissions ---------------------------------------------------------------
    @staticmethod
    def _is_sensitive(step: PlanStep) -> bool:
        return bool(step.requires_confirmation
                    or step.action in SENSITIVE_ACTIONS
                    or f"{step.tool}_{step.action}" in SENSITIVE_ACTIONS)

    def _permission_decision(self, step: PlanStep,
                             confirmed: bool) -> Optional[ActionResult]:
        """None = allowed; otherwise the blocking ActionResult."""
        permissions = self._resolve_permissions()
        if permissions is None:
            # Built-in conservative gate.
            if self._is_sensitive(step) and not confirmed:
                return ActionResult(
                    Status.NEEDS_CONFIRMATION,
                    f"'{step.action}' is sensitive and needs your "
                    "confirmation before it runs.")
            return None
        for method in ("check", "authorize", "is_allowed",
                       "can_execute", "allow"):
            fn = getattr(permissions, method, None)
            if not callable(fn):
                continue
            try:
                decision = _call_with_supported_kwargs(
                    fn, {"step": step, "confirmed": confirmed,
                         "tool": step.tool, "action": step.action})
            except TypeError:
                try:
                    decision = fn(step)
                except Exception as exc:
                    return ActionResult(
                        Status.DENIED,
                        f"Permission check failed ({exc}); step blocked.")
            except Exception as exc:
                return ActionResult(
                    Status.DENIED,
                    f"Permission check failed ({exc}); step blocked.")
            return self._interpret_decision(decision, step)
        # Permissions object with no known check method: fall back to the
        # conservative gate rather than running ungated.
        if self._is_sensitive(step) and not confirmed:
            return ActionResult(
                Status.NEEDS_CONFIRMATION,
                f"'{step.action}' is sensitive and needs your "
                "confirmation before it runs.")
        return None

    @staticmethod
    def _interpret_decision(decision: Any,
                            step: PlanStep) -> Optional[ActionResult]:
        if decision is None or decision is True:
            return None
        if decision is False:
            return ActionResult(Status.DENIED,
                                f"Permission denied for '{step.action}'")
        if isinstance(decision, ActionResult):
            return None if decision.ok else decision
        if isinstance(decision, Status):
            if decision == Status.OK:
                return None
            return ActionResult(decision,
                                f"Permission decision: {decision.value}")
        if isinstance(decision, dict):
            status = str(decision.get("status", "")).lower()
            if status in ("ok", "allowed", "allow", ""):
                return None
            for candidate in Status:
                if candidate.value == status:
                    return ActionResult(
                        candidate,
                        str(decision.get("message")
                            or f"Permission decision: {status}"))
            return ActionResult(Status.DENIED,
                                f"Permission decision: {status}")
        if isinstance(decision, (tuple, list)) and decision:
            return AronicBrain._interpret_decision(decision[0], step)
        return None if decision else ActionResult(
            Status.DENIED, f"Permission denied for '{step.action}'")

    def _set_stop_latch(self) -> None:
        self._stopped = True
        permissions = self._resolve_permissions()
        if permissions is not None:
            for method in ("emergency_stop", "stop", "latch_stop",
                           "set_emergency_stop"):
                fn = getattr(permissions, method, None)
                if callable(fn):
                    try:
                        fn()
                    except TypeError:
                        try:
                            fn(True)
                        except Exception:
                            pass
                    except Exception:
                        pass
                    break

    def reset(self) -> None:
        """Clear the emergency-stop latch (explicit user action)."""
        self._stopped = False
        permissions = self._resolve_permissions()
        if permissions is not None:
            for method in ("reset", "clear_stop", "resume",
                           "clear_emergency_stop"):
                fn = getattr(permissions, method, None)
                if callable(fn):
                    try:
                        fn()
                    except Exception:
                        pass
                    break

    @staticmethod
    def _is_emergency(command: str) -> bool:
        text = re.sub(r"[^\w\s]", " ", (command or "").lower())
        text = re.sub(r"\s+", " ", text).strip()
        return any(phrase in text for phrase in _EMERGENCY_PHRASES)

    # -- planning -------------------------------------------------------------------
    @staticmethod
    def _normalize_plan(raw: Any, command: str) -> Optional[Plan]:
        if isinstance(raw, Plan):
            return raw
        if isinstance(raw, dict):
            steps = [AronicBrain._normalize_step(s)
                     for s in raw.get("steps", [])]
            return Plan(command=raw.get("command", command),
                        language=raw.get("language", "en"),
                        steps=[s for s in steps if s is not None])
        if isinstance(raw, (list, tuple)):
            steps = [AronicBrain._normalize_step(s) for s in raw]
            return Plan(command=command,
                        steps=[s for s in steps if s is not None])
        steps_attr = getattr(raw, "steps", None)
        if steps_attr is not None:
            steps = [AronicBrain._normalize_step(s) for s in steps_attr]
            return Plan(command=getattr(raw, "command", command),
                        language=getattr(raw, "language", "en"),
                        steps=[s for s in steps if s is not None])
        return None

    @staticmethod
    def _normalize_step(raw: Any) -> Optional[PlanStep]:
        if isinstance(raw, PlanStep):
            return raw
        if isinstance(raw, dict):
            return PlanStep(
                tool=str(raw.get("tool", "")),
                action=str(raw.get("action", "")),
                args=dict(raw.get("args") or {}),
                description=str(raw.get("description", "")),
                requires_confirmation=bool(
                    raw.get("requires_confirmation", False)),
                idempotent=bool(raw.get("idempotent", True)),
                verify=str(raw.get("verify", "")))
        if hasattr(raw, "tool") and hasattr(raw, "action"):
            return PlanStep(
                tool=str(raw.tool), action=str(raw.action),
                args=dict(getattr(raw, "args", {}) or {}),
                description=str(getattr(raw, "description", "")),
                requires_confirmation=bool(
                    getattr(raw, "requires_confirmation", False)),
                idempotent=bool(getattr(raw, "idempotent", True)),
                verify=str(getattr(raw, "verify", "")))
        return None

    # -- execution ---------------------------------------------------------------------
    def _execute_step(self, step: PlanStep,
                      confirmed: bool) -> ActionResult:
        tool = _TOOL_ALIASES.get(step.tool, step.tool)
        adapter = self.adapters.get(tool)
        if adapter is None:
            return ActionResult(
                Status.NOT_AVAILABLE,
                f"No '{step.tool}' adapter is connected on this system",
                {"tool": step.tool, "action": step.action})
        method_name = _ACTION_ALIASES.get(tool, {}).get(step.action,
                                                        step.action)
        fn = getattr(adapter, method_name, None)
        if not callable(fn):
            return ActionResult(
                Status.NOT_AVAILABLE,
                f"Adapter '{tool}' has no '{step.action}' action",
                {"tool": tool, "action": step.action})
        args = dict(step.args or {})
        if tool == "files":
            if "source" in args and "src" not in args:
                args["src"] = args.pop("source")
            if "destination" in args and "dst" not in args:
                args["dst"] = args.pop("destination")
            if step.action == "file_rename":
                args.setdefault("old", args.get("path", ""))
                args.setdefault("new", args.get("dst", ""))
            if step.action in ("file_move", "file_copy"):
                args.setdefault("src", args.get("path", ""))
        # Effective confirmation overrides any stale planner value when the
        # method accepts it (e.g. whatsapp send_message(confirmed=...)).
        try:
            params = inspect.signature(fn).parameters
        except (TypeError, ValueError):
            params = {}
        if "confirmed" in params or any(
                p.kind == p.VAR_KEYWORD for p in params.values()):
            args["confirmed"] = confirmed
        outcome = _call_with_supported_kwargs(fn, args)
        return self._normalize_result(outcome, step)

    @staticmethod
    def _normalize_result(outcome: Any, step: PlanStep) -> ActionResult:
        if isinstance(outcome, ActionResult):
            result = outcome
        elif isinstance(outcome, dict) and "status" in outcome:
            status = Status.ERROR
            for candidate in Status:
                if candidate.value == str(outcome["status"]).lower():
                    status = candidate
                    break
            result = ActionResult(status,
                                  str(outcome.get("message", "")),
                                  dict(outcome.get("data") or {}))
        elif outcome is True or outcome is None:
            result = ActionResult(Status.OK, f"{step.action} done")
        elif outcome is False:
            result = ActionResult(Status.ERROR,
                                  f"{step.action} did not complete")
        else:
            result = ActionResult(Status.OK, str(outcome),
                                  {"value": outcome})
        if not result.step:
            result.step = step.description or f"{step.tool}.{step.action}"
        return result

    def _run_step(self, command: str, step: PlanStep,
                  confirmed: bool) -> ActionResult:
        attempts = 0
        while True:
            attempts += 1
            try:
                result = self._execute_step(step, confirmed)
            except Exception as exc:
                result = ActionResult(
                    Status.ERROR, f"{step.tool}.{step.action} failed: {exc}",
                    {"tool": step.tool, "action": step.action})
                if not result.step:
                    result.step = step.description or \
                        f"{step.tool}.{step.action}"
            if result.status == Status.ERROR and step.idempotent \
                    and attempts < 2:
                continue  # retry idempotent steps exactly once
            if attempts > 1:
                result.data.setdefault("attempts", attempts)
            self._audit_event(command, step, result)
            return result

    # -- public API -----------------------------------------------------------------------
    def handle(self, command: str, confirmed: bool = False) -> dict:
        """Plan and execute ``command``; return plan + per-step results."""
        command = command or ""
        if self._is_emergency(command):
            self._set_stop_latch()
            result = ActionResult(
                Status.STOPPED,
                "Emergency stop: everything halted, nothing else ran.")
            self._audit_event(command, None, result)
            return {"command": command, "status": Status.STOPPED.value,
                    "plan": Plan(command=command).to_dict(),
                    "results": [result.to_dict()], "stopped": True,
                    "warnings": list(self.warnings)}
        if self._stopped:
            result = ActionResult(
                Status.STOPPED,
                "Emergency stop is latched; call reset() before new "
                "commands. Nothing ran.")
            self._audit_event(command, None, result)
            return {"command": command, "status": Status.STOPPED.value,
                    "plan": Plan(command=command).to_dict(),
                    "results": [result.to_dict()], "stopped": True,
                    "warnings": list(self.warnings)}

        # Signature features (Jarvis/GRONI se inspired, clean-room):
        # calculator/todo/focus/namaz/mausam/currency/clipboard/repeat
        try:
            from .signature import SignatureAssistant
            sig = getattr(self, "_signature", None)
            if sig is None:
                sig = self._signature = SignatureAssistant()
            sig_result = sig.handle(command)
        except Exception:
            sig_result = None
        if sig_result is not None:
            status = Status.OK if sig_result.get("ok") else Status.ERROR
            return {"command": command, "status": status.value,
                    "plan": Plan(command=command).to_dict(),
                    "results": [ActionResult(
                        status, sig_result["message"],
                        {k: v for k, v in sig_result.items()
                         if k not in ("message", "reply")}).to_dict()],
                    "stopped": False, "warnings": list(self.warnings),
                    "signature": sig_result}
        understanding = None
        if self.mind is not None:
            try:
                understanding = self.mind.understand(
                    command, confirmed=confirmed)
            except Exception:
                understanding = None
        if understanding and understanding.get("route") == "learned":
            return {"command": command, "status": Status.OK.value,
                    "plan": Plan(command=command).to_dict(),
                    "results": [ActionResult(
                        Status.OK, understanding["reply"]).to_dict()],
                    "stopped": False, "warnings": list(self.warnings),
                    "understanding": understanding}
        if understanding and understanding.get("clarification"):
            # Adhoori baat par action nahi — pehle Malik se poochho
            return {"command": command,
                    "status": Status.NEEDS_CONFIRMATION.value,
                    "plan": Plan(command=command).to_dict(),
                    "results": [ActionResult(
                        Status.NEEDS_CONFIRMATION,
                        understanding["clarification"]).to_dict()],
                    "stopped": False, "warnings": list(self.warnings),
                    "understanding": understanding,
                    "clarification": understanding["clarification"]}
        planner = self._resolve_planner()
        if planner is None:
            result = ActionResult(
                Status.ERROR,
                "Planner is unavailable (aronic_core.planner not "
                "installed and no planner_fn injected); nothing ran.")
            self._audit_event(command, None, result)
            return {"command": command, "status": Status.ERROR.value,
                    "plan": None, "results": [result.to_dict()],
                    "stopped": False, "warnings": list(self.warnings)}
        try:
            raw_plan = planner(command)
        except Exception as exc:
            result = ActionResult(Status.ERROR,
                                  f"Planner failed: {exc}; nothing ran.")
            self._audit_event(command, None, result)
            return {"command": command, "status": Status.ERROR.value,
                    "plan": None, "results": [result.to_dict()],
                    "stopped": False, "warnings": list(self.warnings)}
        plan = self._normalize_plan(raw_plan, command)
        if plan is None:
            result = ActionResult(
                Status.ERROR,
                "Planner returned an unrecognised plan; nothing ran.")
            self._audit_event(command, None, result)
            return {"command": command, "status": Status.ERROR.value,
                    "plan": None, "results": [result.to_dict()],
                    "stopped": False, "warnings": list(self.warnings)}

        results: list[ActionResult] = []
        stopped = False
        for step in plan.steps:
            if step.action == "emergency_stop":
                self._set_stop_latch()
                result = ActionResult(Status.STOPPED,
                                      "Emergency stop step: halting.")
                result.step = step.description or "emergency_stop"
                results.append(result)
                self._audit_event(command, step, result)
                stopped = True
                break

            step_confirmed = confirmed
            if self._is_sensitive(step) and not step_confirmed \
                    and self.confirm_fn is not None:
                try:
                    step_confirmed = bool(self.confirm_fn(step))
                except Exception:
                    step_confirmed = False

            blocking = self._permission_decision(step, step_confirmed)
            if blocking is not None:
                blocking.step = step.description or \
                    f"{step.tool}.{step.action}"
                results.append(blocking)
                self._audit_event(command, step, blocking)
                if blocking.status in (Status.NEEDS_CONFIRMATION,
                                       Status.DENIED, Status.STOPPED):
                    stopped = blocking.status == Status.STOPPED
                    break
                continue

            result = self._run_step(command, step, step_confirmed)
            results.append(result)
            if result.status in (Status.NEEDS_CONFIRMATION,
                                 Status.DENIED, Status.STOPPED):
                stopped = result.status == Status.STOPPED
                break

        self.context.add("user", command)
        self.context.add("aronic", self._overall_status(results))
        return {"command": command,
                "status": self._overall_status(results),
                "plan": plan.to_dict(),
                "results": [r.to_dict() for r in results],
                "stopped": stopped or self._stopped,
                "warnings": list(self.warnings),
                "understanding": understanding}

    @staticmethod
    def _overall_status(results: list[ActionResult]) -> str:
        if not results:
            return Status.PLANNED.value
        for blocking in (Status.STOPPED, Status.NEEDS_CONFIRMATION,
                         Status.DENIED):
            if any(r.status == blocking for r in results):
                return blocking.value
        if all(r.ok for r in results):
            return Status.OK.value
        if any(r.ok for r in results):
            return "partial"
        return results[0].status.value

    async def handle_async(self, command: str,
                           confirmed: bool = False) -> dict:
        """Async wrapper: runs :meth:`handle` in a worker thread."""
        return await asyncio.to_thread(self.handle, command, confirmed)
