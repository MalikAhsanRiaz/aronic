# Audit — findings aur refactoring plan

Date: 2026-12-24. Scope: asal source par static audit + test run.
Behavior waisa hi rakha gaya; sirf bug/security patches lage.

## Executive summary

Foundation modules (models, intent, planner, permissions, providers)
theek hain. Asal bojh "layer" modules hain: alpha, beta, stable,
final, nextgen, professional, ultimate, ultimate_pro, workstation —
5,357 lines, core ka 54%. `aronic.py` 6,259 lines aur `index.html`
4,597 lines monolith hain. Circular imports nahi mile. Literal
copy-paste kam hai; masla ek hi concept ki kai parallel
implementations hain (memory 7, tasks/workflows 8, plugins 6,
health/readiness 7).

## Risk register (severity order)

| ID | Severity | Jagah | Masla | Hal |
| --- | --- | --- | --- | --- |
| H1 | High | `aronic_core/ultimate_pro.py` PluginWorker | Plugin manifest mein koi bhi `ARONIC_*` secret mang sakta tha | **Patch:** sirf apni service ka token (gmail plugin ko sirf `ARONIC_GMAIL_*`) |
| H2 | High | `aronic_core/providers.py` | `http://127.0.0.1.evil.example` local samjha jata tha; persisted config bina validation | **Patch:** urlparse hostname exact check, init validation/clamp, switch atomic |
| H3 | High | `aronic_core/permissions.py`, `models.py` | `Email_Send`/`shell`/`shutdown` confirmation ke baghair allow | **Patch:** naam normalize, sensitive list bari |
| H4 | High | `aronic_core/beta.py` marketplace | Install approval code/env se bound nahi (TOCTOU), bool fallback | Plan: approval args mein integrity hash + env shamil karo |
| M1 | Medium | `aronic_core/plugin_loader.py` | Symlink plugin, actions string, secret config plaintext | **Patch:** symlink/containment/strict manifest/secret-config reject |
| M2 | Medium | `ultimate_pro.py` worker | Env scrub denylist; Windows par resource limits nahi | Plan: env allowlist, Windows Job Objects |
| M3 | Medium | plugins + `connectors.example.env` | Token naam match nahi karte thay; `.gitignore` kamzor | **Patch:** naam ek, gitignore mazboot, examples mukammal |
| M4 | Medium | `plugins/browser_open`, `file_ops` | Local/LAN URL khul sakta tha; permissions khaali | **Patch:** private host block, asal permissions declare |
| M5 | Medium | packaging | `requirements.lock` asal lock nahi tha; pywebview Linux par toot sakta tha; installer version purana | **Patch:** lock hataya, win32 marker, numpy declare, installer 4.0.0 + LICENSE + arch |
| L1 | Low | core layers | Dead `memory.PreferenceMemory`, unused imports, duplicate stores/redact | PR plan neeche |

Sachai: plugin permissions ab bhi advisory hain — worker same-user
process hai, OS sandbox nahi. Ye docs mein saaf likha hai.

## Refactoring PR roadmap (chhoti, reversible)

1. **PR-0 Hygiene:** unused imports, dead branch, `__pycache__` saaf.
   Risk: na honay ke barabar. Acceptance: 517 tests green.
2. **PR-1 Storage/redact:** ek `storage/json_store.py` + `redact.py`;
   6 atomic-write aur 5 redact copies khatam.
3. **PR-2 Diagnostics merge:** stable/professional/alpha/final/
   ultimate/nextgen readiness ek `diagnostics.py` mein, puranay naam
   shim se zinda.
4. **PR-3 Server extraction:** `server/security.py` +
   `server/services.py`; `_v4_state` dict ki jagah typed container.
   Route naam nahi badlenge.
5. **PR-4 Route table:** handler `routes/*` mein; canonical
   `/api/<feature>` alias, puranay `/api/v4|v5|beta|final` bhi chalein.
6. **PR-5 Visual extraction:** aronic.py ka visual hissa `visual/*`
   mein 3 sub-PRs mein. Windows-only hai — har PR asal laptop par test.
