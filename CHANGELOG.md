## Audit security patches

- Provider URL validation sakht (spoof local URL reject), persisted
  config validate/clamp, switch atomic. Plugin ko sirf apni service
  ka token milega. Permission naam normalize + sensitive list bari.
- Plugin manifest strict (actions list, api_version, .py entry,
  symlink reject), secret config reject, browser plugin local/LAN
  URL block, token naam ek jaisay, .gitignore mazboot, CI workflow,
  installer version sync. Tafseel: docs/AUDIT.md
- 516 tests pass (186 main + 330 core).

## GitHub saaf update (build 2026-12-23-agent11)

- README dobara likha: Windows + Kali installation, requirements,
  model (`qwen3:8b`, halke fallback), istemaal aur honest limits.
- Izafi purani version docs GitHub se hatayi gayin; zaroori docs
  (install, architecture, API, plugin, security, troubleshooting)
  reh gayin. Koi secret/personal data nahi.
- 512 tests pass (186 main + 326 core), dobara run karke verify.

## Voice/UI glitch fix, nerves khatam (build 2026-12-23-agent11)

- Nerve connection lines/pulses bilkul hata diye; baqi magical
  motion waisa hi, lekin smooth: blur-filter animation khatam,
  backdrop blur halka, sparkles kam — flicker/jank nahi.
- Awaz ruk-ruk bug: chhotay jumlay jod kar lamba tukra, poori
  speech queue pehle se prefetch + audio warm, server TTS cache.
  Pehla tukra foran, baqi boltay hue tayyar — beech khamoshi nahi.
- 512 tests pass (186 main + 326 core).

## Magical motion har cheez mein (build 2026-12-23-agent10)

- Entrance stagger panels/tiles/cards par, view transition blur+scale,
  robot palak jhapakta hai, dil dhadakta hai, kaan/base glow, sparkles
  robot ke gird, nerve energy tez.
- Hover lift/glow, button press scale + ripple, chat messages slide-in,
  status pulse, loading shimmer, numbers gin kar badalte hain (counters).
- Feature tiles se robot tak nerve jaisi branching glowing
  connections, energy pulses safar karti hui, saaf nazar ati hain.
- Performance-safe transform/opacity, reduced-motion par sab band.
- 506 tests pass (186 main + 320 core).

## Kal walay characters + model detection (build 2026-12-23-agent9)

- Dec22 Ultimate walay characters wapas: Assistant, Mentor, Friend,
  Guardian (wahi andaaz aur greeting), Mood (Calm/Khush/Guardian/
  Neend/Josh, robot ka rang badalta hai), aur apna custom character
  (naam, tone, hidayat). Settings mein hain, layout waisa hi.
- Awazain wahi kal wali: Asad, Uzma, Gul, Salman, Swara, Madhur,
  Gemini Charon/Puck/Kore/Fenrir/Aoede.

## Model detection fix (build 2026-12-23-agent8)

- Purani saved model setting jo ab installed nahi thi, wo "model not
  found" deti thi. Ab installed models har dafa detect hote hain:
  qwen3:8b pehle, warna jo bhi installed ho, stale setting khud
  theek ho jati hai (UI, backend proxy aur provider engine teeno).
- Upar saaf status: "Local · qwen3:8b tayyar hai", Ollama band ho ya
  model na ho to Roman Urdu mein wajah aur hal.
- Chat se pehle dobara detect, har 30 second aur screen par wapis
  ane par refresh. /api/status mein bhi ollama halat.
- 506 tests pass (186 main + 320 core), mock Ollama server tests ke
  saath.

## Active button saaf nazar aye (build 2026-12-23-agent7)

- Malik: jo button active kro wo transparent rehta hai. Ab active module/tile/mode/tab/toggle solid red fill, bright border, glow aur \u2713 nishan ke saath; aria-current/aria-pressed bhi lagta hai. Live/Room/Auto/Gemini Live/mic active halat saaf dikhti hai.
- Voice agent6 aur features waisay hi.

## Awaz Dec22 Ultimate wali wapas (build 2026-12-23-agent6)

- Malik: kal Dec22 Ultimate mein awaz bilkul theek thi. Wahi proven
  voice pipeline restore: aik hi speech queue, speak() line mein
  lagta hai pehli awaz kaatta nahi, ack priority par aage, TTS cache
  + agla jumla prefetch, stop par pending awaz resolve (queue phanse na).
- Stream jumlay aik dafa queue mein, poora jawab dobara nahi (double band).
- Live Mode jawab ki awaz khatam honay ke baad sunta hai (tail cut band),
  Room Mode bolte hue apni awaz echo nahi sunta, mic echoCancellation.
