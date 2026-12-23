# ARONIC AI Architecture
- `aronic.py` — local HTTP server, dashboard APIs, PIN/rate-limit/audit,
  unified `/api/agent` (chat/voice/dashboard -> same AgentManager),
  `/api/providers`, signed public `/webhooks/whatsapp`.
- `index.html` — dashboard; untrusted text sirf textContent/DOM se.
- `aronic_core/ultimate.py` — agent, approvals, STOP, organizer, backup.
- `aronic_core/workstation.py` — official-API connectors, OAuth, drafts.
- `aronic_core/providers.py` — local Ollama (qwen3:8b) / cloud adapters,
  switching, timeout, connection test, cost disclosure, local privacy guard.
- `aronic_core/platform_info.py` — Windows/Linux/macOS detection;
  support sirf tested platform par claim hoti hai.
- Plugins alag process mein, timeout ke saath; OS sandbox nahi.