7. **PR-6 Voice/providers dedupe:** ek `pick_ollama_model`, voice IO
   `voice.py` mein.
8. **PR-7 Layer splits:** final/beta/ultimate_pro/ultimate feature
   modules mein, ek layer per PR, re-export shim 1-2 releases.
9. **PR-8 Connectors split:** workstation `connectors/` package mein.
10. **PR-9 UI source split:** `ui/` sources + concat build, natija
    wahi ek `index.html` (build marker mehfooz).
11. **PR-10 Concept merges:** memory aur task/workflow ek engine par;
    `memory.py` deprecate, shims hatao.

Har PR: behavior same, tests green, rollback = PR revert. State file
formats (`memory-v4.json`, `checkpoints.json` waghera) nahi badlenge.

## Verification

```bash
python -m unittest test_aronic            # 186 pass
python -m unittest discover -s tests      # 331 pass
grep -RInE "shell=True|pickle\.|eval\(" --include='*.py' aronic.py aronic_core plugins
```

- Passed: 517 tests, secret scan saaf, provider/permission/plugin
  regression tests (`tests/test_audit_security.py`).
- Unverified: Windows mic/camera/clicks/installer, live accounts —
  asal laptop par hi confirm honge.

## Audio / OS-agent plan

- **PR1 Voice:** mic echo/noise/gain pehle se on hai; voice state
  (Idle/Listening/Thinking/Speaking/Error) screen par saaf dikhta
  hai; barge-in aur "Aronic Stop" maujood. Agla qadam: best-device
  chunna aur calibration screen — asal mic par test lazmi.
- **PR2 OS safety:** tiered trust (read-only/workspace/power-user/
  admin) + dry-run `permissions.py` mein lag gaya; destructive kaam
  confirmation ke baghair nahi. Shell hamesha argv list, timeout ke
  saath, `shell=True` kahin nahi.
- **PR3 UI cleanup:** era modules shim ke saath feature naamoon par;
  imports nahi tootenge (PR-7 roadmap).

Setup: `pip install -r requirements.txt`, model
`ollama pull qwen3:8b`, test `python -m unittest discover -s tests`.
Mic calibration: Windows Settings > Sound > Input mein apna mic
chuno, phir Aronic Voice screen se test karo.

## Agent13 upgrade pass — gap report (2026-12-24)
Fixed (probe se confirm bypass thay): permissions action-variant/unknown/ghalat-tier
(aronic_core/permissions.py), providers SSRF/redirect/cap (providers.py),
plugin manifest/env-scope/nested-secret/symlink (plugin_loader.py),
browser_open private-host, env examples vs runtime keys, requirements bounds.
Voice: VAD/device/STT/wake-stop core mein (voice.py, intent.py); UI mein
isStopCommand, room wake start-only, bare "band karo" shutdown nahi.
Extraction: aronic_core/textutil.py; era map docs/AUDIT.md (koi module dead nahi).
Abhi bhi khula: trust tier settings/UI se set nahi hota (default workspace,
gate workflow/files/tasks mein hai, PluginManager.invoke par direct gate nahi);
plugin identity folder-naam hai, permissions advisory (OS sandbox nahi);
DNS rebinding resolve/pin nahi; browser_open vs browser_open_url naam ka farq;
Windows mic/camera/clicks/installer aur asal lockfile Malik ke laptop par verify honge.
Tests: 576 pass (186 main + 390 core). Commands:
  python -m unittest test_aronic
  python -m unittest discover -s tests

---

# Era modules: usage map, verdicts, deprecation shim plan

Audit date: 2026-12-24. Scope: `aronic_core/{alpha,beta,stable,final,
nextgen,professional,ultimate,ultimate_pro,workstation,adapters}.py`
(6,309 lines total) plus the first extraction out of `aronic.py`
(6,259 lines before, 6,210 after).

Method: `grep -rn` for every `aronic_core.<era>` / `from .<era> import`
across `*.py` (excluding `__pycache__`), AST scan of top-level symbols
for duplicates, and per-symbol external-reference counts. Attribute
dispatch (`pro.readiness`, `up.security_status`) was counted by hand —
a plain import grep undercounts `professional` and `ultimate_pro`.
`desktop.py`, `plugins/` and `marketplace/` import none of these
modules. `aronic_core/__init__.py` re-exports none of them either, so
every consumer imports the era module by its era name.

