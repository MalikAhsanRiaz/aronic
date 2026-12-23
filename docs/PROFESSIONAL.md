# Aronic — Professional Edition

Display name is simply **Aronic**. Project/docs keep the ARONIC AI name.

## Audit baseline (actual)

- Uploaded ZIP and the current source were byte-identical (115 files).
- The reported 413 tests were not reproducible: actual baseline was
  **402 pass** (186 main + 216 core), 0 skipped.
- After this upgrade: **418 pass** (186 main + 232 core), JS
  `node --check` pass, HTTP smoke pass. Windows 10/11 mic, camera,
  clicks and installer are NOT VERIFIED here — Malik's laptop decides.

## What changed

- **Credentials:** Gemini keys no longer live in browser localStorage
  or the plaintext settings backup. On first load they migrate to the
  OS keyring (`keyring` package) and are removed from browser storage
  and the old backup file; afterwards they exist only in page memory
  plus the keyring. Without a keyring, migration reports `pending`,
  the key stays session-memory only, and nothing secret is written to
  disk. Reset also deletes the keyring entry and revokes sessions.
- **Remote access:** LAN still requires the PIN (with lockout), and
  can now issue a hashed, expiring, revocable session cookie
  (`HttpOnly; SameSite=Strict`, `Secure` under TLS). HTTPS for LAN:
  `python aronic.py --lan --tls-cert cert.pem --tls-key key.pem`
  (or `ARONIC_TLS_CERT` / `ARONIC_TLS_KEY`). Without TLS the status
  panel warns plainly that LAN traffic is HTTP — use Tailscale or a
  certificate. No fake "secure" claim.
- **Memory:** normalized dedup (case/space/category variants merge,
  uses/importance preserved), categories, extractive summary.
  Re-remembering a fact keeps its original created date and use count.
- **Operator:** results are verified where checkable (file
  created/moved/recycled, executor `ok:false` is a failure, never a
  success claim). Safe/normal actions retry once on transient
  failure; sensitive actions (message/call/delete) never auto-retry.
- **UI:** red/black professional design system — sidebar navigation
  to every real panel, live status (remote/keyring/session/system
  from real endpoints), task history, smooth transitions,
  focus-visible rings, reduced-motion support, responsive spacing
  for 14-inch laptops and mobile. Previous living-core logo and the
  12 real feature tiles are preserved; no dead controls.
- **Endpoint:** `POST /api/professional` with actions `status`,
  `migrate_credentials`, `get_gemini_keys`, `set_gemini_keys`,
  `clear_gemini_keys`, `memory_summary`, `conversation_summary`,
  `revoke_sessions`; `POST /api/professional/session` issues the
  session cookie. All PIN/local protected like other dashboard APIs.

## Honest limits

- Live Gmail/Calendar/Discord/Slack/WhatsApp need Malik's own
  accounts/tokens; connector tests are mocked.
- Plugin isolation is process-level, not an OS sandbox.
- Marketplace is local, not hosted.
- This is an internal audit, not an external penetration test or
  certification.
