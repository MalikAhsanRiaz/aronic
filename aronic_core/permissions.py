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

import re

from .models import SENSITIVE_ACTIONS, ActionResult, Status

# Ek hi kaam ke doosray naam bhi usi gate se guzren — warna
# "delete"/"exec"/"send_email" likh kar confirmation bypass ho jati thi.
_ALIASES = {
    "delete": "file_delete", "delete_file": "file_delete",
    "remove_file": "file_delete", "file_remove": "file_delete",
    "send_email": "email_send", "send_gmail": "email_send",
    "gmail_send": "email_send",
    "send_whatsapp": "whatsapp_send", "whatsapp_message": "whatsapp_send",
    "exec": "shell", "execute": "shell", "run_command": "shell",
    "run_shell": "shell", "command_line": "shell", "terminal": "shell",
    "power_off": "shutdown", "reboot": "restart",
    "open_url": "browser_open",
    "overwrite_file": "file_overwrite", "write_file": "file_write",
}


def _action_name(action) -> str:
    if not isinstance(action, str):
        # Accept a PlanStep (.action) or Intent (.name) as well as a string.
        action = str(getattr(action, "action", None)
                     or getattr(action, "name", "") or action)
    # CamelCase alag karo, phir har separator (space, -, ., /, tab,
    # dohray __) ek hi "_" banay: "email.send"/"file__delete"/
    # "EmailSend" sab canonical naam par ayen, gate se na niklen.
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", action.strip())
    s = re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
    return _ALIASES.get(s, s)


# Tiered trust: read-only < workspace < power-user < admin.
TRUST_TIERS = ("read-only", "workspace", "power-user", "admin")
_ACTION_TIER = {
    "file_search": "read-only", "file_open": "read-only",
    "screenshot": "read-only", "screen_read": "read-only",
    "browser_search": "read-only", "chat": "read-only",
    "whatsapp_read": "read-only", "whatsapp_open": "read-only",
    "email_summary": "read-only", "plugin_list": "read-only",
    "emergency_stop": "read-only", "summarize": "read-only",
    "file_create": "workspace", "file_rename": "workspace",
    "file_move": "workspace", "file_copy": "workspace",
    "file_organize": "workspace", "draft": "workspace",
    "note": "workspace", "open_app": "workspace",
    "browser_open": "workspace", "browser_open_url": "workspace",
    "browser_home": "workspace", "open_site": "workspace",
    "youtube_home": "workspace",
    "open_search": "workspace",
    "file_delete": "power-user",
    "whatsapp_send": "power-user", "email_send": "power-user",
    "send_message": "power-user", "plugin_invoke": "power-user",
    "plugin_action": "power-user", "whatsapp_call": "power-user",
    "file_write": "power-user", "file_overwrite": "power-user",
    "shell": "admin", "command": "admin", "power": "admin",
    "shutdown": "admin", "restart": "admin",
    "security_settings": "admin", "purchase": "admin",
    # Code install/restore = admin: naya code ya purani state wapis.
    "plugin_install": "admin", "plugin_remove": "admin",
    "backup_restore": "admin",
}

def action_tier(action) -> str:
    # Na-maloom action workspace nahi: naya khatarnak verb likh kar
    # gate bypass na ho, is liye default power-user (confirmation
    # chahiye) hai. Maloom safe kaam upar wali list mein hain.
    return _ACTION_TIER.get(_action_name(action), "power-user")

class PermissionManager:
    def __init__(self, sensitive: set[str] | None = None, trust_tier: str = "workspace"):
        self.sensitive = {_action_name(a) for a in
                          (SENSITIVE_ACTIONS if sensitive is None
                           else sensitive)}
        self._granted: set[str] = set()
        self._denied: set[str] = set()
        self._stopped = False
        # "read_only"/"READ-ONLY" bhi wahi tier hai; ghalat naam par
        # chup chaap workspace (zyada ijazat) nahi, sab se kam tier.
        tier = re.sub(r"[^a-z]+", "-", str(trust_tier).strip().lower()).strip("-")
        self.trust_tier = tier if tier in TRUST_TIERS else "read-only"

    def set_trust_tier(self, tier) -> str:
        """Settings se tier badlo; ghalat naam fail-closed read-only."""
        t = re.sub(r"[^a-z]+", "-", str(tier).strip().lower()).strip("-")
        self.trust_tier = t if t in TRUST_TIERS else "read-only"
        return self.trust_tier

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
    def check(self, action, confirmed: bool = False, dry_run: bool = False) -> ActionResult:
        """Decide whether *action* may run now.

        Returns ActionResult with Status.OK / NEEDS_CONFIRMATION /
        DENIED / STOPPED.  ``confirmed=True`` satisfies only this check.
        ``dry_run=True`` sirf plan dikhanay ke liye OK deta hai —
        is par asal action KABHI execute na karo.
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
        # Trust tier se upar ka kaam confirmation ke baghair nahi;
        # dry_run sirf plan batata hai, chalata nahi.
        if TRUST_TIERS.index(action_tier(name)) > TRUST_TIERS.index(self.trust_tier) \
                and name not in self._granted and not confirmed and not dry_run:
            return ActionResult(
                Status.NEEDS_CONFIRMATION,
                f"Action '{name}' {action_tier(name)} tier hai, "
                f"mojooda tier {self.trust_tier} hai",
                step=name)
        if name in self.sensitive and name not in self._granted \
                and not confirmed and not dry_run:
            return ActionResult(
                Status.NEEDS_CONFIRMATION,
                f"Action '{name}' needs explicit confirmation",
                step=name)
        return ActionResult(Status.OK, f"Action '{name}' allowed",
                            step=name)
