# Changelog
## Unreleased
- Vision (image/OCR/local model, camera/screen consent + indicator),
  Computer Operator (preview/approval/STOP/disable, recycle delete),
  local Agent Marketplace (catalog, install/update/uninstall,
  permission approval). Tests: 376 pass (186 main + 190 core).
- Unified agent endpoint (chat/voice/dashboard), provider architecture
  (local Ollama default qwen3:8b, cloud sirf user choice par, cost note),
  API rate limiting + audit log, editable drafts, sent/failed tracking,
  cross-platform detection, open-source guides.
## 2026-12-23
- Communication center, connectors, OAuth, signed WhatsApp webhook,
  XSS-safe dashboard, approvals, emergency STOP, backup/organizer.

## Open-source alpha
- Provider engine: Ollama model detect/select/test, OpenAI-compatible
  cloud, privacy consent (local fail par cloud khud nahi chalega).
- Setup wizard, workflow library, memory ON/OFF + retention.
- Example plugins: file/system/browser/Gmail/Calendar/Discord/Slack.
- Docs: PROVIDERS, API, SDK, SETUP. Tests: 376 pass.

## Stable readiness
- Risk/timeout/STOP hardening, Windows checklist (not verified), issue/PR templates, troubleshooting. Tests: 382 pass.

## Final master
- Research Center (asal citations, consent fetch, SSRF guard, uncertain
  label), Document Tools (PDF/DOCX/XLSX/CSV/TXT/MD analyze + create),
  visual Workflow Builder, Task Engine (dependencies, pause/resume,
  approval, report), optional encrypted memory, Reminders
  (inspect/pause/delete), diagnostics/approvals dashboard.
- Docs: FINAL. Tests: 396 pass (186 main + 210 core). GitHub
  auto-publish nahi; sirf user ki ijazat se.
