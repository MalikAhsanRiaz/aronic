# Black & Blood Red Hacker Theme

Poora interface ek hi aggressive hacker command-center theme mein hai —
Dashboard, Chat, Voice, Operator, Communication, Automation, Plugins,
Memory, Security aur Settings sab par. Functionality kuch nahi badli,
display par sirf **Aronic** hai, aur center mein purana living-core
logo bara karke red holographic glow diya gaya hai.

## Palette (90% black / 10% blood red)

| Role | Colour |
| --- | --- |
| Background | `#050505` deep matte black |
| Panels / cards | `#0B0B0B` dark charcoal, black glass |
| Primary accent | `#E00000` blood red |
| Secondary accent | `#FF2020` neon crimson |
| Text | white / muted grey |

Blue, purple, cyan aur green accents hata diye gaye hain. Status
colours bhi red shades mein hain — kamyabi/nakami ka matlab hamesha
label text se saaf hota hai, sirf rang par bharosa nahi. Canvas
living-core ke mood colours bhi sirf red shades hain.

## Style

- Black glassmorphism panels, subtle dark-red glowing borders
- Digital grid + circuit dots background, halki scanning sweep
  (`prefers-reduced-motion` par band)
- Terminal-style monospace headings (`> ` prefix), technical pills
- Bara central living-core logo, red holographic glow
- Buttons: plain white kabhi nahi — primary blood-red gradient,
  secondary matte black + red border, hover par red illumination,
  danger/STOP dark red gradient
- Inputs, switches, dropdowns, sliders, icons — sab usi theme mein
  (`accent-color:#E00000`, custom range thumb)

## Responsive

14-inch laptop (≤1400px), tablet (≤900px) aur mobile (≤520px) par
logo/naam clip nahi hota; feature tiles aur panels pehle wali
adjustment par hi chalte hain.

## Tests

`tests/test_premium_ui.py` mein 4 naye hacker-theme tests:
palette tokens, final theme layer + canvas mood mein ghair-red
accents ki adam-maujoodgi, button/input theme, grid/scan/terminal
+ reduced-motion, bara logo aur responsive breakpoints.
Total: **462 pass** (186 main + 276 core), baseline 452 tha.

## Stylish fix (screenshot regression)
Malik ke screenshots mein sidebar/chat ke safed button, kata hua
Settings tile aur Room Mode mein "ARONI" (C ghayab) tha. Final
stylish layer: har control black/blood-red (!important, dynamic
bhi), color-scheme dark, topbar overflow guard, hero/dock
minmax(0,1fr) grid, 1240px par core upar + 2-column tiles,
Room Mode pura "ARONIC" bolo. 3 naye regression tests:
safed background ki adam-maujoodgi, laptop-width layout guards,
ARONIC spelling.

Sachai: asal look 14-inch Windows laptop par confirm hoga — is
machine par browser render/screenshot mumkin nahi tha.