## Headline finding

**None of the ten modules is dead, and none is safe to delete or merge
wholesale.** Every one is lazily imported by `aronic.py` at runtime
(34 import sites in total) and has a dedicated test file. The era
names are naming debt, not dead code: each module is a grab-bag of
whatever shipped in that release wave, so the fix is rename/split
behind shims (plan below), not removal. `adapters.py` is the exception
— it already has a domain name and is the model the others should
follow.

## Matrix

Import sites = lazy `from aronic_core.<era> import ...` occurrences in
`aronic.py`. Tests = files under `tests/` importing the module.

| Module | Lines | What it actually contains | aronic.py sites (via) | Other core importers | Tests | Verdict |
|---|---|---|---|---|---|---|
| `alpha` | 153 | Setup wizard status, workflow template library, memory settings | 3 (`_workflow_library`, `_memory_settings`, status endpoint `setup_status`) | — | `test_alpha` | **Keep, rename** → `onboarding.py` |
| `beta` | 743 | Vision service, computer operator, local marketplace | 3 (`_beta_vision`, `_beta_operator`, `_beta_marketplace`) | — (imports `ultimate`, `stable`, `vision`) | `test_beta`, `test_stable`, `test_professional` | **Keep, split** → `operator.py` + marketplace; vision part joins `vision.py` |
| `stable` | 24 | Risk levels, Windows checklist, dependency report, readiness | 1 (status endpoint `readiness`) | `beta` (`risk_level`) | `test_stable` | **Merge** into a future `readiness.py` (too small to stand alone) |
| `final` | 776 | Document suite, research engine, workflow builder, task engine, memory vault, reminders, diagnostics | 2 (`_final_services` ×6 classes, `diagnostics`) | — | `test_final` | **Keep, split** — six unrelated services in one file |
| `nextgen` | 246 | Conversation store, notification store, system metrics | 1 (`_nextgen` dispatcher, all 3 symbols) | — | `test_nextgen` | **Keep, rename** → `ui_store.py` |
| `professional` | 167 | Secret-setting migration, remote sessions, conversation summary, remote readiness | 4 (`is_secret_setting` ×2 in settings backup, `_remote_sessions`, `_professional` dispatcher) | — | `test_professional` | **Keep, rename** → `remote.py`; merge its `readiness` into the status unification below |
| `ultimate` | 890 | Approvals, agent manager, file organizer, backup, system health, usage, plugin install/invoke | 11 (approvals/agent/organizer/backup/usage factories, `system_health` ×3, plugin install/remove/invoke endpoints) | `beta` (`ApprovalManager`, plugin fns) | `test_ultimate`, `test_beta`, `test_professional` | **Keep, split** → `approvals.py`/`agent_services.py`; delete dead `_PLUGIN_RUNNER` (below) |
| `ultimate_pro` | 888 | CSRF/CORS, pairing, plugin worker + integrity, tool registry, memory guard/export, coord helpers, checkpoints, parallel workflows, backup crypto, diagnostics export | 7 (CSRF/pairing/tool-registry/parallel/checkpoint factories, `_ultimate_pro` dispatcher, `cors_decision`) | `plugin_loader` (`plugin_integrity_hash`, `PluginWorker`), `ultimate` (`PluginWorker`) | `test_ultimate_pro` | **Keep, split** → `hardening.py` + `plugin_worker.py` + `memory_guard.py` |
| `workstation` | 1,476 | Official-API connectors (WhatsApp/Discord/Slack/Gmail/Outlook/Calendar/iMessage), OAuth refresh, project store, notification center, `Workstation` facade | 1 (`_v5_workstation` → `Workstation` only) | — (imports `credentials`) | `test_workstation`, `test_gapfix`, `test_master` | **Keep, rename** → `connectors.py`; only the facade is public API |
| `adapters` | 946 | Browser/YouTube/WhatsApp/desktop/services adapters returning `ActionResult` | 1 (`core_status`; only `DesktopAdapter` is instantiated, the rest are import-checked) | `brain` (`_default_adapters`, all five) | `test_core_b` | **Keep as-is** — domain name, real consumers |

