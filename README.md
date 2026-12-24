# Aronic

### Tumhara apna personal agent — Roman Urdu mein baat karne wala

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Ollama](https://img.shields.io/badge/Ollama-Local%20Model-000000?logo=ollama&logoColor=white)](https://ollama.com/)
[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)](#windows-installation)
[![Kali Linux](https://img.shields.io/badge/Kali-Linux-557C94?logo=kalilinux&logoColor=white)](#kali-linux-installation)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Maine Aronic is liye banaya ke mujhe sirf ek aur chat box nahi chahiye
tha. Ye screen par ek zinda agent ki tarah rehta hai: awaz mein baat
karta hai, Roman Urdu mein jawab deta hai, tumhari pasand yaad rakhta
hai, aur laptop ke kaam tumharay saamne kar ke dikhata hai.

Dimagh tum khud chunte ho. Default **local Ollama model** hai jo
tumharay apne PC par chalta hai — koi monthly fees nahi, chat kahin
bahir nahi jati. Chaho to apni API key laga kar cloud model bhi
istemaal kar sakte ho, lekin ye hamesha tumhari marzi se hoga. Local
se cloud par khamoshi se kabhi switch nahi hota.

**Developed by Malik Ahsan** · Muft aur open-source hai — download
karo, istemaal karo, badlo, contribute karo.

## Screenshot

![Aronic screenshot](docs/screenshot.png)

*Ye tasveer purani screen ki hai. Mojooda build ki screen living orb
core wali hai — left feature tiles, right live panels, upar
"Gemini + Local · qwen3:8b tayyar hai" aur Agent Status mein
LISTENING. Nayi asal screenshot jald yahan update hogi.*

## Kya kya karta hai

- **Voice chat** — mic se bolo, jawab Urdu awaz mein milega. Asad
  default hai; Uzma, Gul, Salman, Swara aur Madhur bhi maujood hain.
- **Room Mode / Live Mode** — "Aronic" bol kar bulao, phir baghair
  button dabaye baat karo. "Aronic Stop" par ruk jata hai.
- **Characters** — Assistant, Mentor, Friend aur Guardian, har ek ka
  apna andaaz. Apna character bhi bana sakte ho.
- **Memory** — naam, pasand aur zaroori baatein yaad rakhta hai.
  Memory band bhi kar sakte ho, export/import bhi hota hai.
- **Guardian** — phishing link check, password strength check aur
  prompt-injection test, sab tumharay apne device par.
- **PC control** — laptop ki har installed app naam bolne par khulti
  hai ("vs code kholo", "word kholo", "facebook kholo"). Naam thoda
  bigra suna ho ("eksel", "krom", "watsap") tab bhi pehchan leta hai.
  Installed app hamesha pehle, na mile to browser mein khulta hai.
  "Laptop band kar do" aur "restart kar do" bhi confirm ke baad hota
  hai. Kaam screen par saamne hota hai, hassas kaam se pehle hamesha
  ijazat poochhta hai.
- **Samajhdar mind** — Urdu, Roman Urdu aur English mixed baat samajhta
  hai, pichli baat yaad rakhta hai ("us ko message bhejo"), adhoori
  baat par pehle poochhta hai, aur tumhari correction se seekhta hai.
- **Vision** — ijazat do to screen ya camera dekh kar samjha sakta hai.
- **Research aur documents** — asal sources ke saath jawab, aur
  PDF/DOCX/XLSX/CSV files parhna aur banana.
- **Automation** — workflows, reminders, tasks aur plugins. Plugin
  marketplace local hai, online hosted nahi.
- **Mobile remote** — usi WiFi par phone se PIN ke saath khulta hai.
- **Connectors** — Gmail, Calendar, Discord, Slack waghera ke liye
  tayyar hai, lekin har account tumhein khud connect karna hoga.
- **Settings hamesha save** — API key, model aur settings aik dafa
  set karo; restart ya reinstall ke baad bhi waisi hi milti hain.
  Key encrypted vault (Windows DPAPI / OS keyring) mein rehti hai,
  plaintext kabhi nahi, aur save ke baad verify bhi hoti hai.
- **App/system access** — "screen par kya hai", "Send par click
  karo", "gaana pause karo", "pc info batao", "konsi window saamne
  hai", "incognito youtube kholo", "vs code installed hai?" — har
  action whitelist se chalta hai, arbitrary shell/Python nahi.

## Requirements

| Cheez | Requirement |
| --- | --- |
| Operating system | Windows 10/11 ya Kali Linux |
| Python | 3.10 ya us se naya (3.12 par test hua hai) |
| RAM | `qwen3:8b` ke liye 16 GB recommended. Kam RAM ho to chhota model lagao |
| Disk space | Model ke liye takreeban 5.2 GB, Aronic khud halka hai |
| Browser | Chrome ya Edge recommended, khaas taur par voice ke liye |
| Microphone | Sirf voice ke liye. Likh kar bhi baat ho sakti hai |
| Internet | Pehli dafa download ke liye. Neural Urdu awaz ke liye bhi internet chahiye; na ho to browser awaz par chala jata hai |

## Model konsa lagayein

Default model **`qwen3:8b`** hai, takreeban **5.2 GB** download hota
hai. Aronic installed models khud pehchan leta hai — purani ghalat
setting ho to khud theek kar leta hai.

| Model | Command | Kis ke liye |
| --- | --- | --- |
| `qwen3:8b` | `ollama pull qwen3:8b` | Default. 16 GB RAM par behtareen |
| `qwen3:4b` | `ollama pull qwen3:4b` | Halka, kam RAM walay laptop ke liye |
| `llama3.2:3b` | `ollama pull llama3.2:3b` | Sab se halka, puranay laptop ke liye |

Model na bhi ho to Aronic khul jayega aur demo mode chalega, lekin
asal samajhdar jawabon ke liye model zaroor lagao.

## Windows Installation

### Step 1 — Python lagao

1. https://www.python.org/downloads/ se Python download karo.
2. Installer chalao aur **Add Python to PATH** wala box zaroor tick karo.
3. Command Prompt mein check karo: `python --version`

### Step 2 — Ollama aur model lagao

1. https://ollama.com/download se Windows version install karo.
2. Command Prompt kholo aur model download karo:

   ```bat
   ollama pull qwen3:8b
   ```

3. Download mukammal honay par `success` likha ayega. Check karne ke
   liye `ollama list` chalao — `qwen3:8b` nazar ana chahiye.

### Step 3 — Aronic chalao

Repo download karke folder kholo, phir:

```bat
pip install -r requirements.txt
START-ARONIC.bat
```

Ya seedha: `python aronic.py` — browser mein
`http://127.0.0.1:8765/` khul jayega. Upar
**"Local · qwen3:8b tayyar hai"** likha aye to sab theek hai.

### Windows app banana (optional)

Browser ke baghair asal app chahiye to:

1. `CLEAN-OLD.bat` chalao (purani app band aur cache saaf ho jayega)
2. `BUILD-APP.bat` chalao (`ARONIC.exe` ban jayegi)
3. `INSTALL-APP.bat` chalao aur `Y` dabao

Ab Desktop se double click karo aur Aronic hazir. Windows SmartScreen
warning aye to **More info → Run anyway** dabao — app tum ne khud apne
laptop par banayi hai.

Login par khud jaagne ke liye `INSTALL-AUTOSTART.bat`, band karne ke
liye `REMOVE-AUTOSTART.bat`.

## Kali Linux Installation

```bash
sudo apt update
sudo apt install -y python3 python3-pip git
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen3:8b
git clone https://github.com/MalikAhsanRiaz/aronic.git
cd aronic
pip install -r requirements.txt --break-system-packages
python3 aronic.py
```

Browser mein `http://127.0.0.1:8765/` kholo. Phone se kholna ho to
`python3 aronic.py --lan` chalao aur PIN wala tareeqa istemaal karo.

## Istemaal

- **Chat** mein likho ya mic dabaa kar bolo. Jawab Roman Urdu mein ayega.
- **"Aronic"** bol kar Room Mode mein bulao; **"Aronic Stop"** par rukega.
- Feature tiles (Chat, Voice, Vision, Operator, Research, Memory,
  Guardian, System) par click karo — har tile asal screen kholti hai.
  Jo button active hoga wo solid laal nazar ayega.
- Settings mein character, awaz, model aur memory badal sakte ho.
  API key lagani ho to wahi se lagao; key encrypted vault / OS
  keyring mein rehti hai, code ya repo mein kabhi nahi jati, aur
  aik dafa save honay ke baad bar bar configure nahi karna parta.
- Hassas kaam (message bhejna, file delete, PC band karna) se pehle
  Aronic hamesha tum se poochhega.

## Sachai — limits bhi sun lo

- Mic, camera, clicks aur installer asal Windows laptop par hi poori
  tarah confirm hotay hain. Har laptop par tajurba thoda alag ho sakta hai.
- Gmail/Discord/Slack/WhatsApp jaisay accounts ke liye tumharay apne
  token/account chahiyein. WhatsApp personal ka official API nahi hai;
  official tareeqa WhatsApp Business Platform hai.
- OCR ke liye Tesseract alag se lagana padta hai. Kuch laptops par
  brightness control kaam nahi karta.
- Plugin isolation process-level hai, poora OS sandbox nahi.
- Ye internal tests hain, koi external security certification nahi.

## Signature roz-marra commands
"2500 guna 18 kitne hue", "100 dollar kitne rupees", "5 km to miles",
"add task FYP report", "todo list batao", "pomodoro 25 minutes",
"next namaz kab hai", "Lahore ka mausam", "clipboard summarize karo",
"dobara bolo", "phir se karo".

## Tests

```bash
python -m unittest test_aronic
python -m unittest discover -s tests
```

Abhi **710 tests** hain (186 main + 524 core) aur sab pass hain.
Tafseel [TEST-REPORT.md](TEST-REPORT.md) mein hai.

## Roadmap

- Nayi command-center screen ki asal screenshot
- Aur behtar Urdu awaz aur tez jawab
- Zyada connectors aur plugins

## Docs

- [Architecture](docs/ARCHITECTURE.md)
- [Security](docs/SECURITY.md)
- [Audit](docs/AUDIT.md)

## License

MIT — [LICENSE](LICENSE) dekho. Muft hai, sab ke liye.


## 3D Command Center (optional)

Tasveer wala 3D scene chahiye to **START-3D.bat** chalao (pehli dafa
`ursina` khud install ho jayega). Command room monitors, glass HUD,
beech mein robot platform par, sides par feature cards aur laal tubes.
Card par click karne se browser mein Aronic ka wahi asal view khulta hai,
status asal server se ata hai. 3D na chalao to simple web UI waisi hi hai.
