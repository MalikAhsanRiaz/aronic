# ARONIC AI — Personal AI Agent Workstation

Naam **ARONIC AI** hai; wake word **"Aronic"** / "Hey Aronic".
Ye maujooda project par upgrade hai — purani saari features, UI
identity, Windows scripts, settings aur qwen3:8b default preserve hain.
Upar cyan holographic workstation panel add hua hai.

## Sachai pehle

- Koi platform tab tak **connected** nahi dikhta jab tak uski official
  API tumharay apne credentials se health check ka jawab na de.
  Credentials na hon to **auth required**, band kiya ho to
  **disconnected**, iMessage bridge na ho to **unavailable**.
- Koi fake message, fake status ya simulated data nahi hai.
- Bhejna hamesha approval se: pehle draft, phir Approve. Ek hi
  message dobara bhejna duplicate ledger rok deta hai; send kabhi
  blind retry nahi hota. 429 par connector rate-limited dikhta hai.
- Tokens sirf environment variable (`ARONIC_...`) ya OS keyring mein
  rehte hain. Dashboard/log/status mein token kabhi nahi ata.
- Automated tests mock HTTP par hain — ye request/approval/duplicate
  rules sabit karte hain, live account integration nahi. Asal test
  tumharay apne token/account se hoga.

## Platform setup (OAuth / token)

### WhatsApp — Business Platform lazmi
Personal WhatsApp account ki koi official API nahi hai. Meta
developers par app banao, WhatsApp product add karo, business phone
number register karo, permanent token banao:
`ARONIC_WHATSAPP_TOKEN`, `ARONIC_WHATSAPP_PHONE_NUMBER_ID`.
Cloud API se message bhejna supported hai; purani chats parhne ka
endpoint nahi — incoming messages webhook se ate hain
(`POST /api/v5/connectors` action `webhook`). Desktop WhatsApp
automation purani tarah maujood hai, alag cheez hai.

### Discord — bot
Discord developer portal → bot banao → Message Content intent on →
bot ko apne server mein invite karo:
`ARONIC_DISCORD_BOT_TOKEN`. Messages channel id se parhe jate hain;
send channel id par approval ke baad.

### Slack — app
Slack app banao, bot scopes `channels:read`, `channels:history`,
`chat:write` do, workspace mein install karo:
`ARONIC_SLACK_BOT_TOKEN` (xoxb-...).

### Gmail — OAuth
Google Cloud project → Gmail API on → OAuth consent screen → desktop
client. Refresh token hasil karo:
`ARONIC_GMAIL_CLIENT_ID`, `ARONIC_GMAIL_CLIENT_SECRET`,
`ARONIC_GMAIL_REFRESH_TOKEN` (ya short-lived
`ARONIC_GMAIL_ACCESS_TOKEN`). Scopes: gmail.readonly + gmail.send.

### Outlook — Microsoft Graph OAuth
Azure app registration, delegated scopes `Mail.Read`, `Mail.Send`:
`ARONIC_OUTLOOK_CLIENT_ID`, `ARONIC_OUTLOOK_REFRESH_TOKEN`
(ya `_ACCESS_TOKEN`).

### Google Calendar / Meet — OAuth
Calendar API on, scope `calendar.events`:
`ARONIC_CALENDAR_CLIENT_ID`, `ARONIC_CALENDAR_CLIENT_SECRET`,
`ARONIC_CALENDAR_REFRESH_TOKEN` (ya `_ACCESS_TOKEN`).
Upcoming meetings, briefs aur Meet link wala event banana supported
hai. Meeting recording/transcript sirf authorized ho to; chup kar
record kabhi nahi.

### iMessage — Windows par unavailable
Apple ki koi supported Windows API nahi. Mac par apna bridge chalao
(jo Messages app se parhe/bheje) aur do:
`ARONIC_IMESSAGE_BRIDGE_URL`, `ARONIC_IMESSAGE_BRIDGE_TOKEN`.
Bridge endpoints: `GET /health`, `GET /messages`, `POST /send`.
Baghair bridge ke status **unavailable** rahega.

Misal file: `connectors.example.env` (is mein asal secret kabhi na
likho; environment/keyring use karo).

## Communication center features

