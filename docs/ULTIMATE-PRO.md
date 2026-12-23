# Aronic — Ultimate Professional layer

Display name is simply **Aronic**; red/black theme, previous
living-core logo and the 12 real feature tiles are preserved.
Baseline honesty: the prompt claimed 429 tests; reproduced baseline
was 418. Final: **442 pass** (186 main + 256 core), 0 skipped.
See `TEST-REPORT.md`.

## Security

- **CSRF**: `/api/status` issues a hashed, expiring token; the
  dashboard sends it as `X-Aronic-CSRF` on every POST. Browser
  POSTs (with an `Origin` header) without a valid token get 403.
  Non-browser local clients still follow the PIN/local rule.
- **CORS**: preflight only for same-origin/loopback, origin echoed,
  never `*`. Foreign origins get 403.
- **Rate limiting**: per-IP on API POST routes (voice pipeline
  speak/transcribe/wake-check exempt so live conversation is not
  throttled).
- **Sessions**: hashed, expiring, revocable cookie (existing).
- **Pairing**: PC screen creates a one-time 6-digit code
  (5-minute expiry, 5 attempts, stored hashed); the phone redeems
  it once for a normal session cookie. Dashboard button:
  "Phone pairing code".
- Credentials stay in the OS keyring (previous edition); LAN TLS
  via `--tls-cert/--tls-key`, honest HTTP warning otherwise.

## Plugin worker isolation

Plugin code no longer runs in the main process. `load` only
validates the manifest and integrity hash; every `invoke` runs in a
fresh worker process (`aronic_core/ultimate_pro.PluginWorker`):

- action allow-list + enabled check, manifest `sha256` integrity
  check when present (tampered files are refused)
- environment scrubbed of secrets; only manifest-declared
  `ARONIC_*` integration tokens cross (e.g. `ARONIC_GMAIL_TOKEN`)
- POSIX resource limits (CPU, memory, file size, open files),
  JSON-only IPC, output cap, timeout kills the process group
- crash recovery: idempotent actions retry once in a new worker

Honest limit: process isolation, not an OS sandbox — the plugin
still runs as the same user. Only install plugins you trust.

## Tool registry, grounding, uncertainty

`ToolRegistry` tools carry identity, description, input schema
(required/type/enum/range/length, unknown args rejected),
permission level and timeout. Intent selection scores keywords;
sensitive tools refuse without explicit approval. Results are
wrapped with `grounded`, `confidence` and `source` — a failed or
timed-out tool reports `grounded: false`, never invented success.
`uncertainty_report` labels claims supported/uncertain against
real evidence text. Endpoint actions: `tools`, `tool_select`,
`tool_execute`, `uncertainty` on `POST /api/ultimate-pro`.

## Memory

Export carries a SHA-256 checksum; import verifies it, rejects
secret-looking entries and flags prompt-injection lines, which are
never stored. `guard_memory_for_prompt` wraps memory as data (not
instructions) and strips instruction-like lines. Ranked search:
exact phrase > all terms > partial, importance tie-break.

## Operator helpers

Checkpoints that survive restart (secrets redacted before saving),
coordinate normalization/denormalization for resolution-independent
clicks, and block-level screenshot comparison (honest similarity
metric, not pixel-perfect).

## Workflows

`ParallelWorkflowRunner`: persistent runs, independent `parallel`
steps execute in a thread pool, approval steps wait, state is
checkpointed after every batch, and a crashed `running` run is
recovered as `interrupted` and can resume from completed steps.

## Data protection & diagnostics

SQLite `PRAGMA integrity_check` reporting, passphrase-encrypted
backup (PBKDF2 + authenticated encryption; wrong passphrase or
tampering is rejected), and a secret-free diagnostics export
(dashboard button "Diagnostics export" downloads JSON with secrets
redacted — still glance at it before sharing).

## UI

Toast notifications, Ctrl+K panel search with empty state, Ctrl+/
shortcut help, Esc clears search, loading spinners on async
buttons. Safe DOM only — no `innerHTML`.

## Not verified

Windows 10/11 mic/camera/clicks/installer/keyring, live external
accounts, macOS — see `TEST-REPORT.md` and `docs/STABLE.md`.
Marketplace remains a local catalog; no hosted marketplace exists.
