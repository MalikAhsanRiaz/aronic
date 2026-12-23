"""Permission gate for ARONIC actions.

Safe actions are allowed.  Sensitive actions (``models.SENSITIVE_ACTIONS``:
sending WhatsApp/email, deleting files, purchases, security/power
changes) need either a standing grant (``grant``) or a one-time
``confirmed=True`` on that single check -- confirmation never creates a
standing permission.  ``deny`` is a hard deny that confirmation cannot
override.  ``emergency_stop()`` latches: every check returns STOPPED
until ``reset_stop()`` is called.
"""
from __future__ import annotations

from .models import SENSITIVE_ACTIONS, ActionResult, Status


def _action_name(action) -> str:
    if isinstance(action, str):
        return action.strip().lower().replace(" ", "_").replace("-", "_")
    # Accept a PlanStep (.action) or Intent (.name) as well as a string.
    return str(getattr(action, "action", None)
               or getattr(action, "name", "") or action).strip().lower().replace(" ", "_").replace("-", "_")


class PermissionManager:
    def __init__(self, sensitive: set[str] | None = None):
        self.sensitive = set(SENSITIVE_ACTIONS if sensitive is None
                             else sensitive)
        self._granted: set[str] = set()
        self._denied: set[str] = set()
        self._stopped = False

    # -- emergency stop latch -------------------------------------------
    @property
    def is_stopped(self) -> bool:
        return self._stopped

    def emergency_stop(self) -> ActionResult:
        self._stopped = True
        return ActionResult(Status.STOPPED, "Emergency stop latched",
                            step="emergency_stop")

    def reset_stop(self) -> ActionResult:
        self._stopped = False
        return ActionResult(Status.OK, "Emergency stop cleared")

    # -- standing permissions ---------------------------------------------
    def grant(self, action) -> None:
        """Standing permission for *action* (also clears a hard deny)."""
        name = _action_name(action)
        self._granted.add(name)
        self._denied.discard(name)

    def revoke(self, action) -> None:
        self._granted.discard(_action_name(action))

    def deny(self, action) -> None:
        """Hard-deny *action*; confirmation cannot override this."""
        name = _action_name(action)
        self._denied.add(name)
        self._granted.discard(name)

    def clear_deny(self, action) -> None:
        self._denied.discard(_action_name(action))

    def is_granted(self, action) -> bool:
        return _action_name(action) in self._granted

    def is_denied(self, action) -> bool:
        return _action_name(action) in self._denied

    def is_sensitive(self, action) -> bool:
        return _action_name(action) in self.sensitive

    # -- the gate -----------------------------------------------------------
    def check(self, action, confirmed: bool = False) -> ActionResult:
        """Decide whether *action* may run now.

        Returns ActionResult with Status.OK / NEEDS_CONFIRMATION /
        DENIED / STOPPED.  ``confirmed=True`` satisfies only this check.
        """
        name = _action_name(action)
        if self._stopped and name != "emergency_stop":
            return ActionResult(
                Status.STOPPED,
                "Emergency stop is latched; reset it before acting",
                step=name)
        if name in self._denied:
            return ActionResult(Status.DENIED,
                                f"Action '{name}' is hard-denied",
                                step=name)
        if name in self.sensitive and name not in self._granted \
                and not confirmed:
            return ActionResult(
                Status.NEEDS_CONFIRMATION,
                f"Action '{name}' needs explicit confirmation",
                step=name)
        return ActionResult(Status.OK, f"Action '{name}' allowed",
                            step=name)
