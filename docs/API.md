# Public API — ARONIC AI
Sab dashboard APIs PIN-protected hain (LAN par). Localhost par PIN nahi.
- `POST /api/agent` {source: chat|voice|dashboard, action: plan|decide|start|cancel|stop|history, goal}
- `POST /api/providers` {action: status|test|models|diagnostics|switch|ask, mode, model, cloud_url, cloud_consent}
- `POST /api/setup` {} — first-run wizard status (OS/Python/Ollama/models/privacy)
- `POST /api/workflows` {action: list|save|delete|export|import|schedule|due|plan, workflow, id, run_at, context}
- `POST /api/v4/memory` {action: settings|enable|disable|retention|remember|search|export|import|clear}
- `POST /api/v4/plugins` {action: list|enable|disable|invoke|config|install|remove|logs}
- Communication connectors, approvals, backup, health: docs/WORKSTATION.md dekho.
Secrets kabhi response/log mein nahi ate.
