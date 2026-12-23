# Changelog
## Stylish fix — white buttons, clipped tile, ARONIC spelling
- Screenshot faults theek: sidebar nav, chat Copy/Regenerate aur
  search input ke safed button khatam — har button/input/select/
  textarea (dynamic bhi) black/blood-red, color-scheme dark.
- 14-inch par Settings/Providers tile cut hona band: topbar meta
  pills 1500px se neeche chhupte hain, hero/dock grid minmax(0,1fr),
  overflow-x clip, 1240px par core upar + tiles 2 barabar column.
- Room Mode ab pura "ARONIC" bolo likhta hai (C wapas).
- Sidebar full-width barabar stylish nav, chat actions pill style,
  hover glow/spacing/typography cohesive premium hacker look.
- Tests: 462 pass (186 main + 276 core), 3 naye regression tests.
## Black & Blood Red Hacker Theme
- Poora interface aggressive black/blood-red hacker command-center:
  background #050505, panels #0B0B0B, accent #E00000, neon #FF2020.
  Blue/purple/cyan/green accents khatam (status bhi red shades,
  matlab label se saaf), black glass panels, red neon borders,
  digital grid/circuit dots, halki scanning sweep (reduced-motion
  par band), terminal-style headings, bara living-core logo red
  holographic glow ke saath. Buttons plain white nahi — primary
  blood-red gradient, secondary matte black + red border; inputs,
  switches, dropdowns, sliders sab usi theme mein. Har screen par
  ek hi theme, functionality preserve, display sirf Aronic.
- Tests: 456 pass (186 main + 270 core). Detail: docs/HACKER-THEME.md.
## Next-Gen Premium UI
- Premium red/black design system (#08090D/#E53945), grouped collapsible
  sidebar, topbar search/model/notifications/STOP, Ctrl+K command palette.
- Dashboard System Health asal metrics se, conversation management
  (new/search/rename/pin/archive/export/delete), message actions,
  attachment (Vision/Documents), voice waveform, operator state strip,
  settings search/reset. Display sirf Aronic, purana logo preserve.
- Tests: 452 pass (186 main + 266 core). Detail: docs/NEXTGEN.md.

## Unreleased
- Ultimate Professional: CSRF tokens for browser POSTs, same-origin
  CORS (no wildcard), per-IP API rate limiting, one-time LAN pairing
  codes, plugin execution moved out of the main process into an
  isolated worker (resource limits, integrity hash, declared-env
  allow-list, crash recovery), tool registry with schemas/grounding/
  uncertainty labels, memory export checksum + prompt-injection
  guard, operator checkpoints/coordinate normalization/screenshot
  compare, parallel persistent workflows with restart recovery,
  SQLite integrity + encrypted backup, secret-free diagnostics
  export, UI toasts/Ctrl+K search/shortcuts/empty states/loading.
  Prompt claimed 429 tests; reproduced baseline was 418.
  Tests: 442 pass (186 main + 256 core). See TEST-REPORT.md.
- Professional edition: Gemini keys migrate from localStorage/plaintext
  settings backup to the OS keyring (session-memory only without a
  keyring), LAN session cookies (hashed/expiring/revocable) + optional
  HTTPS (--tls-cert/--tls-key) with honest HTTP warning, memory
  dedup/categories/summary, operator result verification + safe-action
  retry (sensitive actions never auto-retry), professional red/black
  sidebar navigation + live status. Display name simply Aronic.
  Tests: 418 pass (186 main + 232 core).
- Red/black theme restored: previous living-core logo back in the
  center (robot removed), display name is simply Aronic, feature
  tiles re-spaced with equal heights for 14-inch and mobile screens.
  Tests: 402 pass (186 main + 216 core).
- Premium holographic workstation UI: central robot orb with glowing
  heart, full ARONIC AI name (logo truncation fixed). Glass tiles are
  ARONIC's real features only (Voice/Live, Chat, Vision, Computer
  Operator, Research, Documents, Workflows/Tasks, Marketplace/Plugins,
  Memory, Guardian Security, Communication, Settings/Providers); each
  tile opens its real panel and shows real endpoint status. Connector
  apps live inside the Communication panel only. Tests: 401 pass.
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
- Docs: FINAL. Tests: 399 pass (186 main + 213 core). GitHub
  auto-publish nahi; sirf user ki ijazat se.
