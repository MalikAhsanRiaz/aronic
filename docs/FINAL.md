# ARONIC AI — Final Master

Naam hamesha simple **ARONIC AI** hai. Local AI default hai, cloud sirf
user ki wazeh ijazat se. Koi mandatory account/subscription/telemetry nahi.

## Research Center (`/api/final/research`)
- Source text paste karo ya ijazat (consent checkbox) se URL fetch karo.
- Citations sirf asal diye gaye/fetched sources ki hoti hain — koi
  source, quote ya number invent nahi hota. Baghair source report nahi banti.
- Ek source ho ya sources ke numbers mukhtalif hon to report par
  **Uncertain** saaf likha aata hai.
- Private/local address (127.0.0.1, LAN) par fetch band hai (SSRF guard).

## Document Tools (`/api/final/documents`)
- Parho: PDF (text-based), DOCX, XLSX, CSV, TXT, MD — summary document
  ki apni lines se (extractive), CSV/XLSX par table statistics.
- Banao/download: TXT, MD, CSV, DOCX, XLSX. Maujooda file kabhi
  overwrite nahi hoti (browser download hota hai).
- Limits: 8MB tak, zip-bomb guard, macros/code execute nahi hota.
  Scanned/image PDF se text nahi niklega — OCR (Tesseract) chahiye,
  saaf error milega.

## Workflow Builder (`/api/final/workflows`)
Create/edit/list/delete/export/import, visual nodes/edges wapas milte
hain. Steps mein dependency, condition, retry aur approval flag hai.
Cycle ya ghalat dependency reject hoti hai. Sensitive action
(send/delete/payment) hamesha approval mangta hai.

## Task Engine (`/api/final/tasks`)
Plan preview, dependencies, pause/resume/cancel, approval par rukna,
retry, completion report. General request unlimited permission nahi hai.

## Memory encryption (`/api/final/memory`)
Optional passphrase encryption (PBKDF2 + authenticated stream cipher,
encrypt-then-MAC). Password/API key/token memory mein store hi nahi hota.
Passphrase bhool gaye to encrypted memory wapas nahi milegi.

## Reminders (`/api/final/reminders`)
Add/inspect/pause/resume/delete/due. Koi hidden surveillance ya
background activity nahi; sab user ke control mein hai.

## Diagnostics (`/api/final/diagnostics`)
Security/performance snapshot: local-default, cloud consent, dashboard
innerHTML check, SSRF/zip guards, telemetry off, pending approvals,
partial list. Ye internal audit hai — professional certification ya
external penetration test **nahi**.

## Fully implemented (tested here)
Research citations/consent/SSRF, document analyze/create (6 formats),
workflow builder, task pause/resume/approval, memory encryption,
reminders, diagnostics, dashboard panels (safe DOM, innerHTML nahi).

## Partial / external infrastructure
- Hosted plugin marketplace: local catalog hai, hosted nahi.
- Live Gmail/Discord/Slack/Calendar/WhatsApp: user ke apne tokens chahiye.
- Web research: sirf consent se diya gaya URL; koi paid search API lazmi nahi.

## Not verified on real hardware
Windows 10/11 mic/camera/clicks/installer aur macOS yahan test nahi hue.
Malik ke 14-inch Windows laptop par checklist (docs/STABLE.md) se confirm
hoga. Is ke baad focus maintenance, bug fixes aur security updates par
hona chahiye, version inflation par nahi.

## GitHub release checklist
1. Tests chalao, exact count README/CHANGELOG mein likho.
2. ZIP mein secrets/state/`__pycache__` na hon (scan karo).
3. LICENSE (MIT) aur third-party notices check karo.
4. Sirf user ki wazeh ijazat se publish karo — auto-publish nahi.
