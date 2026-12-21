# ARONIC AI

### Tumhara apna AI character — dost bhi, bodyguard bhi

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM-000000?logo=ollama&logoColor=white)](https://ollama.com/)
[![Roman Urdu](https://img.shields.io/badge/Roman%20Urdu-Default%20Reply-1F7A3A)](#roman-urdu-examples)
[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)](#windows-installation)
[![Kali Linux](https://img.shields.io/badge/Kali-Linux-557C94?logo=kalilinux&logoColor=white)](#kali-linux-installation)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Main ek aisa AI banana chahta tha jo sirf chat box na ho. ARONIC screen par
zinda lagta hai, awaz mein baat karta hai, tumhein yaad rakhta hai, Roman Urdu
mein jawab deta hai — aur saath mein tumhari hifazat bhi karta hai.

Sab se achi baat ye hai ke is ka dimagh tumhare apne PC par chalta hai.
Ollama ke zariye local model istemal hota hai, is liye koi monthly fees nahi
aur tumhari chat kisi cloud server par nahi jati. Ollama band ho to ARONIC
demo mode mein phir bhi baat kar leta hai, taake tum pehle character ko try
kar sako.

> **Short mein:** voice + memory + personality + security tools, sab ek hi
> jagah, aur dimagh tumhare apne laptop mein.

---

## Screenshot

![ARONIC AI screenshot](docs/screenshot.png)

*ARONIC ka living core, personality modes aur Guardian tools ek hi screen par.*

---

## Features

| Feature | Kya karta hai |
| --- | --- |
| **Living core** | Black/red sci-fi core jo idle, sunte, sochte aur bolte waqt alag andaaz mein harkat karta hai |
| **Voice chat** | Mic se bolo, ARONIC sunega; jawab awaz mein bhi dega. Urdu aur English dono |
| **Roman Urdu replies** | Jawab pehle Roman Urdu mein ata hai, chahe tum English mein likho. Technical alfaaz English mein reh sakte hain |
| **Local AI brain** | Ollama se judta hai aur tumhare pull kiye hue models khud list mein ajate hain |
| **Demo mode** | Ollama band ho tab bhi salaam, memory, mode aur Guardian wali baat chalti hai |
| **Memory** | Naam, sheher aur pasand yaad rakhta hai. Memory sirf tumhare browser mein rehti hai |
| **4 personality modes** | Assistant, Mentor, Friend aur Guardian — har mode ka andaaz alag |
| **Guardian tools** | Phishing link checker, password strength checker aur prompt-injection demo test |
| **Quick actions** | YouTube, GitHub, portfolio, Gmail waghera ek tap par |
| **Windows autostart** | Laptop on hote hi ARONIC khud jaag jata hai (optional) |
| **Privacy first** | Chat local Ollama ko jati hai, Guardian checks device par hote hain, memory browser mein rehti hai |

---

## Requirements

| Cheez | Requirement |
| --- | --- |
| **Operating system** | Windows 10/11 ya Kali Linux |
| **Python** | 3.10 ya us se naya |
| **Browser** | Chrome ya Edge recommended hai, khaas taur par voice ke liye |
| **AI brain** | [Ollama](https://ollama.com/download) + `llama3.2` model (takreeban 2 GB download) |
| **RAM** | 8 GB recommended. Zyada RAM ho to bara model bhi aaram se chalega |
| **Disk space** | Model ke liye takreeban 2 GB, ARONIC khud bohat halka hai |
| **Microphone** | Optional — sirf voice chat ke liye. Likh kar bhi baat ho sakti hai |
| **Internet** | Sirf pehli dafa Python, Ollama aur model download karne ke liye. Us ke baad local model offline bhi chalta hai |

> Ollama na bhi ho to ARONIC khul jayega aur demo mode chalega. Asal samajhdar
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
   ollama pull llama3.2
   ```

   Ye takreeban 2 GB ka download hai, pehli dafa thora waqt lagega.

### Step 3 — ARONIC chalao

1. Is project ko download karke folder kholo. Folder ko aisi jagah rakho jahan
   wo hamesha rahe, misal `C:\ARONIC`.
2. Folder mein Command Prompt kholo aur chalao:

   ```bat
   python aronic.py
   ```

3. Browser khud khul jayega. Upar **Ollama online** likha aye to samjho
   ARONIC ka dimagh jud gaya hai.

Bas. Ab **Talk to ARONIC** dabao aur bolo, ya neeche likh kar bhejo.

### Ek click se chalana

Roz command likhne ka dil na kare to folder mein mojood
**`START-ARONIC.bat`** par double click kar do. Ye Ollama bhi chala dega aur
ARONIC bhi khol dega.

---

## Windows Autostart — laptop on hote hi ARONIC jaage

Agar tum chahte ho ke laptop khulte hi ARONIC khud hazir ho jaye:

1. Pehle upar wale steps se Python aur Ollama install kar lo, aur ek dafa
   `python aronic.py` chala kar check kar lo ke sab theek hai.
2. ARONIC folder ko usi jagah rehne do jahan tum ne rakha hai.
3. **`INSTALL-AUTOSTART.bat`** par double click karo.
4. "Ho gaya" likha aye to samjho autostart lag gaya.

Ab har dafa Windows mein login hote hi Ollama chalega aur ARONIC browser mein
khul jayega.

**Autostart band karna ho** to **`REMOVE-AUTOSTART.bat`** chala do.

> Note: autostart tumhare ARONIC folder ki jagah yaad rakhta hai. Folder ko
> kahin aur move karo to `INSTALL-AUTOSTART.bat` dobara chala lena.

---

## Kali Linux Installation

Terminal kholo aur ye commands chalao:

```bash
sudo apt update
sudo apt install -y python3
curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.2
```

Phir ARONIC folder mein ja kar:

```bash
python3 aronic.py
```

Browser khud khul jayega. Agar Ollama pehle se chal raha hai to bas aakhri
wali command kaafi hai. Voice ke liye Chrome ya Chromium behtar rahega.

---

## Usage Guide

### Baat shuru karna

1. ARONIC chalao (`python aronic.py` Windows par, `python3 aronic.py` Kali par).
2. Upar status dekho — **Ollama online** matlab asal model tayyar hai,
   **Demo mode** matlab Ollama band hai aur jawab limited honge.
3. Model wali list se apna model chuno. Jo model tum ne pull kiya hoga,
   wahi nazar ayega.
4. **Talk to ARONIC** daba kar bolo, ya neeche box mein likh kar bhejo.
5. Jawab awaz mein sunna ho to voice on rakho, band karna ho to wahi se
   off kar do.

### Personality modes

| Mode | Kab istemal karo | Misal |
| --- | --- | --- |
| **Assistant** | Seedha, saaf aur kaam ka jawab chahiye | "Mujhe kal ke liye study plan bana do" |
| **Mentor** | Kuch seekhna hai, step by step | "Prompt injection kya hoti hai, asaan alfaaz mein samjhao" |
| **Friend** | Halki phulki Roman Urdu baat cheet | "Yaar aaj bohat thak gaya hoon" |
| **Guardian** | Security wala shak ya sawal hai | "Ye link aya hai, click karun ya nahi?" |

Mode badalte hi ARONIC ka lehja aur jawab dene ka andaaz badal jata hai.

### Memory istemal karna

ARONIC ko apne baray mein batao, wo yaad rakh lega:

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

Koi mashkook link aye to click karne se pehle yahan paste karo. ARONIC
0–100 ka risk score aur wajah batata hai — HTTPS hai ya nahi, domain asli
brand se milta hai ya nahi, shortener hai, ajeeb domain ending hai, ya
"free gift / urgent verify" jaisi dabao wali zuban hai.

#### 2. Password strength checker

Password likhte hi strength meter aur tips nazar ate hain. Asal password
kisi shared screen par mat likho — milta julta test password istemal karo.

#### 3. Prompt-injection demo test

Koi prompt paste karo jo kisi chatbot ko behkane ke liye likha gaya ho.
ARONIC batata hai ke us mein injection ki nishaniyan kitni mazboot hain.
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
```

Default port `8765` hai. Agar wo busy ho to ARONIC khud khaali port dhoond
leta hai.

---

## Roman Urdu Examples

Tum Roman Urdu mein bolo ya likho, ARONIC jawab Roman Urdu mein dega:

| Tum bolo | ARONIC kuch is tarah jawab dega |
| --- | --- |
| "Assalam o alaikum" | "Walaikum assalam! Main ARONIC hoon — tumhara AI dost aur bodyguard." |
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
| Ollama online hai lekin model list khaali hai | Model pull nahi hua. `ollama pull llama3.2` chalao, phir page refresh karo |
| Jawab bohat sust hai | Model RAM ke hisaab se bara hai. Chhota model try karo, ya doosri bhaari apps band kar do. 8 GB RAM recommended hai |
| Mic kaam nahi karta | Browser ko microphone ki ijazat do. Chrome/Edge istemal karo, aur page `localhost` se khula ho |
| Awaz ati hai lekin Urdu lehja ajeeb hai | Urdu voice tumhare system ki voices par munhasir hai. Windows Settings mein Urdu voice add karke dobara try karo |
| Port busy wala error | `python aronic.py --port 9000` chala lo |
| Autostart kaam nahi karta | ARONIC folder move to nahi ho gaya? Folder wapis rakho ya `INSTALL-AUTOSTART.bat` dobara chalao. Python aur Ollama install hona bhi zaroori hai |
| Jawab English mein ajata hai | Chhota model kabhi phisal jata hai. Bara model pull karo, ya ARONIC ko yaad dilao: "Roman Urdu mein jawab do" |

---

## Tests

```bash
python test_aronic.py
```

Abhi **12 tests** hain aur sab pass hain. In mein launcher ka asal HTTP serve,
living core, voice, Ollama model picker, memory, chaaro modes, Guardian tools,
quick actions aur Roman Urdu default jawab — sab check hota hai.

---

## Project Structure

```text
aronic/
├── index.html              # ARONIC ka poora interface aur dimagh se rabta
├── aronic.py               # Launcher — local server + browser kholta hai
├── test_aronic.py          # 12 tests
├── START-ARONIC.bat        # Windows: ek click mein Ollama + ARONIC
├── INSTALL-AUTOSTART.bat   # Windows: login par khud jaagne ki setting
├── REMOVE-AUTOSTART.bat    # Windows: autostart band karna
├── docs/
│   └── screenshot.png      # README screenshot
├── LICENSE
└── README.md
```

Koi extra Python package install nahi karna parta — launcher sirf Python ki
standard library istemal karta hai.

---

## Sachi Baat — Limits

Main jhooti baat nahi likhunga, is liye saaf sun lo:

- **Screen awareness abhi nahi hai.** ARONIC tumhari screen nahi dekhta.
  Ye roadmap mein hai.
- **Wake word abhi nahi hai.** Baat shuru karne ke liye button dabana parta hai.
- **Desktop apps nahi khulta.** Browser page sirf websites khol sakta hai.
  Native version mein apps bhi khulenge.
- **Voice browser par hai.** Chrome/Edge mein sab se acha chalta hai.
  Urdu awaz tumhare system ki voices par munhasir hai.
- **Model tumhara, jawab usi ke.** Chhota model chhoti baat karega.
  Bara model lagao ge to ARONIC zyada samajhdar hoga.
- **Guardian tools madad hain, guarantee nahi.** 0 score ka matlab ye nahi ke
  link 100% mehfooz hai — hoshiyar hamesha raho. Aur kisi ke system ko test
  karna ho to sirf apna system, ya likhi hui ijazat ke saath.

---

## Roadmap

- [ ] Screen awareness — tumhari ijazat se screen dekh kar madad
- [ ] Wake word — haath free baat, ek lafz bolo aur ARONIC jaag jaye
- [ ] Punjabi awaz
- [ ] Desktop apps kholna
- [ ] Subah ki briefing — ARONIC khud salaam kare aur din ka plan bataye
- [ ] Native desktop version

Jo cheez roadmap mein hai, wo abhi bani nahi hai. Jab banegi, yahan tick ho
jayegi.

---

## License

MIT — tafseel [LICENSE](LICENSE) file mein hai.

— Malik Ahsan Riaz
