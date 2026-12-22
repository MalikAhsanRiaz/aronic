# ARONIC AI — Architecture

ARONIC ek hi runtime mein chalta hai taake Windows exe/zip hamesha
saath rahe, lekin andar modules saaf alag hain. Har module ka kaam
whitelist hai — arbitrary shell, arbitrary URL ya password kabhi nahi.

| Module | Kahan hai | Kaam |
| --- | --- | --- |
| Voice Engine | `index.html` (Room/Live/Gemini Live), `aronic.py` Whisper/TTS | Hey Aronic wake, streaming sunna/bolna, barge-in, Roman Urdu/Urdu/English |
| AI Brain + Planner | `index.html` brain picker, `plan_steps()` | Intent, multi-step plan (`aur phir` steps), confirm sirf zaroorat par |
| Desktop Controller | `perform_action()` window/scroll/type/key/click | Close/min/max/switch, Eyes dekh-kar-click |
| Screen Vision | UIA + OCR + template (`_eyes_*`) | Screen parhna, summary, verify + retry |
| Browser Automation | `browser_control`, `site_search` | Tabs, pause/skip/fullscreen, form bharna, page summary |
| WhatsApp Integration | `whatsapp_*` | Chat/message/call, unread/read/summary, confirm ke baghair send nahi (Auto OFF par) |
| Freelancing Integration | `service` action | Fiverr/Upwork/LinkedIn/Gmail/Drive/Docs/Sheets/Calendar/Office open/search/draft; draft copy hota hai, send Malik khud karta hai |
| File Manager | `file_operation()` | Downloads/Documents/Desktop mein create/rename/copy/move/delete (delete confirm lazmi) |
| Security/Permissions | `aronic-permissions`, PIN, origin check | Desktop/Files/Delete/Screen toggles, emergency stop, koi CAPTCHA/auth bypass nahi |
| Memory/History | localStorage + settings backup + `action-history.json` | Pasand, contacts, aakhri kaamon ki list |
| Error Recovery | visual fallback, loud errors, screenshots | Fail ho to wajah bolta hai, jhooti kamyabi nahi |

## Sachai / limits

- Asal WhatsApp/Chrome layout, mic, OCR aur brightness Malik ke
  14-inch Windows laptop par hi confirm honge; yahan mock UIA/OCR/
  mouse/keyboard se flow test hota hai.
- OCR ke liye Tesseract chahiye; na ho to screen-read saaf bata
  deta hai, kaam khamosh nahi rukta.
- Fiverr/Upwork/LinkedIn par koi official API istemal nahi hoti:
  ARONIC site kholta/search karta/draft copy karta hai, login,
  CAPTCHA aur send Malik ke haath mein rehte hain.
- Brightness kuch laptops par WMI se nahi badalti (driver par hai);
  command fail ho to error saamne ayega.