Notes on "unused-looking" symbols (checked individually, not dead):

- `workstation`'s connector classes, `JsonStore`, `urllib_http` have no
  external references, but they are wired internally through
  `CONNECTOR_CLASSES`/`Workstation`. They are private-by-convention,
  not dead — a rename should underscore or `__all__`-gate them, not
  delete them.
- `beta.validate_manifest`, `ultimate.action_level`,
  `ultimate_pro.redact_secrets`, `stable.windows_checklist` /
  `dependency_report` are used only inside their own module (+tests).
- Genuinely test-only public API: `professional.strip_secret_settings`,
  `ultimate_pro.ranked_memory_search`, `ultimate_pro.denormalize_coord`.
  Keep (documented helpers) or deprecate explicitly — do not silently
  drop, tests assert them.
- `ultimate._PLUGIN_RUNNER` is a true dead duplicate: defined but never
  referenced, because `invoke_plugin_isolated` delegates to
  `ultimate_pro.PluginWorker`, which has its own `_PLUGIN_RUNNER`.
  Safe to delete in the plugin-worker merge.

## Duplicate / overlapping symbols

Exact-name collisions (AST scan of `aronic_core/*.py` + `aronic.py`):

| Symbol | Where | Problem |
|---|---|---|
| `readiness` | `stable.readiness(started=None)` vs `professional.readiness(*, lan, tls, keyring_available, sessions_active=0)` | Incompatible signatures; `aronic.py` calls both. Rename to `stable_readiness` / `remote_readiness` before any merge. |
| `CheckpointStore` | `recovery.CheckpointStore` (re-exported in `__init__`, `save/load_all/load/clear`) vs `ultimate_pro.CheckpointStore` (`save/load/list/delete`, redacts state, returns dicts) | `aronic.py` uses both (`_v4_tasks` vs `_operator_checkpoints`). Rename the latter `OperatorCheckpointStore` + alias shim. |
| `SENSITIVE_ACTIONS` | `models` (17 actions, canonical; `ultimate` imports it) vs `final` (own 7-action subset, used in `_validate_steps`) | Do **not** blindly replace with the `models` set — that silently makes workflow validation stricter. Decide the union deliberately, with a test. |
| `_PLUGIN_RUNNER` | `ultimate` (dead) vs `ultimate_pro` (live) | Delete the `ultimate` copy. |
| `_clean` | `textutil._clean(value, limit=300)` (just extracted) vs `intent._clean(text)` | Different contracts; keep both, rename one when `intent` is next touched. |
| `_redact` / secret hints | `nextgen._redact`, `audit._redact`, `brain._SECRET_KEY`, `final.SECRET_HINTS`, `professional.is_secret_setting`, `ultimate_pro.redact_secrets` | Six secret-scrubbing implementations. Converge on `ultimate_pro.redact_secrets` + `professional.is_secret_setting`; shim the rest. |
| `_now` | `final._now`, `workstation._now` | Trivial; fold into `textutil`-style helpers later. |

Conceptual overlaps (different names, same job — pick one owner):

- **Status/health:** `stable.readiness`, `professional.readiness`,
  `ultimate_pro.security_status`, `ultimate.system_health`,
  `nextgen.system_metrics`, `final.diagnostics`,
  `ultimate_pro.diagnostics_export` — seven surfaces. Unify behind one
  aggregator; keep the individual functions as sections of it.
- **Workflows:** `alpha.WorkflowLibrary` (templates),
  `final.WorkflowBuilder` (user workflows), `workflow.WorkflowEngine`
  (execution), `ultimate_pro.ParallelWorkflowRunner` (parallel runs).
- **Memory:** `alpha.MemorySettings`, `final.MemoryVault`,
  `context_memory.ContextMemory`, `ultimate_pro.memory_export/import/
  guard_memory_for_prompt/ranked_memory_search`.
