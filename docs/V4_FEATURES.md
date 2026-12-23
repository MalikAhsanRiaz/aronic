# ARONIC AI Features

## Integrated systems
- Brain context (`ConversationContext`), provider fallback (`ProviderChain`),
  default local model **qwen3:8b** (`ollama pull qwen3:8b` installation mein).
- Long-term memory (`ContextMemory`): search/relevance, dedupe, expiry,
  update, stats, export/import. Server: `/api/v4/memory` (PIN lazmi).
- Multi-step tasks (`TaskManager` + `WorkflowEngine`): progress, cancel,
  checkpoint, verify, bounded retry sirf idempotent step par.
  Server: `/api/v4/task`, emergency `/api/v4/stop`.
- Plugins (`PluginManager`): `plugins/<name>/plugin.json` discovery,
  api_version check, action allow-list, enable/disable persist, health,
  load/unload. Sample: `plugins/sample_echo`. Plugin local trusted code
  hai, sandbox nahi.
- Voice settings (`VoiceSettings`): mic selection dashboard se,
  noise suppression, echo cancellation, continuous listening sirf
  consent se, interruption.
- Dashboard Core panel: ARONIC AI status, memory, plugins, Stop button,
  action history, system health. Existing interface/branding preserve.
- Recovery: error classification, timeout helper, checkpoint store.
  Side-effect action (message/delete/purchase) retry nahi hota.

## Test results
- Main suite: 186 tests pass
- Core suite (`tests/`): 126 tests pass
- Total: **396 pass** (186 main + 210 core), JS `node --check` pass, server smoke test pass
  (ARONIC AI status/memory/plugin/stop asal HTTP par)

## Known limitations
- Asal microphone, WhatsApp/Chrome layout clicks, OCR (Tesseract chahiye),
  brightness aur Windows installer yahan test nahi ho sakay — Malik ke
  14-inch Windows laptop par confirm honge.
- Fiverr/Upwork/Gmail waghera official API nahi; open/search/draft hai,
  bhejna user ke haath mein. CAPTCHA/auth bypass nahi.
- Memory local keyword relevance hai, vector/embedding database nahi.