- **Unified Communication Center:** sab platforms ek panel mein,
  asal status, search, drafts, approval.
- **Projects:** create/edit/delete (confirm), tasks, deadline,
  progress, overdue, summary.
- **Workflows:** "Aaj ki summary", meetings brief, pending replies
  (drafts sirf), project update draft → approval → send.
- **Notifications:** priority, quiet hours, per-platform on/off,
  history, read.
- **Security center:** per-platform enable/disable, disconnect
  (keyring token delete; env var tumhein khud hatana hoga aur
  provider dashboard se revoke bhi karna hoga — ARONIC ye saaf
  batata hai), prefs/memory purani tarah.
- **Voice:** "Aronic, WhatsApp check karo", "emails ki summary do",
  "kal ki meetings batao", "pending tasks dikhao" workstation se
  judte hain; consequential send par approval lazmi.
- **Health:** connector status + rate-limit + purana system health.

## Endpoints (PIN protected)

- `GET /api/v5/status?probe=1`
- `POST /api/v5/connectors` — status/messages/search/draft/drafts/
  decide/send(confirm)/enable/disable/disconnect(confirm)/oauth_start/oauth_revoke
- `POST /api/v5/projects` — list/create/update/delete/add_task/
  toggle_task
- `POST /api/v5/notifications` — list/read/prefs
- `POST /api/v5/workflows` — summary/meetings/pending_replies/
  project_update/voice/prefs

## Limits

- Live integration tumharay accounts/tokens aur Windows laptop par
  hi confirm hogi; yahan mock tests + asal HTTP smoke hai.
- WhatsApp Cloud API history nahi deti; iMessage bridge Apple
  device mangta hai; Slack search ke liye user token chahiye hota
  hai (bot history supported hai).
- Summary extractive hai (asal messages ki lines), cloud AI summary
  brain se alag mangi ja sakti hai.

## Final gap-fix

- **WhatsApp webhook:** public `GET/POST /webhooks/whatsapp`.
  GET Meta `hub.challenge` sirf sahi
  `ARONIC_WHATSAPP_VERIFY_TOKEN` par deta hai. POST exact raw body
  par `X-Hub-Signature-256` HMAC (`ARONIC_WHATSAPP_APP_SECRET`)
  verify karta hai; ghalat signature 403. Message/status IDs
  persistent dedupe hotay hain, replay dobara save nahi hota.
  Dashboard APIs PIN-protected hi rehti hain. Meta ko public HTTPS
  URL chahiye hoga (tunnel/reverse proxy tumhari marzi se); secret
  kabhi dashboard/log mein nahi ata.
- **OAuth:** Gmail/Outlook/Calendar panel se **Connect OAuth** —
  consent, `/oauth/callback/<platform>`, single-use expiring state,
  code exchange, expiry-aware refresh cache, revoke/disconnect.
  Refresh token sirf OS keyring mein store hota hai; keyring na ho
  to callback fail-closed hai (plaintext kabhi nahi), env var wala
  rasta documented hai. Redirect URI provider console mein exact
  register karni hogi.
- **AI drafts:** pending reply source message/subject/language/intent
  dekh kar banta hai, naam assume nahi karta, duplicate draft nahi
  banta, dashboard source + recipient dikhata hai. Send sirf
  approval ke baad.
- **Unified agent:** communication goal AgentManager plan mein
  connector steps banta hai; sensitive send/draft per-action
  approval token se gate hota hai aur connector bhi unapproved
  send refuse karta hai.
- **Dashboard security:** external text `textContent`/DOM creation
  se render hota hai; `index.html` mein `innerHTML` sink nahi hai
  (regression test). Har platform card status/setup/permissions/
  sync/unread/messages/OAuth/enable/disconnect dikhata hai;
  activity timeline + network health bhi hai.
- **Tests:** mock API tests webhook signature/replay, OAuth
  state/exchange/refresh/revoke, XSS surface, AI draft dedupe,
  agent approval aur network failure cover karte hain. Ye live
  platform tests **nahi** hain — live sirf tumharay accounts/tokens
  aur Windows laptop par confirm hoga. Final count: **354 pass**
  (186 main + 168 core), JS syntax pass, asal HTTP webhook smoke pass.