- **Plugins:** `beta.LocalMarketplace` + `validate_manifest`,
  `ultimate.install_plugin/remove_plugin/invoke_plugin_isolated`,
  `ultimate_pro.PluginWorker/plugin_integrity_hash`,
  `plugin_loader.PluginManager`, `plugins.PluginRegistry`.
- **Risk:** `stable.risk_level`/`RISK`, `ultimate.action_level`/
  `LEVELS`/`HIGH_RISK`, `models.SENSITIVE_ACTIONS`,
  `final.SENSITIVE_ACTIONS` (plus `permissions.py`, out of scope here).
- **Remote/session:** `professional.RemoteSessions` vs
  `ultimate_pro.PairingManager` + `CsrfTokens`.
- **Backup:** `ultimate.BackupManager` vs
  `ultimate_pro.encrypt_backup/decrypt_backup/sqlite_integrity`.
- **Vision/operator:** `beta.VisionService`/`ComputerOperator` vs
  `ultimate_pro.normalize_coord/denormalize_coord/screenshot_compare`
  vs `vision.py` adapters.
- **Summaries:** `final.summarize`, `professional.
  summarize_conversation`, `ContextMemory.summarize`.
- **Notifications:** `nextgen.NotificationStore` vs
  `workstation.NotificationCenter`.
- **WhatsApp:** `adapters.WhatsAppAdapter` (web automation) vs
  `workstation.WhatsAppConnector` (official API) — complementary, keep
  both, but the naming should say so.

## Deprecation shim plan

No big-bang rename: `aronic.py`, tests and docs (`ARCHITECTURE.md`,
`NEXTGEN.md`, `ULTIMATE.md`, `ULTIMATE-PRO.md`, `AUDIT.md`) all name
era modules, and `BUILD-APP.bat` packages them via
`--collect-submodules aronic_core` (new module names are picked up
automatically; nothing to change there).

1. **Rename one module at a time**, smallest first (`stable` →
   merged into `readiness.py`, then `alpha` → `onboarding.py`,
   `nextgen` → `ui_store.py`, `professional` → `remote.py`,
   `workstation` → `connectors.py`). Splits (`beta`, `final`,
   `ultimate`, `ultimate_pro`) come after their symbols have a single
   owner per the overlap table.
2. **Leave a shim** at the old path for at least one release:

   ```python
   # aronic_core/alpha.py -- deprecated shim, remove after <release>
   """Deprecated: use aronic_core.onboarding. Kept for backward compat."""
   import warnings as _warnings
   from .onboarding import *  # noqa: F401,F403
   from .onboarding import (  # noqa: F401  (explicit, for type checkers)
       MemorySettings, WorkflowLibrary, setup_status)
   _warnings.warn("aronic_core.alpha is deprecated; "
                  "use aronic_core.onboarding",
                  DeprecationWarning, stacklevel=2)
   ```

   Identity must be preserved (`alpha.WorkflowLibrary is
   onboarding.WorkflowLibrary`) — re-export, never copy-paste, exactly
   like the `textutil` extraction below. For symbol renames
   (`readiness`, `CheckpointStore`) alias the old name in the same
   module first, warn, then move.
3. **Update internal consumers in the same change** (`aronic.py`
   factories/dispatchers, sibling core modules, tests, docs) so the
   shim only serves external/unknown importers. Grep must show zero
   internal `aronic_core.<era>` imports before a shim is deleted.
4. **Delete shims only after** a release with the warning in place and
   a clean grep; keep the era test files until then (rename them with
   the module, e.g. `test_alpha.py` → `test_onboarding.py`, keeping
   test bodies unchanged).

## First extraction from aronic.py: aronic_core/textutil.py

Moved verbatim (bodies byte-identical except `prepare_tts_text`'s
inner `import re` hoisted to module top):

- `_TTS_EXPANSIONS`, `prepare_tts_text` — TTS preparation
- `_WHISPER_PROMPT_ECHOES`, `_clean_transcript` — transcript cleanup
- `normalize_model_name`, `_clean`, `_phone_digits` — normalisers

