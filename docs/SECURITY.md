# ARONIC AI — Security

- **Permissions:** message/email bhejna, file delete/overwrite, purchase,
  system/security settings, plugin install/remove, backup restore aur
  file organize move — sab par explicit approval. Approval token exact
  action+arguments se bandha, 120 second mein expire, single-use,
  revoke ho sakta hai. Ek general "haan" hamesha ki ijazat nahi banti.
- **Emergency STOP:** "Aroni Stop" / Stop button agent, tasks aur
  permission gate latch kar deta hai. Naye task nahi chalte jab tak
  dashboard se STOP reset na dabao.
- **Files:** sirf Downloads/Documents/Desktop. Path traversal band.
  Organizer preview ke baghair move nahi karta, duplicate delete nahi
  karta, overwrite nahi karta, undo log rakhta hai.
- **Commands:** arbitrary shell/admin command nahi chalta; sirf
  whitelist actions aur safe subprocess (list form, timeout).
- **Network/API:** PIN (LAN par), host/origin check, security headers,
  API par no-store cache. API keys frontend code/log mein nahi;
  credentials OS keyring ya environment variable mein, plaintext nahi.
- **Plugins:** alag process, timeout, environment se key/token/secret
  scrub, manifest action allow-list. Ye OS sandbox **nahi** hai —
  plugin tumhare user se chalta hai, sirf trusted plugin install karo.
- **Audit:** action history JSONL, secret-like fields redacted.
- **Backup:** SHA-256 manifest se integrity check; kharab backup restore
  nahi hota; restore se pehle safety backup banta hai.
- **Voice/privacy:** continuous listening sirf user ON kare to;
  push-to-talk default rasta hai. Memory mein secret-like text store
  nahi hota.

- **Webhook:** WhatsApp Meta webhook HMAC signature + verify token
  se authenticated hai, PIN se nahi (Meta PIN nahi bhej sakta);
  replay IDs dedupe hotay hain. Baqi dashboard APIs PIN par hain.
- **XSS:** dashboard external messages/names/drafts/errors ko
  `textContent` se render karta hai; `innerHTML` istemal nahi hota.
- **OAuth:** state single-use + expiring hai; refresh token sirf
  OS keyring mein, plaintext file mein kabhi nahi.

- **Professional edition:** Gemini keys localStorage/plaintext
  settings backup se OS keyring mein migrate hoti hain; keyring na ho
  to key sirf session memory mein rehti hai, disk par nahi. LAN
  session cookie hashed/expiring/revocable hai; HTTPS ke liye
  `--tls-cert/--tls-key`, warna status panel HTTP warning deta hai.


## Ultimate Professional additions

Browser POSTs require a CSRF token (`X-Aronic-CSRF`); CORS is same-origin/loopback only with no wildcard; API POSTs are rate-limited per IP; LAN pairing uses one-time expiring codes. Plugin code runs in an isolated worker process with resource limits and integrity checks — process isolation, not an OS sandbox. Diagnostics exports redact secrets. See docs/ULTIMATE-PRO.md.
