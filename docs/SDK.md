# Plugin SDK — ARONIC AI
`plugins/<name>/plugin.json` + `plugin.py` (`create_plugin(config)`).
Manifest: name, version, api_version=1, description, actions,
permissions, config_schema, install. Examples: sample_echo, file_ops,
system_info, browser_open, gmail_plugin, calendar_plugin,
discord_plugin, slack_plugin. Official API plugins token env/keyring
se lete hain; token na ho to auth_required, fake data nahi.
Plugin alag process + timeout mein chalta hai, OS sandbox nahi —
sirf trusted plugin lagao. Local marketplace catalog `marketplace/<name>/` hai (hosted nahi); manifest mein developer/version/permissions/config_schema lazmi, install preview approval se hota hai. Tafseel docs/MARKETPLACE.md.
