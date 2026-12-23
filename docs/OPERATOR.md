# ARONIC AI Computer Operator

Permission-based desktop control. Dashboard mein action chuno,
**Plan preview** dekho, phir **Approve & chalao**. Sensitive action
(file create/rename/move/delete, WhatsApp message/call, form fill)
baghair approval token ke nahi chalta; token exact action+args se
bandha, single-use aur short-lived hai.

- File kaam sirf Downloads/Documents/Desktop ke andar; path escape
  refuse hota hai. Delete permanent nahi — operator trash mein recycle
  hota hai. Overwrite nahi hota.
- Admin/shell/purchase/password/auth-bypass actions hamesha blocked.
- Form fill submit nahi karta; message/email/payment approval lazmi.
- **⛔ STOP** sab rok deta hai, reset ke baghair naya kaam nahi.
  Operator ON/OFF se pura band bhi ho sakta hai.
- Status mein controlling app aur activity log nazar ata hai.

API: `POST /api/beta/operator` (PIN protected)
`{action: status|preview|execute|enable|disable|stop|reset}`.
Asal mouse/keyboard click Windows laptop par confirm hoga.