- Gemini PCM chunks aik ke baad aik, duplicate chunk guard.
- 484 tests pass (186 main + 298 core).

# Changelog

## Malik ka dashboard code UI (build 2026-12-23-agent4)
- Diya hua HTML dashboard design home par lagaya: topbar, command center, teen column workspace, central robot circuit lines, module grid, right rail, bottom strip. Modules asal views, panels asal API data, fake stats nahi, Google Fonts dependency nahi.
- Tests: 481 pass (186 main + 295 core).

## Agent pehli screen par — robot center, box compact neeche (build 2026-12-23-agent3)
- Malik screenshot fix: robot open karte hi center mein nazar aata hai; baray khaali dashboard box chhoti strip ban kar neeche shift. Left 4 tiles (Chat, Voice, Vision, Operator), right 4 (Research, Memory, Guardian, System) nerve circuit lines se robot se jude; baqi features (Documents, Automation, Plugins, Connect) neeche row mein.
- Tests: 481 pass (186 main + 295 core).

## Agent workstation copy — black/red hacker (build 2026-12-23-agent2)
- Malik correction: tasveer copy karo, purani left sidebar nahi. Full-screen workstation scene: peeche bara glass dashboard (search/nav list, Communication Overview, Tasks, Agent Status), right side monitors (Active Projects, Network Status), center robot platform base + holographic ring par, sides par feature tiles circuit lines se jude, bottom platform controls.
- Theme tasveer ka, colour black + blood-red hacker (blue khatam); display sirf Aronic, Developed by Malik Ahsan, asal data panels, saare features preserve.
- Tests: 480 pass (186 main + 294 core), 3 naye agent2 tests.

## Agent workstation UI — robot agent home (build 2026-12-23-agent1)
- Malik ki tasveer jaisa home scene: center cute white robot agent (glowing blue eyes, smile, orange heart, holographic base), peeche glass workstation panels asal data ke saath (Communication/Tasks/Agent Status/Projects/Network).
- 12 feature tiles dono sides bikhray, glowing circuit lines se robot se jude, click par asal views; blue holographic glass, display sirf Aronic, Developed by Malik Ahsan.
- Saare 14 views/features/APIs/behaviours preserve, responsive 1380/1080/620, safed button/clipping nahi, reduced-motion safe.
- Tests: 477 pass (186 main + 291 core), 3 naye agent workstation tests.

## Original UI — start wala look wapas (build 2026-12-23-uploaded1)
- Malik ne kaha wahi start wala UI: buttons-only VIP black/red, living-core logo, "Developed by Malik Ahsan" tag, display sirf Aronic, koi izafi clutter nahi.
- Solar/magic layers (orbit planets, golden rays, particle field, cursor glow) hata diye; home par core + 12 saaf feature buttons, saare 14 views/features/APIs preserve.
- Original palette: bg #050507, glass panels, red #ff2e4d / deep #c1121f.
- Tests: 474 pass (186 main + 288 core), UI tests original look par update.

## Solar UI — solar system home (build 2026-12-23-solar1)
- Home pura solar-system scene: beech mein Aronic core sooraj, gird do orbit rings par 12 feature planets ghoomte hain (click par asal view khulta hai), peeche golden rays.
- Features dono sides divide: left 6, right 6; black + blood-red + golden combination.
- Responsive: 1380/1080/620 breakpoints, mobile par center upar aur sides stack, reduced-motion par orbit/rays band.
- Tests: 474 pass (186 main + 288 core), 3 naye solar tests.

## Magic UI — cinematic command center (build 2026-12-23-magic1)
- UI dobara completely stylish/magical: particle field with light
  trails, cursor glow, aurora + grid backdrop, glass depth layers,
  energy rings, floating living core, gradient typography.
- Ambient glow state ke saath badalta hai: listening / thinking /
  speaking par roshni aur particles tez, voice waveform magic.
- Cards par mouse light + halka 3D tilt, view transitions blur/scale
  ke saath, staggered rise, button shine sweep. Reduced-motion par
  sab animation band; particles ~30fps aur tab chhupa ho to rukay.
- Saare 14 views/features/APIs preserve, display sirf Aronic,
  safed button nahi, clipping nahi, 14-inch/mobile responsive.
- Tests: 468 pass (186 main + 282 core), 4 naye magic tests.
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
- Tests: 464 pass (186 main + 278 core), 3 naye regression tests.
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


## New UI — build 2026-12-23-newui1

UI completely scratch se dobara bani (purana markup/CSS kuch nahi bacha), saare features nayi UI mein wire hain. 464 tests pass (186 main + 278 core). Tafseel: docs/NEW-UI.md
