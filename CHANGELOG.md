## 2026-12-24-agent29 — merged-zip launcher asal merge
- Malik: "kehta hai open kar raha lekin karta nahi, jo zip di hai us ke saath merge kar do." Merged zip ka proven execution path (Start Menu/Desktop shortcut `os.startfile` + AppsFolder `explorer.exe shell:AppsFolder`) current agent28 mein asal launcher bana; UI/settings/features/security preserve, blind replace nahi.
- Asal farq: current expanded discovery registry/common `.exe` ko qareebi score par shortcut/UWP se aage kar sakti thi; builtin apps installed shortcut bypass karte thay; plain `Popen` default cwd/devnull/process-group bypass karta tha; spawn ke baad window na aye to agli candidate/protocol/browser koshish nahi hoti thi, sirf message ata tha.
- Ab ranking shortcut -> AppsFolder -> exe -> builtin hai; exact app par ghair-zaroori choice nahi; har candidate spawn + window verify hota hai, fail par agli candidate, phir protocol/site/browser fallback. Direct exe/Chrome detached spawn, sahi cwd, stdio DEVNULL, Windows alag process group.
- App-open par pehle fake ack/"kar raha hon" nahi bolta; verified natija ke baad hi bolta hai. Result/diagnostic mein `launch_attempts` (method, verified, exact error) screen aur voice diagnostic log tak jata hai.
- 710 tests pass (186 main + 524 core), 8 naye tests/test_merged_launcher_agent29.py (mock spawn/window). Asal apps Malik ke Windows laptop par confirm hongi.

## 2026-12-24-agent28 — merged voice race
- Malik ki aronic-jarvis-merged.zip ka working mechanism port: browser STT alternatives + Whisper parallel race, candidate scoring (saaf hukm jeete), VAD silence stop, filler/misheard/edit-distance safai frontend+backend. Blind replace nahi, UI/settings/security preserve.
- 702 tests pass (186 main + 516 core), 4 naye tests/test_merged_voice_race_agent28.py. Asal mic/apps laptop par confirm.

## 2026-12-24-agent27 — Voice app hukm LLM refusal fix
- Asal wajah: browser ur-PK aur Whisper 'ur' Urdu script transcript
  dete hain (masalan "واٹس ایپ کھولو"), frontend parser sirf Roman
  samajhta tha — hukm miss hokar LLM tak jata tha aur jawab ata
  tha "main open nahi kar sakta", app khulti hi nahi thi.
- Urdu script -> Roman map (apps + kholo/chalao/band karo), Roman
  variants (khol do, open kar do, mujhe X kholo, X ko kholo).
- Backend deterministic safety net /api/voice-command: parser miss
  par bhi app hukm LLM tak nahi jata, existing launcher chalta hai.
- Browser STT error/interim transcript phenka nahi jata; WebView2
  mein speech fail ho to Whisper hamesha try hota hai.
- Voice diagnostic screen par (suna/action/natija/error) aur
  profile mein voice-diagnostic.log; error bol kar bhi batata hai.
- 698 tests pass (186 main + 512 core), 8 naye
  tests/test_voice_diag_agent27.py. Asal mic/apps laptop par confirm.

## 2026-12-24-agent26 — Voice-controlled PC restore
- Asal break fix: frontend parser sirf 5 apps ko launcher tak
  bhejta tha; VS Code/Camera/CapCut/koi bhi installed app LLM par
  gir kar khulti hi nahi thi. Ab har "X kholo/open karo/chalao"
  aur "open X" existing launch_installed_app/_visual_generic_app
  tak jata hai (duplicate launcher nahi banaya).
- Wake prefix (Aronic), STT variants (watsap, you tube, face book,
  insta gram, tik tok, krom, notpad, kalkulator) normalize hotay
  hain; main mic/Voice/Live/Room/chat mic/text sab sendChat se
  aik hi pipeline. Chat mic conversation mode (Settings toggle,
  default ON) mein hukm foran bhejta hai, sirf box mein nahi likhta.
- Launch ke baad window/process verify; na mile to jhooti kamyabi
  nahi, sach bolta hai. Ambiguous app/window par choice poochh kar
  number/naam se wahi hukm chalta hai.
- App close/minimize/maximize/switch/current window/YouTube tab
  close; close sirf verified process identity par, ambiguous par
  sawal. Builtin Chrome/Spotify se cmd /c start hata diya.
