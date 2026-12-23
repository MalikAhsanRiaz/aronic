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
