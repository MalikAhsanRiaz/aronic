# Test Report — Aronic Ultimate Professional

Date: 2026-12-23 (Asia/Karachi). Environment: Linux, Python 3.12,
stdlib `unittest` (no pytest in this environment).

## Baseline honesty

The upgrade prompt claimed 429 passing tests. Reproduced baseline
before changes: **418 pass** (186 main `test_aronic.py` + 232 core
`tests/`), 0 failed, 0 skipped. The 429 figure did not reproduce.

## Final results (actually executed)

| Suite | Command | Result |
| --- | --- | --- |
| Main | `python3 -m unittest test_aronic` | 186 pass |
| Core | `python3 -m unittest discover -s tests` | 524 pass |
| **Total** | | **710 pass, 0 failed, 0 skipped** |

Latest additions (agent29): merged-zip proven launcher merge — shortcut/AppsFolder preference, detached exe spawn with cwd, verified candidate/protocol/browser fallback chain, exact launch_attempts diagnostic, no fake ack before verified open (`tests/test_merged_launcher_agent29.py`, 8; mock spawn/window, real Windows laptop confirmation pending). Earlier (agent28): Urdu-script STT transcript parser fix + backend voice-command safety net + diagnostic log (`tests/test_voice_diag_agent27.py`, 8). Earlier (agent26): voice-to-app pipeline restore — generic installed-app commands, STT variants, chat-mic conversation submit, launch verification, identity-safe close/switch (`tests/test_voice_app_restore.py`, 10). Earlier (agent25): central plugin permission gate
(direct-invoke bypass blocked, single-use args-bound token, replay
refused), DNS-rebinding pinned connections for cloud/research,
3D dynamic port discovery, settable trust tier, performance
metrics, premium UI rules — `tests/test_nextgen_upgrade.py` (10).
Earlier: settings/API-key persistence (encrypted vault,
restart simulation, broken-keyring fallback — `tests/test_persistence.py`)
and Windows app/system access (SendInput whitelist, UIA inspect/click,
PC info, browser incognito, tray state — `tests/test_winaccess.py`,
Windows mocked; real laptop confirmation pending).

New tests: 24 in `tests/test_ultimate_pro.py` — CSRF tokens,
CORS same-origin-only, one-time pairing codes with attempt limits,
plugin worker isolation (env scrubbing, declared-env allow-list,
integrity-hash refusal, crash recovery for idempotent actions,
timeout kill), tool registry schema validation / intent selection /
grounded results / sensitive-tool approval gate, uncertainty
labelling, memory export-import checksum, prompt-injection flagging
and guard, ranked memory search, coordinate normalization,
screenshot compare, checkpoint redaction, parallel workflow runner
with approval gate and restart recovery, SQLite integrity check,
encrypted backup round-trip, secret-free diagnostics, UI markers
(toast/shortcuts/search/empty-state/loading), endpoint actions.

Black & blood-red hacker theme added 4 tests in
`tests/test_premium_ui.py` (palette tokens, no blue/purple/cyan/
green accents in the final theme layer or canvas mood colours,
blood-gradient/matte-black buttons and themed inputs, grid/scan/
terminal styling with reduced-motion, larger living-core logo
and responsive breakpoints). Baseline before theme: 452 pass.

Also executed: `node --check` on the extracted dashboard script
(pass), and a real HTTP smoke against a live local server:
`/api/status` 200 with CSRF token, browser POST without CSRF token
403, with token 200, CORS preflight from a foreign origin 403,
same-origin 204 with echoed origin (no wildcard), pairing
create + redeem 200 with session cookie, dashboard page 200.

## Not executed / not verified

- Windows 10/11 hardware: microphone, camera, desktop clicks,
  installer, Credential Manager keyring — verify on the target
  laptop with `docs/STABLE.md` checklist.
- Live Gmail / Calendar / Discord / Slack / WhatsApp accounts —
  need the user's own tokens; plugins report `auth_required`
  honestly until then.
- macOS build/runtime.
- Plugin isolation is process-level with POSIX resource limits,
  not an OS sandbox; on Windows the worker still runs as a separate
  process with timeout kill, but rlimits do not apply.
- This is an internal audit, not an external penetration test or
  security certification.


## New UI — build 2026-12-23-newui1

UI completely scratch se dobara bani (purana markup/CSS kuch nahi bacha), saare features nayi UI mein wire hain. 512 tests pass (186 main + 326 core). Tafseel: docs/AUDIT.md
