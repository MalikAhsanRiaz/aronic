"""Safe declarative workflow runner.

Workflows contain only named adapter actions; no eval, shell strings or
arbitrary Python. Sensitive actions require explicit confirmation. An
executor callback is supplied by the host application.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Callable, Any
from .models import ActionResult, PlanStep, Status
from .permissions import PermissionManager

@dataclass
class WorkflowResult:
    status: Status
    completed: list[dict] = field(default_factory=list)
    failed_step: str = ""
    message: str = ""

class WorkflowEngine:
    def __init__(self, executor: Callable[[PlanStep], Any], permissions=None):
        if not callable(executor): raise TypeError("executor must be callable")
        self.executor = executor
        self.permissions = permissions or PermissionManager()
        self._cancelled = False

    def _execute_with_retry(self, step):
        # Sirf idempotent step ek dafa retry; side-effect wala kabhi nahi.
        try:
            return self.executor(step)
        except Exception as exc:
            from .recovery import is_transient
            if not getattr(step, "idempotent", True) or not is_transient(exc):
                raise
            return self.executor(step)

    def cancel(self):
        self._cancelled = True

    def reset(self):
        self._cancelled = False

    def run(self, steps, *, confirm: Callable[[PlanStep], bool] | None = None, progress=None, verify=None):
        self._cancelled = False
        completed = []
        for index, raw in enumerate(steps):
            if self._cancelled or self.permissions.is_stopped:
                return WorkflowResult(Status.STOPPED, completed, str(index), "Workflow stopped")
            step = raw if isinstance(raw, PlanStep) else PlanStep(
                tool=str(raw.get("tool","")), action=str(raw.get("action","")),
                args=dict(raw.get("args",{})), description=str(raw.get("description","")),
                requires_confirmation=bool(raw.get("requires_confirmation",False)),
                idempotent=bool(raw.get("idempotent",True)))
            needs = step.requires_confirmation or self.permissions.is_sensitive(step.action)
            approved = bool(confirm(step)) if needs and confirm else False
            if needs and not approved:
                return WorkflowResult(Status.NEEDS_CONFIRMATION, completed,
                                      step.action, f"Action '{step.action}' needs explicit confirmation")
            gate = self.permissions.check(step.action, confirmed=approved)
            if gate.status != Status.OK:
                return WorkflowResult(gate.status, completed, step.action, gate.message)
            if progress:
                try: progress(index, step, "start")
                except Exception: pass
            try:
                result = self._execute_with_retry(step)
                if isinstance(result, ActionResult):
                    status, message = result.status, result.message
                elif result is False:
                    status, message = Status.ERROR, "Executor returned false"
                else:
                    status, message = Status.OK, str(result or "completed")
                if status != Status.OK:
                    return WorkflowResult(status, completed, step.action, message)
                if verify is not None:
                    try:
                        verified = verify(step, result)
                    except Exception as exc:
                        return WorkflowResult(Status.ERROR, completed, step.action,
                                              f"verify fail: {exc}")
                    if verified is False:
                        return WorkflowResult(Status.ERROR, completed, step.action,
                                              "verify fail: kaam confirm nahi hua")
                completed.append({"tool":step.tool,"action":step.action,"message":message})
                if progress:
                    try: progress(index, step, "done")
                    except Exception: pass
            except Exception as exc:
                return WorkflowResult(Status.ERROR, completed, step.action,
                                      f"{type(exc).__name__}: {exc}")
        return WorkflowResult(Status.OK, completed, "", "Workflow completed")
