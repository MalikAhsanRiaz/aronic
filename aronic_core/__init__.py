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

from .context_memory import ContextMemory  # noqa: F401
from .workflow import WorkflowEngine, WorkflowResult  # noqa: F401
from .plugins import PluginRegistry, Plugin  # noqa: F401
from .recovery import run_with_recovery, classify_error, CheckpointStore  # noqa: F401
from .plugin_loader import PluginManager  # noqa: F401
from .providers import ProviderChain, pick_ollama_model, PREFERRED_OLLAMA_MODEL  # noqa: F401
from .tasks import TaskManager  # noqa: F401
from .brain import ConversationContext  # noqa: F401
from .voice import VoiceSettings  # noqa: F401

__version__ = "4.0.0"
__all__ = [
    "ActionResult", "Intent", "Plan", "PlanStep", "Status", "UIElement",
    "INTENTS", "SENSITIVE_ACTIONS", "ContextMemory", "WorkflowEngine",
    "WorkflowResult", "PluginRegistry", "Plugin", "run_with_recovery", "__version__",
    "classify_error", "CheckpointStore", "PluginManager", "ProviderChain",
    "pick_ollama_model", "PREFERRED_OLLAMA_MODEL", "TaskManager",
    "ConversationContext", "VoiceSettings",
]
