"""ARONIC core — modular intent, planning, permissions and adapters.

The original app (aronic.py + index.html + desktop.py) is unchanged in
behaviour; this package adds the testable core described in
docs/UPGRADE_PLAN.md. Everything here is pure stdlib; optional backends
(keyring, pyautogui, pytesseract, faster-whisper, edge-tts) are lazy.
"""
from .models import (  # noqa: F401
    ActionResult, Intent, Plan, PlanStep, Status, UIElement,
    INTENTS, SENSITIVE_ACTIONS,
)

__version__ = "2.0.0"
__all__ = [
    "ActionResult", "Intent", "Plan", "PlanStep", "Status", "UIElement",
    "INTENTS", "SENSITIVE_ACTIONS", "__version__",
]
