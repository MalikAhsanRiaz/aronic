# ARONIC AI

Mera apna AI character — dost bhi, bodyguard bhi.

Main ek aisa AI banana chahta tha jo sirf chat box na ho. ARONIC screen par zinda
lagta hai, awaz mein baat karta hai, tumhein yaad rakhta hai, aur saath mein
tumhari hifazat bhi karta hai. Aur sab se achi baat: is ka dimagh tumhare apne
PC par chalta hai. Koi monthly fees nahi, data kahin bahar nahi jata.

## Kya kya hai is mein

- **Living core** — black/red sci-fi core jo sunte, sochte aur bolte waqt
  alag andaaz mein harkat karta hai
- **Awaz** — bolo, ARONIC sunega; jawab bhi awaz mein dega (Urdu / English)
- **Roman Urdu jawab** — ARONIC hamesha pehle Roman Urdu mein jawab deta hai,
  chahe tum English mein likho. Technical alfaaz English mein reh sakte hain
- **Asal local dimagh** — Ollama se judta hai, jo model tumne pull kiya hai
  wahi list mein ajata hai. Ollama band ho to demo mode chal jata hai
- **Memory** — "mera naam Malik hai", "mujhe cyber security pasand hai" bolo,
  ARONIC yaad rakh lega. Memory sirf tumhare browser mein rehti hai
- **4 personality modes** — Assistant, Mentor, Friend aur Guardian
- **Guardian tools** — phishing link checker, password strength checker aur
  prompt-injection demo test. Teeno tumhare device par chalte hain
- **Quick actions** — YouTube, GitHub, portfolio, Gmail waghera ek tap par

## Install — Windows

1. Python install karo: https://www.python.org/downloads/
   (install karte waqt **Add Python to PATH** wala box zaroor tick karna)
2. Ollama install karo: https://ollama.com/download
3. Command Prompt kholo aur model pull karo:

   ```
   ollama pull llama3.2
   ```

4. Is folder mein ja kar chalao:

   ```
   python aronic.py
   ```

Browser khud khul jayega. Voice ke liye Chrome ya Edge behtar hai.

## Install — Kali Linux

```
sudo apt update
sudo apt install -y python3
curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.2
python3 aronic.py
```

Agar Ollama pehle se chal raha hai to bas aakhri wali command kaafi hai.

## Istemal

1. `python aronic.py` chalao (Kali par `python3 aronic.py`)
2. Upar right side par dekho — "Ollama online" likha aye to asal model tayyar hai
3. **Talk to ARONIC** dabao aur bolo, ya neeche likh kar bhejo
4. Mode badlo — seekhna hai to Mentor, security check hai to Guardian
5. Koi mashkook link aye to Guardian tools mein pehle check karo, click baad mein

Port badalna ho to: `python aronic.py --port 9000`
Browser khud na khule to: `python aronic.py --no-browser`

## Test

```
python test_aronic.py
```

Abhi 12 tests hain aur sab pass hain. Guardian tools bhi asal misalon par
check kiye hain: asal YouTube link 0/100, nakli "youtube-free-gift" link
90/100 BLOCK.

## Sachi baat — limits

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
- Guardian tools madad hain, guarantee nahi. 0 score ka matlab ye nahi ke
  link 100% mehfooz hai — hoshiyar hamesha raho.

## Roadmap

- Screen awareness (tumhari ijazat se)
- Wake word — haath free baat
- Punjabi awaz
- Desktop apps kholna
- Subah ki briefing — ARONIC khud salaam kare

— Malik Ahsan Riaz
