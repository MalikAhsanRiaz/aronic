"""Planner: turn parsed intents into an ordered, gated Plan.

Each intent becomes one PlanStep routed to a tool adapter
(desktop/browser/youtube/whatsapp/services/files/system/vision/voice/
chat).  Sensitive actions (WhatsApp/email send, file delete, anything in
``models.SENSITIVE_ACTIONS``) are marked ``requires_confirmation=True``
and ``idempotent=False``; sends get a following ``verify`` step on the
same tool describing what to check.  A browser-open step is always
ordered before YouTube steps in a compound command, and an emergency
stop collapses the whole plan to a single system step.
"""
from __future__ import annotations

from .intent import parse_intents
from .language import detect_language
from .models import SENSITIVE_ACTIONS, Intent, Plan, PlanStep

_TOOL = {
    "emergency_stop": "system",
    "open_app": "desktop", "close_app": "desktop",
    "window_control": "desktop", "type_text": "desktop",
    "scroll": "desktop", "click": "desktop",
    "browser_open": "browser", "browser_search": "browser",
    "youtube_search": "youtube", "youtube_play": "youtube",
    "youtube_control": "youtube",
    "whatsapp_open": "whatsapp", "whatsapp_send": "whatsapp",
    "whatsapp_read": "whatsapp",
    "service_open": "services", "service_search": "services",
    "service_inbox": "services", "draft_reply": "services",
    "draft_proposal": "services", "email_send": "services",
    "file_create": "files", "file_rename": "files", "file_move": "files",
    "file_copy": "files", "file_delete": "files", "file_open": "files",
    "file_search": "files",
    "volume": "system", "brightness": "system", "screenshot": "system",
    "screen_read": "vision",
    "chat": "chat", "unknown": "chat",
}
_NON_IDEMPOTENT = {"whatsapp_send", "email_send", "file_delete",
                   "type_text", "click", "scroll"}
_VERIFY = {
    "whatsapp_send": "Verify the sent message is visible in the "
                     "WhatsApp chat with the intended contact",
    "email_send": "Verify the email appears in the Sent folder with "
                  "the intended recipient",
}


def _describe(intent: Intent) -> str:
    s = intent.slots
    name = intent.name
    detail = (s.get("query") or s.get("app") or s.get("service")
              or s.get("contact") or s.get("path") or s.get("name")
              or s.get("target") or s.get("text") or "")
    return f"{name.replace('_', ' ')}" + (f": {detail}" if detail else "")


def _step_for(intent: Intent) -> PlanStep:
    tool = _TOOL.get(intent.name, "chat")
    args = dict(intent.slots)
    action = intent.name
    # Opening a browser *app* (Chrome/Edge/Firefox) is a desktop launch;
    # opening a URL is a browser step.
    if intent.name in ("browser_open", "open_app") and args.get("app") \
            and not args.get("url"):
        tool, action = "desktop", "open_app"
        args = {"name": args["app"]}
    sensitive = intent.name in SENSITIVE_ACTIONS
    verify = _VERIFY.get(intent.name, "")
    if intent.name == "file_delete":
        verify = "Verify the file no longer exists"
    return PlanStep(
        tool=tool, action=action, args=args,
        description=_describe(intent),
        requires_confirmation=sensitive,
        idempotent=intent.name not in _NON_IDEMPOTENT and not sensitive,
        verify=verify)


def build_plan(command: str, intents: list[Intent] | None = None) -> Plan:
    """Build a Plan for *command* (parsing it unless intents are given)."""
    command = str(command or "")
    if intents is None:
        intents = parse_intents(command)
    language = detect_language(command) if command.strip() else (
        intents[0].language if intents else "en")

    if any(i.name == "emergency_stop" for i in intents):
        step = PlanStep(tool="system", action="emergency_stop", args={},
                        description="Emergency stop: halt all actions",
                        requires_confirmation=False, idempotent=True)
        stop = [i for i in intents if i.name == "emergency_stop"]
        return Plan(command=command, language=language, intents=stop,
                    steps=[step])

    steps: list[PlanStep] = []
    for intent in intents:
        step = _step_for(intent)
        steps.append(step)
        if intent.name in _VERIFY:  # sends get an explicit verify step
            steps.append(PlanStep(
                tool=step.tool, action="verify",
                args=dict(intent.slots), description=_VERIFY[intent.name],
                requires_confirmation=False, idempotent=True,
                verify=_VERIFY[intent.name]))

    # Browser must be open before YouTube steps run.
    browser_idx = [n for n, s in enumerate(steps)
                   if s.action in ("browser_open", "open_app")]
    youtube_idx = [n for n, s in enumerate(steps) if s.tool == "youtube"]
    if browser_idx and youtube_idx and min(browser_idx) > min(youtube_idx):
        moved = [steps[n] for n in browser_idx]
        rest = [s for n, s in enumerate(steps) if n not in browser_idx]
        first_yt = next(n for n, s in enumerate(rest)
                        if s.tool == "youtube")
        steps = rest[:first_yt] + moved + rest[first_yt:]

    return Plan(command=command, language=language,
                intents=list(intents), steps=steps)
