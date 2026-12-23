# ARONIC AI — Audit & Upgrade Plan (2026-12-22)

## What was found

The existing project is already a large, working Windows-first assistant, not a
shell. It was preserved as-is; this upgrade adds a modular core around it.

| Piece | Found |
|---|---|
| `aronic.py` | ~4,635 lines. Local HTTP server (PIN-gated LAN/mobile remote), Ollama proxy, edge-tts neural voices (Asad/Uzma + 4 more), faster-whisper transcription, optional Silero VAD + openWakeWord wake check, PC-control actions behind an allowlist, visual automation (UI Automation / OCR / template matching with verify steps) for WhatsApp, YouTube, Chrome profiles, generic apps, file search/open, system info, news, power actions with confirmation, settings backup. |
| `index.html` | ~235 KB single-page UI (33 buttons, 1 script block): chat brain (Ollama/Gemini), voice/live modes, wake word in browser, memory, reminders, personality modes, Guardian tools, mobile remote, command parser with confirmations ("haan" variants). |
| `desktop.py` | pywebview native window, DPI awareness, work-area sizing, visual-bundle self-check, persistent storage under `%APPDATA%\ARONIC AI`. |
| `test_aronic.py` | 3,296 lines, 186 tests. **Baseline in this Linux VM: 186 ran, all OK (12.5 s).** |
| `.bat` files | START / BUILD-APP (PyInstaller onefile) / INSTALL-APP (Desktop + Start Menu, asks before autostart) / INSTALL-AUTOSTART / REMOVE-AUTOSTART / CLEAN-OLD. Read, not executed. |
| `requirements.txt` | edge-tts, pywebview, faster-whisper, qrcode, pyautogui, pygetwindow (win32), pyperclip, Pillow, psutil, av; optional silero-vad/openwakeword, uiautomation/pywinauto (win32), pytesseract/easyocr commented. |

Security scan: no hardcoded API-key/secret/token/password patterns, no
`eval`/`exec`/`os.system`/`shell=True`/`pickle.loads`. 13 `subprocess` call
sites (app launching/automation), 7 `urlopen` (local Ollama/news/status).
API keys live in browser localStorage / settings backup, not in source.

## What already works (kept, not replaced)

- Desktop control: open apps, window focus/minimize, visual click/type with
  UIA + OCR + template matching and after-action verification, volume.
- Voice: browser wake word, optional openWakeWord, Whisper STT (Urdu/Roman
  Urdu prompt), edge-tts voices, live modes, Gemini Live option in UI.
- WhatsApp/YouTube/Chrome visual workflows with contact/header verification
  and confirmation before sending.
- File search/open, reminders, memory, briefing/news, mobile remote + PIN.
- Windows packaging: PyInstaller build + installer + opt-in autostart.

## Gaps vs the master prompt

1. **Monolith**: nearly all logic is in one 4.6k-line file + one huge HTML
   file. No importable, independently testable modules for intent, planning,
   permissions, audit, credentials, adapters.
2. **No formal planner/tool router**: command parsing lives in the page JS;
   multi-step plans, step verification and error recovery are ad hoc.
3. **Permissions are scattered** (confirm dialogs, PIN, allowlist) — no
   single permission manager, no emergency-stop latch, no audit history.
4. **Credentials**: keys in localStorage; no OS-keyring/env credential store.
5. **Freelancing/Google integrations missing**: no Fiverr, Upwork, LinkedIn,
   Gmail, Drive, Docs, Sheets, Calendar, Office adapters (Gmail mentioned
   twice, Fiverr twice in UI text only).
6. **Brightness** not implemented; file create/rename/move/copy/delete not
   exposed as safe, root-bounded operations.
7. **Screen understanding** exists inside `aronic.py` but has no semantic
   element model / adapter interface that can be unit-tested off Windows.
8. **Installer** is .bat + PyInstaller; no Inno Setup script, no documented
   first-test checklist for Windows-only features.

## Implemented in this upgrade

New `aronic_core/` package (pure Python, no new hard dependencies; optional
backends are lazy-imported and report honest availability):

- `models.py` — Intent, PlanStep, Plan, ActionResult, UIElement, statuses.
- `language.py` — Urdu script / Roman Urdu / English detection + normalize.
- `intent.py` — intent recognition for EN/UR/Roman-Urdu mixed commands,
  including compound commands ("Chrome kholo aur YouTube par motivational
  videos search karo", WhatsApp message to a named contact, YouTube play,
  freelancing inbox/draft requests, file ops, volume/brightness, windows).
- `planner.py` — multi-step plans with tool routing, confirmation flags and
  verify steps after sends.
- `permissions.py` — permission manager: safe actions allowed; send
  message/email, delete, purchase, security/power changes need explicit
  confirmation; emergency stop latch ("Aronic Stop" / "ruk jao").
- `audit.py` — append-only JSONL action history with secret redaction.
- `credentials.py` — OS keyring if available, else environment variables;
  never writes plaintext secrets to disk.
- `files.py` — root-bounded file manager (create/rename/move/copy/delete/
  search) with path-traversal protection; delete is permission-gated.
- `memory.py`, `scheduler.py` — user-controlled preferences (secret-like keys
  refused) and a simple task scheduler.
- `adapters.py` — desktop, browser, WhatsApp (ambiguous contact ⇒
  confirmation, never guess), YouTube, and freelancing/Google service
  adapters using official URLs; each reports `available` /
  `needs_login` / `not_available_on_this_system` honestly instead of
  simulating success. Draft proposal/reply text generation included.
- `voice.py` — wake-word ("Hey Aronic") detection on transcripts, language
  detection hookup, interruptible voice-session state machine, STT/TTS
  adapter interfaces with availability checks for faster-whisper/edge-tts.
- `vision.py` — semantic UI-element model + scoring/finding, OCR and
  screenshot adapter interfaces (optional pytesseract/pyautogui), and a
  verify-after-action check.
- `brain.py` — orchestrator: parse → plan → permission gate → execute via
  tool router → audit; retries only idempotent steps; emergency stop;
  async wrapper.
- Server: new PIN-gated `POST /api/core/plan` (plan + permission preview,
  executes nothing) and `GET /api/core/status` (adapter availability) in
  `aronic.py`; dashboard panel in `index.html` showing core status,
  permission gates and the plan preview. Existing endpoints unchanged.
- Tests: `tests/test_aronic_core.py` (+ module test files) covering intent
  parsing in 3 languages, planner order, permission gates, emergency stop,
  ambiguous WhatsApp contact, file ops in temp dirs, credential handling,
  voice state machine, vision scoring, adapter URL building.
- Packaging: `installer/ARONIC.iss` (Inno Setup), updated `BUILD-APP.bat`
  (bundles `aronic_core`), README setup + Windows first-test checklist.
  Autostart remains opt-in only.

## Needs Windows / user credentials to verify (not claimed as tested)

- Real desktop control (pyautogui/pygetwindow/UIA) on Ali's laptop.
- WhatsApp Desktop/Web live send, YouTube live playback, Chrome profiles.
- Wake word from a real microphone; Whisper/edge-tts latency and Urdu
  accuracy with his accent; Gemini/Ollama live conversation.
- Fiverr/Upwork/LinkedIn/Gmail/Drive/Docs/Sheets/Calendar: adapters open the
  official sites/searches and draft text; anything inside an account needs
  Ali logged in himself. No CAPTCHA/auth bypass, ever.
- PyInstaller exe + Inno Setup installer build on Windows.
