# Next-Gen Premium UI — Aronic

Display name sirf **Aronic** hai (Malik ki rule), purana living-core logo
preserve hai. Palette: `#08090D` background, `#101116` secondary,
`#15161D` card, `#E53945` accent, `#FF5964` secondary accent.

## UI control inventory (har control asal hai)

| Control | Asal action |
|---|---|
| Sidebar groups (Main/Kaam/System) | Panel scroll + flash + active indicator |
| Sidebar collapse | Layout chhota/bara (labels chhupte hain, tooltip rehta hai) |
| Topbar Search / Ctrl+K | Command palette — panel/tool/action, ↑↓ + Enter |
| Topbar Model pill | `modelSelect` ki asal value |
| Bell + drawer | `/api/nextgen` notifications: list/read-all/clear, unread badge |
| Settings gear | Settings panel |
| STOP | Generation roko + `/api/v4/stop` emergency stop |
| System Health Refresh | `/api/nextgen` system — asal CPU/RAM/disk/uptime; jo naap na sakein woh note ke saath, fake number nahi |
| Conversation bar | Nayi/search/rename/pin/archive/export/delete — `/api/nextgen` local store |
| Message Copy/Edit/Retry/Regenerate | Clipboard / composer / dobara bhejo, timestamp ke saath |
| Attachment 📎 | Tasveer → Vision analyze; document → Document Tools analyze |
| Tool selector | Vision/Documents/Research/Operator panel kholta hai |
| ■ Ruko | Generation + awaz roko |
| Voice waveform | Asal mic meter + core state se |
| Operator state strip | `/api/beta/operator` status se (Waiting/Cancelled asal; baqi states execution ke doran ke liye) |
| Settings search/reset | Asal fields filter; select defaults (API keys nahi hattin) |

## Backend

`aronic_core/nextgen.py` + `POST /api/nextgen` (PIN + CSRF + rate limit
wahi purani hifazat): conversations (secret redact, atomic JSON,
pin/archive/export), notifications (read/unread/clear), system metrics
(psutil ho to CPU/RAM, warna Linux `/proc` RAM + saaf note).

## Sachai / limits

- Screenshot yahan nahi liya ja saka (is machine par browser nahi hai) —
  asal look Malik ke 14-inch Windows laptop par confirm hoga.
- Chat markdown/code-highlight abhi plain text hai (XSS se bachne ke
  liye safe DOM; `innerHTML` bilkul nahi).
- Operator ke Planning/Executing/Verifying states strip mein hain;
  live state abhi Waiting/Cancelled status endpoint se ata hai.
- Tests: baseline 442 → **452 pass** (186 main + 266 core), 0 skipped.
