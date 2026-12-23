# ARONIC AI Agent Marketplace (local)

Ye **local catalog** hai (`marketplace/<name>/`), hosted/public
marketplace abhi nahi hai — us ke liye alag backend/repository,
signing aur review process chahiye hoga.

Dashboard panel mein har plugin ke developer, version, description,
permissions, installed/update status nazar ate hain. Install se pehle
preview + permissions approval lazmi hai; auto-install kabhi nahi.
Enable/disable, config, uninstall aur update (backup/rollback ke
saath) supported hain.

Security: manifest strict validate hota hai (name, semver, api_version,
actions, known permissions, safe entry). Plugin untrusted hai — alag
process, timeout aur env-secret scrub ke saath chalta hai. Ye OS
sandbox nahi hai; sirf trusted plugin lagao. Permission wala plugin
invoke par bhi approval mangta hai.

Plugin banana: `docs/SDK.md` dekho. Example: `marketplace/hello_aronic`.
API: `POST /api/beta/marketplace` (PIN protected).
