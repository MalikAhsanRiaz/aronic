"""Shared data model for the ARONIC core.

Every module speaks in these types so intent recognition, planning,
permissions, adapters and the brain can be tested independently.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class Status(str, Enum):
    OK = "ok"
    NEEDS_CONFIRMATION = "needs_confirmation"
    NEEDS_LOGIN = "needs_login"
    NOT_AVAILABLE = "not_available_on_this_system"
    DENIED = "denied"
    STOPPED = "stopped"
    ERROR = "error"
    PLANNED = "planned"


# Canonical intent names. Adapters and the planner key off these strings.
INTENTS = {
    "emergency_stop", "open_app", "close_app", "window_control",
    "browser_open", "browser_search", "youtube_search", "youtube_play",
    "youtube_control", "whatsapp_open", "whatsapp_send", "whatsapp_read",
    "service_open", "service_search", "service_inbox", "draft_reply",
    "draft_proposal", "email_send", "file_create", "file_rename",
    "file_move", "file_copy", "file_delete", "file_open", "file_search",
    "volume", "brightness", "screenshot", "screen_read", "type_text",
    "scroll", "click", "chat", "unknown",
}

# Actions that must never run without explicit user confirmation.
SENSITIVE_ACTIONS = {
    "whatsapp_send", "email_send", "file_delete", "purchase",
    "security_settings", "power", "send_message", "send_email",
    "delete_file", "shell", "command", "file_write", "plugin_invoke",
    "shutdown", "restart", "send_gmail", "browser_open_url",
}


@dataclass
class Intent:
    name: str
    text: str = ""
    language: str = "en"  # en | ur | roman_ur | mixed
    slots: dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PlanStep:
    tool: str            # adapter name, e.g. "browser", "whatsapp"
    action: str          # adapter method / canonical action
    args: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    requires_confirmation: bool = False
    idempotent: bool = True
    verify: str = ""     # what to check after the step, "" = none

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Plan:
    command: str
    language: str = "en"
    intents: list[Intent] = field(default_factory=list)
    steps: list[PlanStep] = field(default_factory=list)

    @property
    def needs_confirmation(self) -> bool:
        return any(s.requires_confirmation for s in self.steps)

    def to_dict(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "language": self.language,
            "intents": [i.to_dict() for i in self.intents],
            "steps": [s.to_dict() for s in self.steps],
            "needs_confirmation": self.needs_confirmation,
        }


@dataclass
class ActionResult:
    status: Status
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    step: str = ""

    @property
    def ok(self) -> bool:
        return self.status == Status.OK

    def to_dict(self) -> dict[str, Any]:
        return {"status": self.status.value, "message": self.message,
                "data": self.data, "step": self.step}


@dataclass
class UIElement:
    """Semantic screen element (from UIA, OCR or template matching)."""
    name: str = ""
    role: str = ""       # button | input | link | text | icon | menu | chat
    text: str = ""
    bounds: tuple[int, int, int, int] | None = None  # x, y, w, h
    source: str = ""     # uia | ocr | template | fake
    enabled: bool = True

    @property
    def center(self) -> tuple[int, int] | None:
        if not self.bounds:
            return None
        x, y, w, h = self.bounds
        return (x + w // 2, y + h // 2)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