`aronic.py` re-imports all seven names at the top, so
`aronic.prepare_tts_text is aronic_core.textutil.prepare_tts_text`
(identity, not a wrapper) and every existing caller/test is unchanged.
`tests/test_extraction.py` pins identity + behaviour (11 tests).

Caveats, honestly:

- Monkeypatching `aronic._TTS_EXPANSIONS` /
  `aronic._WHISPER_PROMPT_ECHOES` no longer affects the functions;
  patch `aronic_core.textutil` instead. Nothing in the repo did this.
- `aronic.py` now imports `aronic_core` at startup (previously all
  core imports were lazy), which runs `aronic_core/__init__.py` and
  its `brain`/`voice`/`plugin_loader` imports. Measured cost is
  negligible (whole `import aronic` ≈ 0.16 s, stdlib only), but the
  coupling is real: a broken sibling module can now break launcher
  startup. Follow-up before more extractions: make
  `aronic_core/__init__.py` lazy (PEP 562 `__getattr__`) so importing
  a leaf module like `textutil` drags in nothing else.
- PyInstaller packaging is already safe: `--collect-submodules
  aronic_core` in `BUILD-APP.bat` includes `textutil` automatically.

Next extraction candidates, in order: search-text helpers
(`_yt_tokens`, `_phonetic_key`, `_edit_distance`,
`_correct_search_query`, `_MISHEARD_QUERY`, `_YT_STOP`/`_YT_PENALTY`)
into `textutil` or `searchtext.py`; then app-name normalisation
(`_norm_app_name`, `find_installed_app*` scoring). Leave
`_host_allowed`/`_origin_allowed`/`check_pin` until the security
surface is reviewed as a whole — they are pure but security-critical.

## Agent21 Ultimate operator gap report
- Supplied zip hash current agent20 ZIP se identical tha; source replace nahi kiya.
- Pehle se tha: app discovery/launch, social fallback, shutdown/restart, volume, file search, mind/planner, voice wake/barge-in, memory controls.
- Gap jo band hue: window close/minimize/maximize/restore/switch/running detect, hibernate/sign-out, brightness, disk/Wi-Fi/Bluetooth status, screenshot action, organize dry-run, tool registry verification/recovery/history, compound workflow executor, UI activity/history.
- Unverified: asal Windows windows/apps/power/brightness/Wi-Fi/Bluetooth Malik ke laptop par; plugin permissions advisory (OS sandbox nahi); trust tier settings se set nahi hota.

## Agent22 signature feature matrix (Jarvis + GRONI archives)
- Inventory: Jarvis 55 files (27 modules: agents/app/audio/brain/briefing/browser/compat/config/dialog/docs/extras/extras2/face/features/memory/modes/net/newsdesk/panel/pcinfo/services/skills/sysinfo/tray/tts/ui/urdu/winctl + tests/installer; koi LICENSE nahi, is liye sirf ideas, code copy nahi). GRONI 38 files (agents base/file/personality/planner/system/web, core executor/llm/memory, cli, config, langdetect/safety, voice stub, tests; pyproject MIT likha hai magar LICENSE file maujood nahi, is liye clean-room implementation).
- Pehle se Aronic mein tha: wake/barge-in, app discovery/control, operator/system, mind/planner/memory, briefing/news, research/docs/reports, WhatsApp/YouTube visual, Urdu/Roman, characters/mood, 3D mode, plugins/security.
- Naya add (aronic_core/signature.py, brain + /api/signature + UI wired): filler/punctuation command cleanup, language detect, spoken Roman-Urdu calculator, unit + currency conversion, persistent to-do, focus/pomodoro, prayer times (Aladhan), weather (Open-Meteo), clipboard read/summarize, repeat/do-again context.
- Skip kyun: Groq-only brain (Aronic local qwen default + optional cloud pehle se), FAISS/LangGraph heavy deps, Tkinter HUD/tray duplicate UI, arbitrary python execution (security), fake demo/agents jo reports se pehle se cover hain, Jarvis face duplicate orb/characters.
- Network features fixed public endpoints par hain, fail par sach; asal laptop/internet par confirm Malik ka.