- 690 tests pass (186 main + 504 core), 10 naye
  tests/test_voice_app_restore.py. Asal mic/apps laptop par confirm.

## 2026-12-24-agent25 — Ultimate Master Upgrade (next-gen)
- Central plugin permission gate: permissioned plugin direct
  invoke/marketplace/API har rastay se approval ya exact
  plugin+action+args se bandha single-use token mangta hai;
  replay aur args-badal kar token nahi chalta.
- DNS rebinding band: cloud provider aur research fetch host
  resolve karke har IP public check karte hain, connection usi
  validated IP par pin hota hai, TLS hostname asal host se verify,
  har redirect dobara validate (`aronic_core/netguard.py`).
- 3D mode dynamic port: server asal port runtime.json mein likhta
  hai, 3D --port/env/runtime/probe se khud dhoondta hai.
- Trust tier settings/API se settable (confirm + save, ghalat naam
  fail-closed read-only); performance metrics mein threads/process
  memory, GPU naap na sakne par sach (fake nahi).
- Premium UI: bara orb core (620px), obsidian/blood-red glass,
  koi safed button nahi, panels clip nahi hotay (minmax(0,...),
  overflow visible), core states executing/processing/success/
  interrupted, focus-visible, reduced-motion, 1366/1180/760
  responsive. Display sirf Aronic, orb/voice/settings preserve.
- Resource warnings fix: test server close, plugin timeout pipes.
- 680 tests pass (186 main + 494 core).

## 2026-12-24-agent24 — Jarvis app/system access baqaida apply
- Jarvis ke winctl/pcinfo/browser/tray/skills modules deep audit;
  clean-room `aronic_core/winaccess.py` (code copy nahi, LICENSE
  maujood nahi tha): SendInput keyboard/media/hotkey/scroll/type
  (mouse-corner failsafe), UIA element inspect/naam se click/text
  set, active window, PC info (uptime/IP/OS), whitelist services
  status, browser incognito/new-window, tray halat, installed check.
- Roman Urdu commands + Operator activity card + registry tools.
  Arbitrary shell/Python nahi, har action whitelist.

## 2026-12-24-agent23 — settings/API key hamesha save
- API key ab keyring na ho to bhi encrypted vault (Windows DPAPI)
  mein profile folder mein save hoti hai; restart/reinstall par
  wapis milti hai, bar bar configure nahi karna parta.
- Settings/mood/character/layout/model restore screen par asal
  mein lagta hai; cloud API key bhi save hoti hai (masked dikhti hai).
- 658 tests pass (186 main + 472 core).

## Final ZIP (build 2026-12-24-agent23)

## 2026-12-24-agent22 — signature features
- Malik ke Jarvis/GRONI archives complete parhe; clean-room signature module: command cleanup, language detect, Roman-Urdu calculator, units/currency, persistent to-do, focus/pomodoro, namaz auqaat, mausam, clipboard summary, repeat/do-again. Brain + /api/signature + UI wired.
- 649 tests pass (186 main + 463 core).

## 2026-12-24-agent22 — Ultimate operator
- Naya aronic_core/operator.py: AppController (khuli apps, close/minimize/maximize/restore/switch, verify + recovery), SystemController (sleep/hibernate/lock/sign-out/shutdown/restart confirm ke saath, volume/brightness, CPU/RAM/disk/battery/Wi-Fi/Bluetooth status, screenshot, file search, organize dry-run/confirm, folder banana), ToolRegistry (confirm gate, verification, recovery retry, history/audit), WorkflowExecutor (multi-step plan, progress, fail par sach).
- UI: "chrome band karo", "whatsapp minimize karo", "khuli apps", "system halat", "screenshot lo", "brightness 70", "downloads organize karo", "chrome kholo, youtube open karo aur ... search karo" workflow; Operator view mein Agent activity card (khuli apps/system/history).
- Display sirf Aronic, version suffix nahi; orb UI/voice/characters preserve.
- 641 tests pass (186 main + 455 core), Windows mock se verify; asal laptop test Malik ka.


## 2026-12-24-agent20 — har installed app + strong mind
- App discovery: Start Menu/Desktop shortcuts, UWP AppsFolder, registry (Uninstall/App Paths), common install folders; cache refresh.
- Fuzzy/Roman Urdu naam match (vs code, word, eksel, krom, watsap), ambiguous naam par sawal, na mile to Roman Urdu error + qareebi tajweez, mashhoor site browser fallback sirf installed na ho to, window saamne.
- Mind (aronic_core/mind.py): Urdu/Roman/English mixed samajh, context (us ko/wo wala), task planning, tool selection, ambiguity par clarification, action se pehle self-check, correction/preference se seekhna, deterministic command pehle aur qwen3:8b LLM fallback.
- 625 tests pass (186 main + 439 core).


