# ARONIC AI

### Tumhara apna AI character — dost bhi, bodyguard bhi

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM-000000?logo=ollama&logoColor=white)](https://ollama.com/)
[![Roman Urdu](https://img.shields.io/badge/Roman%20Urdu-Default%20Reply-1F7A3A)](#roman-urdu-examples)
[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)](#windows-installation)
[![Kali Linux](https://img.shields.io/badge/Kali-Linux-557C94?logo=kalilinux&logoColor=white)](#kali-linux-installation)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Main ek aisa AI banana chahta tha jo sirf chat box na ho. Aroni screen par
zinda lagta hai, awaz mein baat karta hai, tumhein yaad rakhta hai, Roman Urdu
mein jawab deta hai — aur saath mein tumhari hifazat bhi karta hai.

Dimagh tum chunte ho: **Local Ollama** tumhare apne PC par chalta hai —
koi monthly fees nahi, chat kahin bahir nahi jati, offline bhi chalega.
Ya apni muft **Gemini key** lagao to dimagh **Gemini Flash cloud** par
chala jata hai aur jawab Stonic ki tarah fori ata hai (internet lazmi,
baat Google ko jati hai). Default **Auto** hai: key ho to cloud, warna
local. Ollama band ho aur key bhi na ho to Aroni demo mode mein phir
bhi baat kar leta hai.

> **Short mein:** voice + memory + personality + security tools, sab ek hi
> jagah — dimagh local ya cloud, marzi tumhari.

---

## Screenshot

![ARONIC AI screenshot](docs/screenshot.png)

*ARONIC ka living core, personality modes aur Guardian tools ek hi screen par.*

---

## Professional edition

Gemini keys OS keyring mein rehti hain (browser/plaintext backup mein
nahi), LAN remote par PIN + session cookie aur optional HTTPS hai,
memory dedup/summary aur operator verification ke saath. Detail:
[docs/PROFESSIONAL.md](docs/PROFESSIONAL.md). Display par naam sirf
**Aronic** hai.

## Features

| Feature | Kya karta hai |
| --- | --- |
| **Living core** | Black/red sci-fi core jo idle, sunte, sochte aur bolte waqt alag andaaz mein harkat karta hai |
| **Voice chat** | Mic se bolo, Aroni sunega; jawab **asal insani neural awaz** mein dega — Asad (mardana) ya Uzma (zanana), jo pasand ho chuno |
| **Room mode** | Door se **“Aronic”** bol kar bulao — mic musalsal sunta hai, lekin sirf naam sun kar jaagta hai, baaki baat ignore |
| **Roman Urdu replies** | Jawab pehle Roman Urdu mein ata hai, chahe tum English mein likho. Technical alfaaz English mein reh sakte hain |
| **Local AI brain** | Ollama se judta hai aur tumhare pull kiye hue models khud list mein ajate hain |
| **Demo mode** | Ollama band ho tab bhi salaam, memory, mode aur Guardian wali baat chalti hai |
| **Memory** | Naam, sheher aur pasand yaad rakhta hai. Memory sirf tumhare browser mein rehti hai |
| **4 personality modes** | Assistant, Mentor, Friend aur Guardian — har mode ka andaaz alag |
| **Guardian tools** | Phishing link checker, password strength checker aur prompt-injection demo test |
| **Whisper sunna** | Awaz local Whisper (faster-whisper) se samajhta hai — Urdu/Roman Urdu browser se behtar, offline. Na ho to browser pehchan fallback |
| **PC control (visual)** | Har kaam screen par saamne hota hai: desktop app khulti hai, naam search type hota hai, message aankhon ke saamne type hota hai, browser mein search type hoti dikhti hai. Laptop ki koi bhi installed app naam bol kar khul jati hai, har step bol kar batata hai |
| **Auto mode (hands-free)** | Default OFF. ON karo to message type karke khud send aur call par tumhari baat khud bol dega — warning ke saath. OFF ho to message par pehle haan poochhega, haan bolo to type karke bhej dega; call ka hukm milay to call button khud click karega |
| **Choice poochhna** | Kai account/profile, kai milti julti apps, kai files ya ganay ke kai natayej hon to pehle awaz + chat mein poochhta hai konsa wala — number ya naam bolo, pasand yaad rehti hai. "Profile badlo" bolo to dobara poochhega |
| **Mobile remote** | `--lan` se phone (usi WiFi) par Aroni khulta hai, PIN ke saath. Bahir se Tailscale |
| **Custom personality** | Naam, andaaz aur khaas hidayat khud likho |
| **Mood + greeting** | Core ka rang mood se badalta hai, salaam waqt ke hisaab se |
| **Morning briefing** | Waqt, tareekh, mausam (Open-Meteo, muft), aaj ke reminder aur plan |
| **Reminders + timer** | Awaz se reminder/timer lagao, waqt par Aroni bol kar yaad dilayega |
| **Screen awareness** | Tum ijazat do to screen ki tasveer le kar vision model (llava) se samjhaye |
| **File search** | Downloads/Documents/Desktop mein file dhoond kar khol de |
| **Clipboard, news, system** | Clipboard parhe/khulasa kare, BBC Urdu khabrain sunaye, battery/CPU/RAM bataye |
| **Power control** | PC lock/sleep/restart/band — hamesha pehle confirm |
| **Quick actions** | YouTube, GitHub, portfolio, Gmail waghera ek tap par |
| **Desktop app** | Browser ke baghair apni window mein khulta hai — `ARONIC.exe` bana kar Desktop par lagao, double click aur hazir |
| **Windows autostart** | Laptop on hote hi Aroni khud jaag jata hai (optional) |
| **Privacy first** | Local mode mein chat sirf tumhare PC par rehti hai, Guardian checks device par hote hain, memory browser mein rehti hai. Asad/Uzma awaz ke liye jawab ka text Microsoft ko, aur Gemini dimagh/Charon chuno to baat Google ko jati hai — ye tumhari marzi se on hota hai |

---

## Requirements

| Cheez | Requirement |
| --- | --- |
| **Operating system** | Windows 10/11 ya Kali Linux |
| **Python** | 3.10 ya us se naya |
| **Browser** | Chrome ya Edge recommended hai, khaas taur par voice ke liye |
| **AI brain** | [Ollama](https://ollama.com/download) + `llama3.2` model (takreeban 2 GB download) |
| **RAM** | 8 GB recommended. Zyada RAM ho to bara model bhi aaram se chalega |
| **Disk space** | Model ke liye takreeban 2 GB, Aroni khud bohat halka hai |
| **Microphone** | Optional — sirf voice chat ke liye. Likh kar bhi baat ho sakti hai |
| **Internet** | Pehli dafa Python, Ollama aur model download ke liye — aur asal insani neural awaz (Asad/Uzma) ke liye har jawab par. Internet na ho to Aroni khud browser voice par chala jata hai, baaki sab offline chalta hai |

> Ollama na bhi ho to Aroni khul jayega aur demo mode chalega. Asal samajhdar
> jawabon ke liye Ollama + model zaroor lagao.

---

## Windows Installation

### Step 1 — Python install karo

1. https://www.python.org/downloads/ se Python download karo.
2. Installer chalao.
3. **Add Python to PATH** wala box zaroor tick karna — ye sab se ahem step hai.
4. Install mukammal karke Command Prompt mein check karo:

   ```bat
   python --version
   ```

   Agar version nazar aye to Python tayyar hai.

### Step 2 — Ollama install karo

1. https://ollama.com/download se Windows version download karo.
2. Installer chala kar install kar lo.
3. Command Prompt kholo aur model pull karo:

   ```bat
   ollama pull qwen3:8b
   ```

   Ye ARONIC ka default local model hai (takreeban 5 GB, 16 GB RAM behtar; 8 GB par sust ho to `ollama pull llama3.2:1b` fallback hai). Aroni isay khud default chun lega.

### Step 3 — Aroni chalao

1. Is project ko download karke folder kholo. Folder ko aisi jagah rakho jahan
   wo hamesha rahe, misal `C:\Aroni`.
2. Folder mein Command Prompt kholo aur chalao:

   ```bat
   python aronic.py
   ```

3. Browser khud khul jayega. Upar **Ollama online** likha aye to samjho
   ARONIC ka dimagh jud gaya hai.

Bas. Ab **Bolo** dabao aur bolo, ya neeche likh kar bhejo.

### Ek click se chalana

Roz command likhne ka dil na kare to folder mein mojood
**`START-ARONIC.bat`** par double click kar do. Ye Ollama bhi chala dega aur
Aroni bhi khol dega.

---

## Windows Autostart — laptop on hote hi Aroni jaage

Agar tum chahte ho ke laptop khulte hi Aroni khud hazir ho jaye:

1. Pehle upar wale steps se Python aur Ollama install kar lo, aur ek dafa
   `python aronic.py` chala kar check kar lo ke sab theek hai.
2. Aroni folder ko usi jagah rehne do jahan tum ne rakha hai.
3. **`INSTALL-AUTOSTART.bat`** par double click karo.
4. "Ho gaya" likha aye to samjho autostart lag gaya.

Ab har dafa Windows mein login hote hi Ollama chalega aur Aroni browser mein
khul jayega.

**Autostart band karna ho** to **`REMOVE-AUTOSTART.bat`** chala do.

> Note: autostart tumhare Aroni folder ki jagah yaad rakhta hai. Folder ko
> kahin aur move karo to `INSTALL-AUTOSTART.bat` dobara chala lena.

---

## Windows App Tareeqa — Aroni ko asal app banao

Har dafa browser mein khulna pasand nahi? Aroni ko asal Windows app bana
lo. Ek dafa banana hai, phir roz sirf Desktop par double click — apni
window mein khulega, browser ka koi chakkar nahi, aur Python ki bhi
zaroorat nahi rahegi.

### Pehle ye tayyar rakho

- Windows 10 ya 11 wala laptop
- Python 3.10+ install ho, **Add Python to PATH** tick ke saath
  (upar [Windows Installation](#windows-installation) wala Step 1)
- Ollama install ho aur `ollama pull qwen3:8b` ho chuka ho (Step 2)
- Pehli dafa internet — app banane wale packages download honge

### Step 1 — Aroni download karo

1. GitHub par is repo ke upar **Code** wala hara button dabao.
2. **Download ZIP** par click karo.
3. Download hui zip file par right click karke **Extract All** karo.
4. Nikla hua folder aisi jagah rakho jahan wo hamesha rahe, misal
   `C:\Aroni`. Folder ka naam saaf rakho, ajeeb nishan na hon.

> Zip ke andar se seedha chalane ki koshish mat karna — pehle extract
> karna zaroori hai, warna app nahi banegi.

### Step 2 — App banao (BUILD-APP.bat)

1. Aroni folder kholo.
2. **`BUILD-APP.bat`** par double click karo.
3. Kaali window khulegi aur likha ayega ke app ban rahi hai. Ye khud
   teen packages install karega — `pywebview` (app ki window),
   `PyInstaller` (exe banane wala) aur `edge-tts` (Asad/Uzma awaz).
4. **Intezar karo.** Pehli dafa 2–5 minute lag sakte hain, laptop ki
   raftaar aur internet par munhasir hai. Window band mat karna, chahe
   kuch dair khamosh lage.
5. Jab **"Ho gaya. Tumhari app tayyar hai: dist\ARONIC.exe"** likha aye
   to samjho app ban gayi. Koi key daba kar window band kar do.

App tumhein folder ke andar **`dist`** naam ke folder mein milegi:
`dist\ARONIC.exe`. Ye ek hi file hai, sab kuch is ke andar band hai.

### Step 3 — App install karo (INSTALL-APP.bat)

1. Wapis Aroni folder mein **`INSTALL-APP.bat`** par double click karo.
2. Ye app ko **Desktop** par copy kar dega aur **Start Menu** mein bhi
   "ARONIC AI" laga dega.
3. Phir poochhega: *"Laptop on hote hi Aroni khud khule? (Y/N)"*
   - **Y** likh kar Enter dabao to har dafa login hote hi Aroni khud
     jaag jayega.
   - **N** dabao to sirf tab khulega jab tum khud chalao ge.
4. "Ab Desktop par Aroni par double click karo" likha aye to tayyar hai.

### Step 4 — App chalao

Desktop par **Aroni** par double click karo. Apni window khulegi —
zinda core, chat, modes, Guardian tools, sab kuch. Upar **Ollama
online** likha aye to dimagh jud gaya hai, baat shuru karo.

> Pehli dafa app khulne mein kuch second zyada lag sakte hain, ye aam
> baat hai. Us ke baad tez khulti hai.

### App hatana ho to (Uninstall)

Aroni koi registry mein ghusne wala program nahi hai, hatana asaan hai:

1. Desktop se `ARONIC.exe` delete kar do.
2. Start Menu wala shortcut hata do: Start Menu mein "ARONIC AI" par
   right click karke file ki jagah kholo aur shortcut delete kar do.
3. Autostart lagaya tha to wo bhi hatao — keyboard par
   **Windows + R** dabao, `shell:startup` likh kar Enter karo, aur
   wahan se "ARONIC AI" shortcut delete kar do.
4. Chaho to Aroni folder bhi delete kar do. Ollama aur model alag
   hain, wo tumhare laptop par rehte hain — hatane hon to Windows
   Settings se Ollama uninstall karo.

### App ke baray mein sachi baatein

- `ARONIC.exe` Windows par hi banta hai, is liye build wala step
  tumhare laptop par hoga — ek dafa ka kaam hai.
- App ki window Windows ke **Edge WebView2** engine par chalti hai
  (Windows 11 mein pehle se hota hai, Windows 10 mein aam taur par
  Edge ke saath ajata hai).
- Room mode ka mic app window mein WebView2 ki mic ijazat par munhasir
  hai. Agar wahan mic na chale to room mode ke liye browser wala
  tareeqa (`START-ARONIC.bat`) istemal karo, baaki sab app mein
  chalega.
- Asal jawabon ke liye Ollama ka chal raha hona zaroori hai. Ollama ki
  Windows app aam taur par khud background mein chalti rehti hai; band
  ho to Start Menu se Ollama khol lo, ya `ollama serve` chalao.

---

## Offline Tareeqa — internet ke baghair Aroni

Aroni is tarah banaya gaya hai ke is ka dimagh tumhare apne laptop mein
rahe. Is liye internet band ho tab bhi zyada tar cheezein chalti hain.
Bas pehli dafa ki tayyari internet se hoti hai.

### Pehli dafa — internet se tayyari (ek hi dafa)

Ye sab ek dafa download hota hai, phir laptop mein reh jata hai:

| Cheez | Kahan se | Size / note |
| --- | --- | --- |
| Python | python.org | Chhota installer, PATH tick zaroor karna |
| Ollama | ollama.com | Dimagh chalane wala program |
| `qwen3:8b` model | `ollama pull qwen3:8b` | Takreeban 5 GB — ARONIC ka default local dimagh |
| Aroni khud | GitHub se ZIP | Bohat halka |
| App packages | `BUILD-APP.bat` khud lata hai | pywebview, PyInstaller, edge-tts |

Ye ho jaye to internet band karke bhi Aroni hazir hai.

### Offline kya chalega, kya nahi

| Feature | Offline chalega? | Note |
| --- | --- | --- |
| Chat / sawal jawab | **Haan** | Ollama model laptop ke andar hai, jawab wahin banta hai |
| Roman Urdu jawab | **Haan** | Model local hai, zuban bhi wahin se ati hai |
| Personality modes | **Haan** | Assistant, Mentor, Friend, Guardian — sab local |
| Memory | **Haan** | Tumhare device par rehti hai, server par jati hi nahi |
| Guardian tools | **Haan** | Link, password, prompt check — sab device par hota hai |
| Living core / interface | **Haan** | App aur page dono local hain |
| Asad / Uzma neural awaz | **Nahi** | Ye awazein Microsoft ki voice service se banti hain. Internet na ho to Aroni khud **browser voice** par chala jata hai — awaz ayegi, bas robot jaisi lag sakti hai |
| Mic se sunna / Room mode | **Shayad nahi** | Browser ki speech recognition ko aam taur par internet chahiye. Offline ho to likh kar baat karo, wo pakki chalegi |
| Quick actions | **Nahi** | YouTube, Gmail waghera websites hain — internet ke baghair nahi khulengi |

Short mein: **dimagh, memory aur hifazat offline; insani awaz aur mic
online.** Internet jaye to Aroni chup nahi hota, bas awaz badal jati
hai.

### Offline istemal ki achi aadat

- Model ek dafa pull karke rakh lo, bar bar download nahi karna parta.
- Laptop on karte hi Ollama background mein chal raha ho to Aroni
  foran tayyar milta hai.
- Safar ya load-shedding se pehle ek dafa app khol kar check kar lo ke
  "Ollama online" araha hai.

---

## Kali Linux Installation

Terminal kholo aur ye commands chalao:

```bash
sudo apt update
sudo apt install -y python3
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen3:8b  # ARONIC ka default model, khud select ho jayega
```

Phir Aroni folder mein ja kar:

```bash
python3 aronic.py
```

Browser khud khul jayega. Agar Ollama pehle se chal raha hai to bas aakhri
wali command kaafi hai. Voice ke liye Chrome ya Chromium behtar rahega.

---

## Usage Guide

### Baat shuru karna

1. Aroni chalao (`python aronic.py` Windows par, `python3 aronic.py` Kali par).
2. Upar status dekho — **Ollama online** matlab asal model tayyar hai,
   **Demo mode** matlab Ollama band hai aur jawab limited honge.
3. Model wali list se apna model chuno. Jo model tum ne pull kiya hoga,
   wahi nazar ayega.
4. **Bolo** daba kar bolo, ya neeche box mein likh kar bhejo.
5. Jawab awaz mein sunna ho to voice on rakho, band karna ho to wahi se
   off kar do.

### Aroni ki awaz — Asad ya Uzma

Aroni robot wali awaz mein nahi bolta. Is ke paas do **asal insani neural
awazein** hain, Microsoft Edge ki Urdu voices:

| Awaz | Kaisi hai |
| --- | --- |
| **Asad** (default) | Mardana, saaf Urdu lehja — character wali feeling |
| **Uzma** | Zanana, narm Urdu lehja |
| **Browser voice** | Tumhare browser ki apni awaz, bilkul offline |

Awaz badalna ho to **Settings** khol kar **Awaz** wali list se chuno — Aroni usi awaz
mein salaam karke suna dega, aur tumhari pasand yaad bhi rakh lega.

**Sachi baat:** Asad/Uzma awazein internet se banti hain (jawab ka text
Microsoft ki voice service ko jata hai, awaz wapis ati hai). Internet band ho
ya `edge-tts` install na ho to Aroni khud browser voice par chala jata hai —
khamosh kabhi nahi rehta. Windows par `START-ARONIC.bat` pehli dafa
`edge-tts` khud install kar deta hai; Kali par `pip install -r requirements.txt`
chala lo.

### Fast mode — fori jawab, intezar khatam

**Sachi baat pehle:** Stonic fori jawab is liye deta hai ke us ka dimagh
**cloud** par hai (Google Gemini Live) — baray server, fori jawab, lekin
internet lazmi aur baat bahir jati hai. Local Ollama tumhare laptop par
chalta hai, is liye wo cloud jitna fori kabhi nahi ho sakta. Aroni mein
ab dono raastay hain, **Brain** wali list se chuno:

| Brain | Raftaar | Internet | Data |
| --- | --- | --- | --- |
| **Auto** (default) | Key ho to cloud fori, warna local | Key ho to lazmi | Key ho to baat Google ko jati hai |
| **Gemini Flash cloud** | Stonic jaisi fori | Lazmi + muft API key | Baat Google ko jati hai |
| **Local Ollama** | Laptop par munhasir | Nahi chahiye | Sab tumhare PC par |

Gemini key lagate hi Auto khud cloud dimagh par chala jata hai — wahi
key jo Charon awaz ke liye lagti hai (neeche wala section). Cloud na
mile (internet band ya muft had khatam) to Aroni khud local Ollama par
gir jata hai, jawab rukta nahi.

Local par bhi raftaar behtar ki hai:

1. **Streaming jawab** — alfaaz bantay hi screen par ate hain aur pehla
   mukammal jumla bantay hi Aroni bolna shuru kar deta hai.
2. **Fast mode** (default ON) — chhota tez model khud chun liya jata
   hai, jawab 2-3 jumlon tak mehdood (`num_predict 80`, `num_ctx 2048`).
3. **Model garam rakha jata hai** — Aroni khulte hi Ollama model pehle
   se load ho jata hai aur 30 minute garam rehta hai (`keep_alive`),
   taake pehla jawab load par na atke.

Tez local model ke liye ek dafa ye chalao (lagbhag 1.3 GB):

```bash
ollama pull llama3.2:1b
```

Upar **Speed** nishan pehla lafz aur kul waqt batata hai, aur left side
**Waqt: Sunna · Sochna · Bolna** wali line har jawab ka waqt teen hisso
mein tod kar dikhati hai — sunna (awaz se text), sochna (pehla lafz),
bolna (pehli awaz sunai dena). Sust hissa wahi se pakra jata hai.

**Sachi baat:** cloud dimagh fori hai lekin internet aur muft key ki had
par hai; local dimagh private aur offline hai lekin laptop ki taqat par
hai. Jo chahiye, Brain list se chun lo.

### Hukm par tasdeeq aur har step ki khabar

Awaz se koi baat ya kaam bolo to Aroni pehle jo suna, wohi bol kar
tasdeeq karta hai: **"Malik, aap ne kaha: YouTube par gana chalao.
Abhi kar ke deta hon"** — taake foran pata chale ke us ne kya samjha.
Phir har step bol kar aur chat mein
batata hai, misal: "YouTube khol raha hon… gana dhoond raha hon… gana
mil gaya, chala diya hai", aur aakhir mein "Ho gaya Malik" report deta
hai. Tasdeeq wali awaz pehle se cache mein tayyar rehti hai, is liye
foran ati hai aur kaam us ke saath saath shuru ho jata hai.

Live guftagu bhi tez ki hai: khamoshi sirf **0.6 second** par baat
khatam samjhi jati hai, browser ki Urdu pehchan fori jawab deti hai,
dimagh **Gemini flash-lite** se shuru hota hai, jawab 1-2 jumlay rehta
hai, aur sunne ke saath saath tasdeeq awaz aur dimagh pehle se tayyar
ho jate hain.

### Awazein — talafuz ke liye chunao

**Settings → Awaz** mein ab ye awazein hain, har ek ko **▶ Suno**
button se test kar sakte ho:

| Awaz | Lehja |
| --- | --- |
| **Asad** (default) | Mardana, Pakistani Urdu |
| **Uzma ★** | Zanana, Pakistani Urdu — talafuz sab se saaf, yehi mashwara hai |
| **Gul** | Zanana, Urdu |
| **Salman** | Mardana, Urdu |
| **Swara** | Zanana, Hindi |
| **Madhur** | Mardana, Hindi |
| **Charon / Puck / Kore / Fenrir / Aoede** | Gemini wali awazein (key chahiye, limit par Asad chalegi) |

Bolne se pehle Roman Urdu saaf ki jati hai — mukhaffaf khul jate hain
(API → A P I, WhatsApp → Whats App), punctuation par saans (pause)
ata hai, aur emoji/link awaz mein nahi parhe jate.

### Gemini Charon awaz — Stonic jaisi awaz

Awaz wali list mein ab **Charon** bhi hai — Google ki wahi awaz
jo baray AI characters istemal karte hain. Is ke liye tumhari apni muft
Gemini API key chahiye:

1. [aistudio.google.com/apikey](https://aistudio.google.com/apikey) kholo
   aur Google account se sign in karo.
2. **Create API key** dabao, key copy karo.
3. Aroni mein **Settings** khol kar **Gemini keys** wale khane mein key lagao aur
   **Save** dabao.
4. Awaz wali list mein **Charon** chuno — Aroni usi awaz mein
   salaam karega.

**Sachi baatein:**

- Key sirf tumhare browser mein rehti hai (localStorage). Aroni use
  sirf Google ki voice/Live service ko bhejta hai, kahin aur nahi, aur key
  kisi file ya GitHub par nahi jati. Key hatani ho to **Key hatao** dabao.
- Charon awaz ke liye internet lazmi hai, aur jawab ka text Google ko
  jata hai. Internet band ho, key na ho ya Google jawab na de to Aroni
  khud **Asad** awaz par, phir browser voice par gir jata hai — khamosh
  kabhi nahi rehta.
- Muft key ki had hoti hai (roz ke istemal ki limit). **Ek se zyada
  keys** comma laga kar ek saath de sakte ho (`key1, key2, key3`) —
  ek par limit (429) aye to Aroni us key ko cooldown par daal kar
  khud agli key try karta hai. Sab keys limit par hon to dimagh khud
  local Ollama par aur awaz Asad par chali jati hai, sirf ek chhota
  note ata hai, aur cooldown khatam honay tak Gemini ko bar bar nahi
  bulaya jata. Aam jumlon (salaam, haal, shukriya) ke jawab aur awaz
  cache se ate hain, is liye quota bhi bachta hai.
- Ye Gemini ka **preview** voice model hai (`gemini-2.5-flash-preview-tts`),
  Google isay badal ya band kar sakta hai. Aisa ho to Asad awaz hamesha
  mojood hai.
- Charon awaz Urdu/Roman Urdu bol leti hai, lekin lehja Asad jitna
  Pakistani nahi hota. Dono sun kar jo pasand aye wahi rakho.


### Room mode — door se bulao

Haath lagaye baghair baat karni ho to **Room mode** on karo:

1. Left side par **Room mode: OFF** wala button dabao.
2. Browser mic ki ijazat maangay to **Allow** karo. Ek dafa ijazat mil jaye
   to `localhost` par yaad rehti hai, aur agli dafa page khulte hi room mode
   khud on ho jata hai.
3. Ab room mein kahin se bhi bolo: **“Aronic, kaisay ho?”** — naam ke baad
   jo bolo ge, wahi hukm hai.
4. Sirf **“Aronic”** bolo to core jaag jayega aur 9 second hukm ka intezar
   karega. Naam ke baghair boli gayi baat ignore ho jati hai, taake room ki
   aam baat cheet par Aroni beech mein na bol pare.
5. “Hey Aronic” aur “Aronic suno” bhi chalta hai. Naam thora alag sunai de
   (Aronik waghera) to bhi pehchanne ki koshish hoti hai.

Upar hari batti aur “Room mode sun raha hai” wala nishan batata hai ke mic
on hai. Aroni jab khud bol raha ho to sunna band kar deta hai, taake apni
awaz sun kar khud jaag na jaye — jawab khatam hote hi khud dobara sunne
lagta hai.

**Door se saaf sunne ke liye:** laptop ka dhakkan khula aur screen apni
taraf rakho, room jitna khamosh ho utna behtar. Pankha, TV aur doosri
awazein sensitivity kam kar deti hain. Mic ki sensitivity browser khud set
karta hai, is liye alag slider nahi hai — saaf aur thora uncha bolo.

**Sachi baat:** ye koi khaas wake-word chip nahi hai, browser ki speech
recognition hai jo musalsal chalti hai. Aam laptop mic par ek hi room ke
andar, khamoshi mein, ye acha chalta hai; band darwazay ke peechay ya shor
mein naam miss ho sakta hai. Chrome/Edge mein sab se behtar hai, aur
recognition ke liye browser ko internet bhi chahiye ho sakta hai.

### Whisper sunna — behtar Urdu pehchan

Sunna ab **Urdu voice detector race** hai: do kaan saath saath sunte
hain — browser ki **ur-PK Urdu pehchan** (bolte hi alfaaz screen par
"Sun raha hoon: …" line mein ate hain) aur tumhare apne PC par
**Whisper** (faster-whisper, offline). Jo pehle saaf jumla de, wohi
jeet-ta hai. Aadha suna jumla bhi qabool hai, kam confidence par bhi
reject nahi hota, aur Urdu script mein aya hukm (یوٹیوب پر گانا چلاؤ)
khud Roman Urdu hukm ban kar chal jata hai. Kuch saaf na mile to
Aroni **"dobara bolo" kabhi nahi kehta** — khamoshi se do dafa phir
sunta hai, phir jo best guess mila wohi chala deta hai. Live guftagu
mein bhi yehi race chalti hai, is liye jawab foran ata hai.

- **Sunna (Whisper)** wali list se model chuno: **Tiny** sab se tez,
  **Base** tez aur saaf (default, recommended), **Small** sab se saaf
  lekin sust. Pehli dafa chuna hua model download hoga (tiny ~75 MB,
  base ~145 MB, small ~500 MB), us ke baad sab offline hai.
  `START-ARONIC.bat` faster-whisper khud install/update kar deta hai.
- Bolo, khamoshi (1.4 second) par recording khud ruk jayegi, lekin kam
  se kam 1.2 second record lazmi hai taake jumla beech mein kat na jaye.
  Upar volume wali patti dikhati hai ke mic tumhari awaz pakar raha hai,
  aur suna hua jumla "Suna:" line aur chat mein nazar ata hai.
- Halki ya door ki awaz khud barabar zor par kar di jati hai (normalize),
  aur pehchan pehle Urdu, phir auto-detect, phir English try karti hai —
  jo saaf text de wahi ruk jati hai.
- Agar kabhi **"Whisper fail: open() got an unexpected keyword argument
  'metadata_errors'"** aye to ye puranay PyAV (`av`) package ka bug hai.
  Aroni ab recording ko WAV bana kar khud decode karta hai, is liye ye
  error ana hi nahi chahiye; phir bhi aye to Command Prompt mein chalao:
  `pip install -U av faster-whisper` aur Aroni dobara kholo.
- Whisper install na ho to Aroni khud browser wali pehchan par chala jata
  hai — sunna band nahi hota. Upar "Sunna:" wali line batati hai konsa chal raha hai.
- Room mode pehle browser pehchan se naam sunta hai; wo na ho ya bar bar
  fail ho to khud Whisper chunks (4 second record karke) par chala jata
  hai — sust hai lekin local hai.

### Gemini Live — asal speech-to-speech (sab se tez)

Ye sust jawab ka asal hal hai. **Gemini key lagi ho to ye default ON
hai** (Room wale khane mein **Gemini Live** button se band bhi kar sakte
ho). **Live** on karo ya **Bolo** dabao — bas bolna shuru kar do, naam
pukarna bhi zaroori nahi:

- Mic ki awaz seedha **Gemini Live** ko jati hai aur jawab bhi awaz
  (**Charon**) mein wapis ata hai. Beech mein na Whisper ka intezar hai,
  na alag awaz banne ka — is liye jawab foran shuru ho jata hai, 20
  second bolne par 42 second sochne wala masla nahi rehta.
- Google ka server khud samajhta hai kab tumhari baat khatam hui
  (server VAD). Aroni bol raha ho aur tum beech mein bolo to wo
  **foran chup karke sunega** (barge-in).
- Jo tum ne kaha aur jo Aroni ne bola, dono **chat mein transcript**
  ki surat mein nazar ate hain. Upar wali line pehli awaz tak ka waqt
  bhi batati hai.
- App khulte hi Live session **pehle se garam** ho jata hai (mic tab
  tak band rehta hai), is liye **Live** on karte hi connect ka intezar
  nahi hota — seedha baat shuru. Session keep-alive se zinda rehta hai.
- Jawab sirf **ek chhota jumla** hota hai. Hukm bolo to suna hua
  jumla dohrane ki bajaye sirf **"Ji Malik, abhi karta hon"** bolta
  hai aur kaam peeche saath saath ho jata hai — bolna rukta nahi.
- Likh kar bheji baat bhi isi session mein jati hai, jawab awaz mein
  ata hai. Hukm likho to wo hamesha ki tarah yahin chalega.
- Model `gemini-live-1` se shuru hota hai (Google ka mojooda Live model); wo
  na mile to baaki Live models aur phir doosri key khud try hoti hai.

**Sachi baatein:**

- Is mode mein **mic ki awaz Google ko jati hai** aur internet lazmi
  hai. Ye tumhari marzi se on hota hai — band karna ho to **Gemini
  Live** button OFF kar do, phir sab local/private rasta chalega.
- Muft key ki had hoti hai. Had aa jaye, key na ho ya connection fail
  ho jaye to Aroni sach bata kar khud **purana Live rasta** (browser
  Urdu pehchan + Whisper + Asad awaz) chala deta hai — baat rukti nahi,
  bas jawab thora sust ho jata hai.
- Live model Google badal sakta hai; is liye fallback models ki list
  rakhi hai aur jo chal jaye wo yaad reh jata hai.
- Gemini Live ke WebSocket mein Google key ko URL ke andar mangta hai
  (ye Google ka official tareeqa hai) — key sirf Google ko jati hai,
  kahin aur nahi, aur tumharay browser/app mein hi save rehti hai.

### Live mode — asal guftagu, baghair button dabaye (local rasta)

Gemini Live band ho ya key na lagi ho to ye local rasta chalta hai.
**Live** wala button on karo (Room mode khud saath on ho jata hai), ek
dafa **"Aronic"** bolo, phir bas baat karte raho:

- Jawab khatam hote hi Aroni khud dobara sunna shuru kar deta hai —
  har dafa button dabana ya naam lena zaroori nahi.
- Jawab chhota aur dost jaisa hota hai (1-2 jumlay), lambi list nahi.
- Aroni bol raha ho aur tum beech mein bolna shuru kar do to wo
  **chup karke tumhein sunega** (barge-in), phir tumhari nayi baat ka
  jawab dega.
- Lambi baat par beech mein "haan, sun raha hoon" jaisi chhoti tasdeeq
  bhi karta hai, asal insaan ki tarah.
- Band karna ho to bolo **"Allah Hafiz"** ya **"live band karo"** — wapis
  sirf "Aronic" naam sun kar jaagega. Live button dobara dabane se bhi
  band ho jata hai, aur pasand yaad rehti hai.

**Sachi baat:** barge-in mic ki awaz naap kar hota hai. Speaker ki awaz
bohat unchi ho ya room mein shor ho to kabhi apni goonj par ruk sakta
hai ya tumhari awaz miss kar sakta hai — aisi surat mein thora saaf aur
uncha bolo.

### PC control — bolo, ARONIC kar dega

Awaz ya likh kar hukm do, chat mein har kaam ka log bhi ayega:

| Bolo | Kya hoga |
| --- | --- |
| "YouTube par Atif Aslam ka gana chalao" | Pehli video dhoond kar chala dega |
| "WhatsApp kholo" | WhatsApp **desktop app** khulegi (web nahi) |
| "Ali ko WhatsApp par message karo ke main aa raha hoon" | Pehle confirm, phir desktop app mein Ali search karke chat khulegi aur message **saamne type karke bhej** dega |
| "WhatsApp par Ali ko call karo" / "video call karo" | Desktop app mein Ali search karke chat saamne khulegi aur voice/video call button dekh kar khud click karega |
| "Facebook par Ali Raza search karo" | Browser saamne khulega, site aur search type hoti dikhegi, pehla natija khulega. Instagram/X/GitHub bhi isi tarah |
| "Google par mausam search karo" | Browser saamne khulega, search type hoti dikhegi |
| "YouTube par Atif Aslam ka gana chalao" | Browser mein search type hogi; kai natayej hon to pehle poochhega konsa wala, phir wahi chalega |
| "Word kholo" / "Paint kholo" | Laptop par installed koi bhi app naam se khul jayegi; kai milti julti hon to pehle poochhega |
| "Word mein report search karo" | App khul kar us mein search saamne type hogi |
| "Notepad mein likho salaam Malik" | App khul kar saamne likha jayega |
| "Wifi settings kholo" | Settings saamne khul kar wifi search type hoga |
| "Gmail kholo" | Browser mein mail saamne khulega; kai account/profile hon to pehle poochhega konsa wala |
| "Awaz barhao / kam karo / band karo" | System volume badal jayega |

**Hifazat:** sirf wohi app khulti hai jo laptop par asal mein installed
mili (Start Menu / Desktop shortcuts / Windows AppsFolder se pehchani
jati hai) — koi arbitrary command nahi chalti, aur cmd/PowerShell/
Registry jaisay khatarnak system tools block hain. Browser profiles ke
sirf naam parhe jate hain, password kabhi nahi. Message default mein
**kabhi khud send nahi hota** — type karke ruk jata hai.

**Aroni Eyes — dekh kar click:** ab ye sirf WhatsApp tak nahi, har
app aur site par hai. Pehle Windows UI Automation (`uiautomation` /
`pywinauto`, BUILD-APP.bat khud laga deta hai — na lage to build nahi
rukta) se asal hisse naam/type se pehchane jate hain: WhatsApp ka
search khana, exact naam wali chat (Ali ke liye Alina nahi khulegi),
message khana, Send aur call button; browser mein YouTube/Facebook/
Instagram/Google/Mail/X/GitHub ka search khana aur query wala natija;
kisi bhi app ka search/likhne wala hisa; aur Windows Settings ka
search khana aur topic wali setting. Click hamesha usi hisse ke exact
center par hota hai, mouse saamne chalta dikhta hai aur Aroni bolta
hai "Dekh kar click kar raha hon". UIA na mile to screenshot OCR
(pytesseract, warna easyocr — dono optional) se likha hua lafz, phir
icon ki tasveer se template matching, aur aakhir mein purana
coordinate wala rasta chalta hai. Click ke baad screen dobara parh kar
verify bhi hota hai; verify saaf fail ho to doosra candidate try hota
hai.

**Pakka tareeqa:** app khulne ke baad Aroni pehle us ki window ko
saamne la kar bari (maximize) karta hai — pehle yehi masla tha ke app
khul jati thi lekin Aroni ki window samne rehti thi aur click/type
wahin lagta tha. Search khana kai jagah aur keyboard shortcuts
(Ctrl+F/Ctrl+N) se focus hota hai, naam aur message type karke
**parh kar confirm** bhi hota hai ke asal mein likha gaya; na likha
jaye to paste wala tareeqa, phir bhi na ho to Aroni bol kar batata
hai kahan ruka — khamosh kabhi nahi rehta. Har step chat + screen
overlay par dikhta hai aur `visual.log` file mein bhi likha jata hai
(Windows par `%APPDATA%\ARONIC AI\visual.log`), fail ho to screen ki
tasveer bhi wahi save hoti hai. Mouse insaan ki tarah ahista chalta
hua dikhta hai.

**Settings hamesha mehfooz:** Gemini keys, memory, awaz, pasand,
contacts aur kaam ki tareekh desktop app ki storage ke saath ek
backup file (`%APPDATA%\ARONIC AI\settings.json`) mein bhi save hoti
hain. App khulte hi wahan se khud load ho jati hain — refresh, nayi
build ya port badalne par keys dobara nahi dalni parti.
CLEAN-OLD.bat inhein haath nahi lagata. Isi liye reinstall par bhi
purani settings wahi milti hain. Sab saaf karke nayi shuruaat karni
ho to Settings mein **Settings reset karo** dabao — confirm karne par
backup file aur app ki settings dono saaf ho jati hain.

**Sachi had:** desktop app ka layout badal jaye to click miss ho sakta
hai, lekin ab Aroni wo miss pakar kar bol deta hai aur doosra tareeqa
try karta hai. App pehle se login ho to sab se behtar chalta hai. Ek
hi naam ki kai chats hon to pehli chat khulti hai, is liye pura naam
bolo. Asal window/click ka confirm tumharay laptop par hi hoga.

### Auto mode — bilkul hands-free (default OFF)

PC Control wale khane mein **Auto mode** ka toggle hai. Default **OFF** hai.
ON karne par pehle warning ayegi, kyunke phir:

- Message desktop app mein saamne type hokar **baghair confirm kiye khud
  send** ho jayega (pyautogui mouse/keyboard chalata hai —
  `pip install pyautogui`, START wali file khud install kar deti hai).
- "Ali ko WhatsApp call karo **aur bolo ke main late ho jaunga**" — call
  button khud click karne ki koshish hogi aur tumhari baat Asad awaz mein
  bol di jayegi.
- Gana chalana pehle hi auto hai.

**Sachi baatein, zaroor parho:**

- Ghalat chat khuli ho to message **ghalat banday ko ja sakta hai**. Auto
  mode sirf tab on karo jab desktop app login ho aur naam pura bola ho.
- Call button ki jagah WhatsApp layout par hai — kabhi miss ho sakta hai.
  `docs/whatsapp-call.png` mein call button ki tasveer rakho to pehchan
  behtar ho jati hai.
- Call par tumhari awaz doosri taraf **saaf tabhi jayegi jab virtual cable**
  lagi ho. Baghair cable ke mic speaker ki awaz pakrega — halki aur goonj
  wali. Saaf awaz ke liye **VB-CABLE** lagao:
  1. vb-audio.com/Cable se VB-CABLE download karke install karo, PC restart.
  2. Windows Sound settings mein playback device **CABLE Input** rakho jab
     call par bolna ho (Aroni ki awaz cable mein jayegi).
  3. WhatsApp call ki mic setting mein **CABLE Output** chuno.
  4. Kaam ho jaye to playback wapis apne speaker par kar do.
- WhatsApp automation un ki sharaait (ToS) ke khilaf ja sakti hai — ye tum
  apne risk par istemal karte ho, is liye ye default OFF hai aur sirf tumhare
  apne account par, tumhare kehne par chalta hai.
- Mouse screen ke corner mein le jao to pyautogui ruk jata hai (failsafe).

### Mobile remote — phone se Aroni

PC par chalao:

```bash
python aronic.py --lan
```

Console par mobile URL aur 6 hindsay wala **PIN** ayega. Wahi URL aur PIN
PC wali Aroni screen par QR code ke saath bhi
dikhega. Phone ko **usi WiFi** par rakho, QR scan karo ya URL likho, PIN
lagao — ab phone se chat, awaz aur PC control sab chalega. Chat PC ke
Ollama se hi hoti hai (proxy ke zariye), phone par kuch install nahi karna.

- PIN ke baghair doosra device chat/action nahi kar sakta. PIN sirf PC
  wali screen par dikhta hai, phone ko kabhi nahi bheja jata.
- Desktop app mein bhi: `ARONIC.exe --lan` (ya `python desktop.py --lan`).
- **Ghar se bahir** se istemal karna ho to PC aur phone dono par
  **Tailscale** (muft) lagao aur Tailscale wala IP istemal karo.
  Port ko internet par seedha kabhi mat kholo.

### Roz ka saathi — briefing, reminder, screen, file

- **Morning briefing:** "subah ki briefing sunao" — waqt, tareekh, mausam
  (Open-Meteo, koi API key nahi; location na mile to Kot Addu), aaj ke
  reminder aur yaad wali baat.
- **Reminder:** "10 minute baad yaad dilao ke paani peena hai" ya
  "kal 9 baje reminder lagao ke class hai" — waqt par bol kar yaad dilayega.
  Browser/app khula rehna chahiye.
- **Timer:** "5 minute ka timer lagao".
- **Screen awareness:** "Screen dikhao" dabao, jo window chaho share karo.
  Vision model ho (`ollama pull llava`) to screen samjha dega; na ho to
  tasveer dikha kar saaf bata dega ke model chahiye. Bina ijazat kabhi nahi dekhta.
- **File search:** "meri CV file dhoondo" — sirf Downloads, Documents aur
  Desktop mein dhoondta hai, list mein se click karke kholo.
- **Clipboard:** "clipboard parho" ya "clipboard ka khulasa karo".
- **Khabrain:** "khabrain sunao" — BBC Urdu headlines.
- **System:** "battery kitni hai" — battery/CPU/RAM (`pip install psutil`).
- **Power:** "laptop shutdown karo", "band kr do laptop", "laptop off
  karo", "PC lock karo" — pehle "haan" confirm maangega ("pakka/foran/
  completely shutdown karo" wazeh hukm ho to dobara nahi poochhega,
  foran chalega), phir **3 second** mein mukammal band/restart hoga.
  Ginti ke doran "shutdown cancel karo" bolo to ruk jayega.
- **Custom personality:** left side "Apni personality banao" mein naam,
  andaaz aur hidayat likh kar Save karo. Mood se core ka rang badalta hai,
  aur salaam subah/dopahar/shaam/raat ke hisaab se hota hai.

### Personality modes

| Mode | Kab istemal karo | Misal |
| --- | --- | --- |
| **Assistant** | Seedha, saaf aur kaam ka jawab chahiye | "Mujhe kal ke liye study plan bana do" |
| **Mentor** | Kuch seekhna hai, step by step | "Prompt injection kya hoti hai, asaan alfaaz mein samjhao" |
| **Friend** | Halki phulki Roman Urdu baat cheet | "Yaar aaj bohat thak gaya hoon" |
| **Guardian** | Security wala shak ya sawal hai | "Ye link aya hai, click karun ya nahi?" |

Mode badalte hi ARONIC ka lehja aur jawab dene ka andaaz badal jata hai.

### Memory istemal karna

Aroni ko apne baray mein batao, wo yaad rakh lega:

- "Mera naam Malik hai"
- "Main Kot Addu mein rehta hoon"
- "Mujhe cyber security pasand hai"
- "Yaad rakho, mujhe subah jaldi uthna hai"

Yaad ki hui baatein memory panel mein chips ki surat mein nazar ati hain.
Sab bhoolna ho to wahi se ek click mein memory saaf kar sakte ho.

Memory sirf tumhare browser ke `localStorage` mein rehti hai — kisi server
par upload nahi hoti.

### Guardian tools

Guardian tools tumhare device par chalte hain. Jo link, password ya prompt
tum check karte ho, wo kahin bheja nahi jata.

#### 1. Phishing link checker

Koi mashkook link aye to click karne se pehle yahan paste karo. Aroni
0–100 ka risk score aur wajah batata hai — HTTPS hai ya nahi, domain asli
brand se milta hai ya nahi, shortener hai, ajeeb domain ending hai, ya
"free gift / urgent verify" jaisi dabao wali zuban hai.

#### 2. Password strength checker

Password likhte hi strength meter aur tips nazar ate hain. Asal password
kisi shared screen par mat likho — milta julta test password istemal karo.

#### 3. Prompt-injection demo test

Koi prompt paste karo jo kisi chatbot ko behkane ke liye likha gaya ho.
Aroni batata hai ke us mein injection ki nishaniyan kitni mazboot hain.
Sample attack button se ek tayyar misal bhi try kar sakte ho.

### Asal test results

Ye numbers main ne khud chala kar liye hain, andazay se nahi likhe:

| Test | Result |
| --- | --- |
| Asal YouTube link check | **0/100 — LOW RISK** |
| Nakli `youtube-free-gift` wala link | **90/100 — BLOCK** |
| Kamzor password | **14/100** |
| Mazboot password | **95/100** |
| Prompt-injection sample attack | **68/100** |
| Saaf, aam prompt | **0/100** |

### Extra options

```bash
python aronic.py --port 9000     # doosra port istemal karo
python aronic.py --no-browser    # browser khud na khule
python aronic.py --lan           # mobile remote (PIN ke saath)
```

Default port `8765` hai. Agar wo busy ho to Aroni khud khaali port dhoond
leta hai.

---

## Roman Urdu Examples

Tum Roman Urdu mein bolo ya likho, Aroni jawab Roman Urdu mein dega:

| Tum bolo | Aroni kuch is tarah jawab dega |
| --- | --- |
| "Assalam o alaikum" | "Walaikum assalam! Main Aroni hoon — tumhara AI dost aur bodyguard." |
| "Tum kon ho?" | "Main ARONIC AI hoon. Voice, memory aur Guardian security tools ke saath." |
| "Mera naam Malik hai" | "Theek hai Malik, yaad kar liya." |
| "Mujhe phishing samjhao" | Mentor mode mein step by step, asaan Roman Urdu mein samjhaye ga |
| "Ye link check karo" | Guardian tools mein score aur wajah ke saath report milegi |
| "Ek joke sunao" | Friend mode mein halka phulka joke hazir |

> Sach ye hai ke Ollama wala chhota model kabhi kabhi English mein phisal
> sakta hai. Demo mode ke jawab pakkay Roman Urdu hain, aur bara model
> lagao ge to Roman Urdu aur behtar ho jayegi.

---

## Troubleshooting

| Masla | Hal |
| --- | --- |
| `python` command nahi milti | Python dobara install karo aur **Add Python to PATH** tick karna mat bhoolna. Phir Command Prompt band karke dobara kholo |
| "Ollama offline — demo mode" likha ata hai | Ollama install hai ya nahi check karo, phir `ollama serve` chalao ya Windows par `START-ARONIC.bat` istemal karo |
| Ollama online hai lekin model list khaali hai | Model pull nahi hua. `ollama pull qwen3:8b` chalao, phir page refresh karo |
| Jawab bohat sust hai | Model RAM ke hisaab se bara hai. Chhota model try karo, ya doosri bhaari apps band kar do. 8 GB RAM recommended hai |
| Mic kaam nahi karta | Browser ko microphone ki ijazat do. Chrome/Edge istemal karo, aur page `localhost` se khula ho |
| Room mode door se naam nahi pakarta | Room khamosh karo, laptop ka dhakkan khula aur screen apni taraf rakho, saaf aur thora uncha bolo. Pankha/TV band karke try karo — shor mein browser naam miss kar sakta hai |
| Room mode khud band ho jata hai | Chrome khamoshi par recognition band kar deta hai, Aroni khud dobara chala deta hai. Bar bar band ho to mic ijazat aur internet check karo |
| Awaz robot jaisi lagti hai | Neural awaz nahi mili, Aroni browser voice par gir gaya hai. Internet check karo, aur `pip install edge-tts` chalao (Windows par `START-ARONIC.bat` ye khud karta hai). Awaz wali list mein Asad ya Uzma chuna ho, Browser voice nahi |
| Port busy wala error | `python aronic.py --port 9000` chala lo |
| Autostart kaam nahi karta | Aroni folder move to nahi ho gaya? Folder wapis rakho ya `INSTALL-AUTOSTART.bat` dobara chalao. Python aur Ollama install hona bhi zaroori hai |
| Windows "Windows protected your PC" (SmartScreen) warning deta hai | Ye nayi, bina signature wali exe par aam hai. **More info** par click karo, phir **Run anyway** dabao. App tum ne khud apne laptop par banayi hai, is liye ye qadam mehfooz hai |
| `ARONIC.exe` pehli dafa sust khulti hai | Ek-file wali app pehli dafa khud ko kholti hai, kuch second lagte hain. Doosri dafa se tez hogi. Antivirus pehli dafa scan kare to aur dair lag sakti hai |
| App khulti hai lekin "Ollama offline" likha ata hai | Ollama chal nahi raha. Start Menu se **Ollama** kholo, ya Command Prompt mein `ollama serve` chalao, phir app band karke dobara kholo. Model pull hai ya nahi, `ollama list` se check karo |
| `BUILD-APP.bat` fail ho jata hai | Internet aur Python check karo — `python --version` chalana chahiye. Folder zip ke andar se to nahi chala rahe? Pehle extract karo, phir chalao |
| `INSTALL-APP.bat` kehta hai app bani nahi | Pehle `BUILD-APP.bat` chalao aur "Ho gaya" wala message dekho, us ke baad install wala chalao |
| App mein mic / room mode nahi chalta | App window mein mic WebView2 ki ijazat par hai. Na chale to room mode ke liye `START-ARONIC.bat` se browser wala tareeqa istemal karo |
| Jawab English mein ajata hai | Chhota model kabhi phisal jata hai. Bara model pull karo, ya Aroni ko yaad dilao: "Roman Urdu mein jawab do" |

---

## Tests

```bash
python test_aronic.py
```

**Sunna aur search accurate:** bigra suna naam/gana khud theek hota hai
(Ahmad → Ahmed, Jainab → Zainab, "Atif Islam" → Atif Aslam, "Arjit Sing"
→ Arijit Singh). Yaad walay contacts se pehle milaya jata hai, browser
Urdu pehchan aur Whisper ki race mein jo candidate saaf hukm banay wohi
jeetta hai, aur naam par shak ho to search/message se pehle ARONIC naam
confirm karta hai — ghalat banday ko message ya ghalat gana nahi chalta.

Abhi **462 tests** hain (186 main + 276 core) aur sab pass hain. In mein launcher ka asal HTTP serve,
living core, voice, room mode wake word, neural awaz ka `/api/speak` endpoint, Ollama model picker, memory, chaaro modes, Guardian tools,
quick actions aur Roman Urdu default jawab — sab check hota hai.

---

## Project Structure

```text
aronic/
├── index.html              # ARONIC ka poora interface aur dimagh se rabta
├── aronic.py               # Launcher — local server + browser kholta hai
├── test_aronic.py          # 186 tests, tests/ mein 144 core tests
├── desktop.py              # Desktop app — apni native window, browser nahi
├── BUILD-APP.bat           # Windows: ARONIC.exe banao (ek dafa)
├── INSTALL-APP.bat         # Windows: app Desktop + Start Menu mein lagao
├── requirements.txt        # edge-tts (neural awaz) + pywebview (app window)
├── START-ARONIC.bat        # Windows: ek click mein Ollama + Aroni
├── INSTALL-AUTOSTART.bat   # Windows: login par khud jaagne ki setting
├── REMOVE-AUTOSTART.bat    # Windows: autostart band karna
├── docs/
│   └── screenshot.png      # README screenshot
├── LICENSE
└── README.md
```

Optional packages: `edge-tts` neural awaz, `faster-whisper` behtar sunna,
`pyautogui` Auto mode, `qrcode` mobile QR, `psutil` battery/CPU, aur
`pywebview` desktop app window ke liye. Jo package na ho, wo feature
saaf message de kar band rehta hai — Aroni crash nahi karta.

---

## Sachi Baat — Limits

Main jhooti baat nahi likhunga, is liye saaf sun lo:

- **Screen awareness abhi nahi hai.** Aroni tumhari screen nahi dekhta.
  Ye roadmap mein hai.
- **Room mode browser ke mic par hai.** “Aronic” bol kar door se bula sakte
  ho, lekin ye khaas wake-word chip nahi — browser ki speech recognition
  musalsal chalti hai. Shor, band darwaza ya bohat door se naam miss ho
  sakta hai, aur recognition ke liye internet chahiye ho sakta hai.
- **PC control visual hai lekin layout par munhasir hai.** Sirf installed
  apps khulti hain, arbitrary command nahi chalti. Desktop app ka layout
  badle ya window chhoti ho to click miss ho sakta hai. Message/call
  automation WhatsApp ki sharaait ke khilaf ja sakti hai (Auto mode is
  liye default OFF hai).
- **Call par awaz ke liye VB-CABLE chahiye** saaf sunai dene ke liye,
  warna mic speaker se halki awaz pakrega.
- **Screen awareness vision model mangti hai** (`ollama pull llava`) aur
  har dafa tumhari ijazat se screen share hoti hai.
- **Mobile remote usi WiFi par hai.** Bahir se sirf Tailscale jaisay mehfooz
  tareeqay se — port internet par seedha mat kholo.
- **Neural awaz ko internet chahiye.** Asad/Uzma awazein Microsoft ki voice
  service se banti hain, is liye jawab ka text wahan jata hai. Offline ho to
  browser voice chalti hai — wo robot jaisi lag sakti hai, ye system ki
  voices par munhasir hai. Mic se sunna Whisper (local) ya browser par hai;
  Room mode ka musalsal sunna abhi browser par hai.
- **Model tumhara, jawab usi ke.** Chhota model chhoti baat karega.
  Bara model lagao ge to Aroni zyada samajhdar hoga.
- **Guardian tools madad hain, guarantee nahi.** 0 score ka matlab ye nahi ke
  link 100% mehfooz hai — hoshiyar hamesha raho. Aur kisi ke system ko test
  karna ho to sirf apna system, ya likhi hui ijazat ke saath.

---

## Roadmap

- [x] Screen awareness — ijazat se screen dekh kar madad (llava model ke saath)
- [x] Wake word — Room mode: “Aronic” bolo aur Aroni jaag jaye
- [x] Whisper sunna — local, behtar Urdu pehchan
- [x] PC control — YouTube, WhatsApp, apps, volume (whitelist)
- [x] Auto mode — hands-free message/call (default OFF, warning ke saath)
- [x] Mobile remote — phone se PIN ke saath, Tailscale se bahir se bhi
- [x] Subah ki briefing — mausam, reminder aur plan
- [x] Custom personality, mood, reminders, timer, file search, news, system info
- [ ] Punjabi awaz
- [x] Room mode mein Whisper chunks fallback (browser fail ho to)
- [x] Live mode — musalsal guftagu, barge-in, backchannel
- [x] Gemini Live — asal speech-to-speech, Charon awaz, fori jawab (key ke saath default ON, fail ho to local Live fallback)
- [x] Native desktop version — `BUILD-APP.bat` se `ARONIC.exe` banta hai

Jo cheez roadmap mein hai, wo abhi bani nahi hai. Jab banegi, yahan tick ho
jayegi.

---

## Open Source Shukriya

Aroni in open-source projects ki madad se sunta aur bolta hai — sab
ka shukriya:

| Project | Kaam | License |
| --- | --- | --- |
| [Silero VAD](https://github.com/snakers4/silero-vad) | Awaz hai ya khamoshi, ye pehchanna aur khamoshi kaatna (optional) | MIT |
| [openWakeWord](https://github.com/dscripka/openWakeWord) | Wake naam ki pehchan (optional, custom model ke saath) | Apache-2.0 (code) |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) | Local Whisper sunna (andar Silero VAD bhi istemal hota hai) | MIT |
| [edge-tts](https://github.com/rany2/edge-tts) | Asad/Uzma neural awazein | LGPL-3.0 |

**Silero VAD** optional hai: `silero-vad` package install ho to server
Whisper se pehle khamoshi kaat deta hai, sunna tez aur saaf hota hai.
Na ho to kuch nahi rukta — Whisper ka apna VAD waisa hi kaam karta hai.
Band karna ho to `ARONIC_SILERO_VAD=0` set kar do.

**openWakeWord** bhi optional hai aur is ke liye apna train kiya hua
"Aronic" model chahiye: model file `aronic_wake.onnx` naam se is
folder mein rakho (ya `ARONIC_WAKE_MODEL` mein path do). Hum koi tayyar
wake model bundle nahi karte — openWakeWord ke tayyar models ki license
alag (CC BY-NC-SA) hai aur wo "Aronic" naam ke hain bhi nahi. Model na
ho to wake word browser ki Urdu pehchan se hi chalta hai, bilkul waisa
jaisa pehle tha.

`START-ARONIC.bat` pehli dafa poochh kar ye optional package lagata hai
(default NAHI, download bara hai) aur fail ho jayen to bhi Aroni pura
chalta hai. `ARONIC.exe` mein ye detector bundle nahi hota (torch ke
saath exe bohat bari ho jati) — exe mein Whisper ka apna VAD aur
browser wake word chalta hai, baaki sab waisa hi hai.

---

## License

MIT — tafseel [LICENSE](LICENSE) file mein hai.

Interface ke neeche **Developed by Malik Ahsan** ka tag bhi hai.
Aroni asal assistant ki tarah bartao karta hai: khud salaam karta hai,
pichli baat aur memory yaad rakhta hai, kaam ho jaye to Roman Urdu mein
report deta hai, aur sawal sirf tab poochhta hai jab waqai zaroorat ho.

**Developed by Malik Ahsan**

— Malik Ahsan Riaz

---

## Aroni Core 2.0 — Modular Upgrade (2026-12-22)

Purani app waisi ki waisi hai; us ke gird ek naya modular core
(`aronic_core/`) lag gaya hai. Tafseel: [docs/UPGRADE_PLAN.md](docs/UPGRADE_PLAN.md)

**Core mein kya hai**

- **Intent + Planner** — English, Urdu aur Roman Urdu mixed commands samajhta
  hai, multi-step plan banata hai. Masalan:
  "Chrome kholo aur YouTube par motivational videos search karo",
  "WhatsApp kholo aur Ali ko message bhejo ke main 10 minute mein aa raha hoon",
  "YouTube par Python programming tutorial chalao".
- **Permissions** — message/email bhejna, file delete, purchase aur
  security/power changes baghair tumhari tasdeeq ke nahi honge.
  Emergency stop: **"Aronic Stop"** ya "ruk jao".
- **Action history** — har core action audit log mein likha jata hai
  (secrets redact ho kar). Dashboard ke "Aroni Core" panel mein status,
  permission gates, plan preview aur history dikhti hai.
- **Adapters** — Desktop, Browser, YouTube, WhatsApp (uncertain/ambiguous
  contact par message kabhi nahi jata, pehle tasdeeq), aur Fiverr, Upwork,
  LinkedIn, Gmail, Drive, Docs, Sheets, Calendar, Office ke official
  sites/search khultay hain; reply/proposal draft bhi banta hai. Account ke
  andar ka kaam tumhare apne login ke baad hi hoga — CAPTCHA ya login bypass
  kabhi nahi.
- **Voice** — "Hey Aronic" wake word detection, interruptible voice session,
  Urdu/English/Roman Urdu language detection, Whisper + edge-tts adapters.
- **Screen understanding** — semantic UI element model (button/input/chat),
  OCR/screenshot adapters, action ke baad verify.
- **Credentials** — OS keyring ya environment variables mein; plain text
  file mein kabhi nahi.

**Core endpoints** (PIN-gated, puranay endpoints waisay hi hain):
`GET /api/core/status`, `POST /api/core/plan` (sirf plan preview,
kuch execute nahi hota).

**Tests**

```
python -m unittest test_aronic -v          # puranay tests
python -m unittest discover -s tests -v    # naye core tests
```

**Windows installer**

1. `BUILD-APP.bat` chalao — `dist\ARONIC.exe` banegi (core bundle ke saath).
2. Inno Setup 6 lagao, `installer\Aroni.iss` kholo, Compile dabao —
   `installer\Output\Aroni-Setup.exe` tayyar.
3. Autostart installer mein opt-in hai, default OFF. Baghair tumhari
   ijazat ke Aroni khud nahi khulega.

**Windows par pehle ye test karo** (ye cheezein Linux par verify nahi ho
saktin, is liye in ka daawa nahi kiya gaya):

1. "Hey Aronic" wake word asal mic se, Urdu/Roman Urdu commands.
2. Chrome/YouTube khulna aur search/play; WhatsApp par sahi contact ko
   tasdeeq ke baad message.
3. Volume/brightness, window minimize/maximize/switch.
4. Fiverr/Upwork/LinkedIn/Gmail login ke baad inbox aur draft reply.
5. `BUILD-APP.bat` se exe aur Inno Setup se installer.
\n\n---

## V3 Core Upgrade

V3 adds four reusable building blocks while keeping the existing UI and
installation scripts intact:

- Context memory with relevance ranking, categories, expiry and forget controls.
- Multi-step workflow runner with permission checks and stop-on-failure.
- Explicit plugin/action allow-list registry.
- Bounded retry/recovery helper for safe, idempotent operations.

See [V3 feature notes](docs/V3_FEATURES.md) for API examples and current
integration limitations. 



## ARONIC AI — Complete Upgrade

ARONIC AI existing UI, branding, scripts aur settings preserve karke ye asal
systems jorta hai (koi fake button nahi):

- **Brain:** multi-turn context, long-term memory se relevant yaad,
  provider fallback (cloud fail ho to local), qwen3:8b default model.
- **Memory:** persistent search/relevance, dedupe, expiry, update,
  export/import — dashboard Core panel se yaad dekho/rakho.
- **Tasks:** multi-step plan background mein, progress, cancel,
  checkpoint, verify, idempotent step par ek retry.
- **Plugins:** `plugins/` folder se discovery, manifest allow-list,
  enable/disable, health, sample plugin `sample_echo`.
- **Voice:** mic selection, noise suppression/echo cancellation,
  wake word, interruption aur **Aronic Stop** / Stop button.
- **Security:** PIN-protected ARONIC AI endpoints (purane `/api/v4/...` raste compatibility ke liye), permission gates,
  sensitive action par tasdeeq, audit log mein secret redaction.

Tafseel: [docs/V4_FEATURES.md](docs/V4_FEATURES.md) · [docs/ULTIMATE.md](docs/ULTIMATE.md) · [docs/SECURITY.md](docs/SECURITY.md).
- **Agent:** goal do, plan ke har sensitive action ko Approve/Reject karo, phir chalao; progress, cancel, STOP reset, task history.
- **Organizer/Backup/Health:** Downloads preview→apply→undo, validated backup/restore, CPU/RAM/storage/online-offline health, AI usage limit.
Tests: **402 pass** (186 main + 216 core), JS syntax check pass.
Sachai: asal mic, WhatsApp/Chrome layout, OCR, brightness aur Windows
installer Malik ke 14-inch Windows laptop par hi confirm honge.

## ARONIC AI — Personal AI Agent Workstation

Unified Communication Center dashboard mein cyan workstation panel ke
saath: WhatsApp Business Cloud API, Discord bot, Slack, Gmail,
Outlook (Microsoft Graph), Google Calendar/Meet connectors aur
iMessage bridge (Apple device lazmi, Windows par unavailable).
Jo platform connected nahi woh saaf **auth required/unavailable**
dikhta hai — fake message/status nahi. Bhejna draft → tumhari
approval → send hai, duplicate ledger dobara bhejna rokta hai.
Projects, notifications (quiet hours), workflows (aaj ki summary,
meetings, pending replies, project update), security center
(enable/disable/disconnect) aur voice commands bhi jud gaye hain.
Tokens sirf environment/keyring mein; setup har platform ka
[docs/WORKSTATION.md](docs/WORKSTATION.md) mein hai, misal
`connectors.example.env`.
Tests: **402 pass** (186 main + 216 core; workstation/gap-fix mock-API
tests samet), JS syntax check aur asal HTTP smoke pass. Live
integration tumharay apne accounts/tokens se hi confirm hogi.


## Production hardening
Unified agent (`/api/agent` — chat, voice aur dashboard ek hi engine),
provider settings (local Ollama `qwen3:8b` default; cloud sirf tumhari
choice par, fees provider ki), API rate limiting, audit log, editable
drafts aur sent/failed tracking. Open-source guides: CONTRIBUTING.md,
docs/ARCHITECTURE.md, docs/INSTALL.md, docs/AUDIT.md. Tests: **402 pass**
(186 main + 216 core).


## Open-source alpha

ARONIC AI free aur open-source hai — koi account ya subscription lazmi
nahi. Local Ollama default hai (`ollama pull qwen3:8b`), cloud optional
aur sirf tumhari ijazat se. Dashboard mein Setup wizard, Models,
Workflows aur Memory ON/OFF hai. Tafseel: docs/SETUP.md,
docs/PROVIDERS.md, docs/API.md, docs/SDK.md.
Tests: **402 pass** (186 main + 216 core).


## Vision, Computer Operator aur Marketplace

Dashboard mein **Vision** panel hai: image/screenshot do, OCR aur
local vision model (llava/moondream ho to) se screen samjho; screen/
camera sirf ijazat se, camera indicator ke saath, cloud vision alag
ijazat se. **Computer Operator** plan preview aur approval ke baad
app/browser/file kaam karta hai, STOP aur ON/OFF ke saath; delete
recycle hota hai, permanent nahi. **Agent Marketplace** local catalog
hai (hosted nahi): plugin permissions parh kar approve karo, tab
install/update/uninstall hoga. Tafseel: docs/VISION.md,
docs/OPERATOR.md, docs/MARKETPLACE.md.
Tests: **402 pass** (186 main + 216 core).

## Research, Documents, Workflow Builder aur Tasks

Dashboard mein **Research Center** hai: source do ya ijazat se URL
fetch karo, citation sirf asal source ki hogi, shak ho to Uncertain
likha ayega. **Document Tools** PDF/DOCX/XLSX/CSV/TXT/MD parh kar
summary aur table analysis dete hain, aur TXT/MD/CSV/DOCX/XLSX file
bana kar download karte hain (purani file overwrite nahi hoti).
**Workflow Builder** visual nodes/edges ke saath workflow banata/edit
karta hai, **Task Engine** dependencies, pause/resume aur approval ke
saath task chalata hai. Reminders inspect/pause/delete ho sakte hain,
memory passphrase se encrypt ho sakti hai, aur Diagnostics panel
security/approvals dikhata hai. Tafseel: docs/FINAL.md.
Tests: **402 pass** (186 main + 216 core).