## Agent24 Jarvis app/system access (deep audit)
- Jarvis modules dobara deep parhe: winctl (SendInput keyboard/media,
  foreground window, mouse-corner failsafe), pcinfo (Start apps,
  running windows, disk/IP/wifi/uptime/OS, brightness), sysinfo
  (CPU/RAM/battery), browser (preferred browser, incognito/new
  window), services (weather/news/search — Aronic mein pehle se),
  tray (pystray background), panel (Tkinter popup — orb UI duplicate,
  skip), skills (AppIndex, close/switch, media, shortcuts, power
  confirm, file find — zyada tar operator mein pehle se tha).
- Naya clean-room `aronic_core/winaccess.py`: InputController
  (whitelist keys/hotkeys/media, unicode typing + abort failsafe,
  scroll), UIAccess (foreground elements inspect, naam se click
  Invoke/click, Value pattern text), SystemAccess (uptime/IP/OS,
  whitelist Windows services status sirf parhna), BrowserAccess
  (chrome/edge/firefox/brave discovery, incognito/new-window,
  http/https validate), tray_status (pystray optional, sach).
- Wiring: ALLOWED_ACTIONS + perform_action branch, operator
  registry tools, /api/operator/status access block, Roman Urdu
  commands (gaana pause/chalao, agla gaana, naya tab, fullscreen,
  enter dabao, scroll neeche, konsi window saamne hai, screen par
  kya hai, X par click karo, pc info, services ki halat, incognito
  youtube kholo, X installed hai), Operator activity buttons.
- Security: arbitrary shell/Python nahi, hotkey/key/service
  whitelist, URL validate, destructive confirm pehle jaisa.
  Asal SendInput/UIA/tray Malik ke Windows laptop par confirm hoga.

## Agent25 Ultimate Master Upgrade — checklist sachai
- Baseline: supplied ZIP hash delivered agent24 se identical tha;
  baseline 670 pass (186+484) reproduce hua.
- Done: plugin central gate (direct bypass band, token replay/args
  binding), DNS rebinding pinning (cloud + research, redirect
  revalidate), 3D dynamic port (runtime.json + probe), trust tier
  settings/API, performance metrics (threads/process memory),
  premium black/red UI (bara orb, no white buttons, no clipping,
  responsive, core states), resource-warning fixes, docs.
- Preserve: orb identity, voice/characters, settings/API-key
  persistence, display sirf Aronic (version suffix nahi).
- Limits (sach): plugin isolation process-level hai OS sandbox
  nahi; GPU utilization naapa nahi jata; asal Windows
  mic/camera/UIA/tray/installer Malik ke laptop par confirm hoga;
  index.html/aronic.py monolith ka mukammal split is build mein
  nahi hua (gradual extraction pehle se jari hai, netguard naya
  module usi simt hai); hosted marketplace nahi, local hai.

## Agent29 merged-zip launcher merge
- Comparison: merged zip sirf Start Menu/Desktop `.lnk` (`os.startfile`) aur AppsFolder/UWP (`explorer.exe shell:AppsFolder\...`) launch karta tha. Agent28 registry/App Paths/common-folder `.exe` aur builtin commands bhi rakhta tha, lekin ranking qareebi score par exe ko proven shortcut/UWP se aage kar sakti thi, builtin shortcut bypass karta tha, `perform_action` ka default plain `Popen` cwd/devnull/process-group nahi deta tha, aur window verify fail honay par agli candidate try nahi hoti thi.
- Merge: shortcut -> AppsFolder -> exe -> builtin/protocol/browser verified chain; exact match par choice sawal nahi; direct exe/Chrome `_spawn_detached` (cwd, DEVNULL stdio, close_fds, Windows CREATE_NEW_PROCESS_GROUP|DETACHED_PROCESS); WhatsApp protocol phir web, social/site browser, Chrome installed shortcut phir URL fallback.
- Ack timing: open actions par spoken ack/narration verified result se pehle nahi; diagnostic `launch_attempts` mein method/target/verified/exact error.
- Tests: 710 pass (186 main + 524 core), 8 naye mock spawn/window tests. Asal Windows apps/mic Malik ke laptop par confirm hongay; yahan real launch claim nahi.