## 2026-12-24-agent19 — social apps + shutdown/restart fix

- WhatsApp/Facebook/Instagram/TikTok/YouTube har shakal mein khulte hain (kholo/open karo/open X/insta/fb/yt), installed app pehle warna browser, WhatsApp web fallback.
- Shutdown/restart ki Dec22 wali shaklein wapis (laptop band kar do/off karo/restart kar do), bare "band karo" awaz rokna hi hai, shutdown cancel alag.

## 2026-12-24-agent18 — upgraded zip orb-core UI

- Malik ke aronic-upgraded.zip wala UI: app-shell (feature sidebar | living orb stage | right panels), particle orb core, asal data/views, features preserve.

## 2026-12-24-agent17 — optional Ursina 3D mode
- Malik ka Ursina 3D HUD code optional mode bana: aronic_3d.py + START-3D.bat.
- Card click par browser mein asal Aronic view khulta hai, status /api/status se asal data, server band ho to offline.
- Web UI (agent16 simple home) bilkul waisi hi hai. Ursina optional hai, requirements mein note hai.

## 2026-12-24-agent16 — simple home UI, 3D iso hataya
- Malik: agent15 3D UI tabah ho gaya — iso deck/conduits/pedestal khatam.
- Simple home: topbar ARONIC + status, Communication/Tasks/Agent Status panels asal API data, center robot ring, feature grid cards (active solid red), output panel.
- Backend/security/voice/model/settings sab preserve. 582 tests pass (186 main + 396 core).


## 2026-12-24-agent15 — 3D Isometric Command Center
- Malik reference UI exact baseline: deck perspective, HUD cards asal API data, left/right tile rails conduits robot pedestal, state bar asal voice state se sync.
- 583 tests pass (186 main + 397 core).


## 2026-12-24-agent14 — zero-bloat cleanup + UI arrangement settings
- Docs 25 stub files hataye; sirf README, ARCHITECTURE, SECURITY, AUDIT, CHANGELOG (era map AUDIT mein merge).
- Dead duplicate ultimate._PLUGIN_RUNNER hataya (live copy ultimate_pro mein).
- Monolith extraction: server config/security aronic_core/server_security.py mein, aronic.py re-export (compat).
- UI Arrangement settings (ui-settings.css/js): presets Focus/Voice-Live/Workstation/Reset, panel toggle, dock, density, accent, typography, motion toggle, Alt+1/2/3/0 shortcuts, mic/VAD/barge-in/trust indicator, localStorage schema v1 + export/import + corrupt fallback.
- 581 tests pass (186 main + 395 core).


## 2026-12-24-agent13 — upgrade pass (jo refactor reh gaya tha)
- Security enforcement: action-name variants (email.send, EmailSend) ab confirmation se nahi bachte; unknown action power-user tier; ghalat trust-tier fail-closed read-only; cloud URL SSRF (private/metadata/numeric IP) band, redirect par Authorization leak band, 2MB response cap; plugin manifest strict (env sirf apni service, nested secret reject, symlink state write refuse); browser_open private host band.
- Voice: core VAD (800ms hangover, pre-roll, adaptive noise floor), mic device selection stale-id safe, STT Roman Urdu config (invalid roman_ur language fix, model cache, hallucination safai), wake sirf jumlay ke shuru par, stop words ruko/band karo (bare band karo ab shutdown NAHI, sirf pc/laptop band karo), UI voice state sync.
- Monolith pehli extraction: aronic_core/textutil.py (TTS/transcript/model-name helpers), naam wohi, behavior wohi. Era modules ka map docs/AUDIT.md mein — koi dead nahi, rename/shim plan likha hai.
- Env examples runtime keys se match; requirements upper bounds + lock dobara banane ka tareeqa.
- 576 tests pass (186 main + 390 core).

- Audit security patches, tiered trust modes aur voice state ke saath
  final saaf ZIP dobara banayi gayi.
- 517 tests pass (186 main + 331 core), dobara run karke verify.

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

UI completely scratch se dobara bani (purana markup/CSS kuch nahi bacha), saare features nayi UI mein wire hain. 464 tests pass (186 main + 278 core). Tafseel: docs/AUDIT.md
