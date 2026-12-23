import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
def read(name):
    return (ROOT / name).read_text(encoding="utf-8")
HTML = read("index.html")

FEATURES = {
    "voice": "voicePanel",
    "chat": "chatPanel",
    "vision": "betaPanel",
    "operator": "operatorPanel",
    "research": "researchPanel",
    "documents": "documentsPanel",
    "workflows": "workflowsPanel",
    "marketplace": "marketplacePanel",
    "memory": "memoryPanel",
    "guardian": "guardianPanel",
    "communication": "v5Panel",
    "settings": "settingsPanel",
}


class PremiumUiTests(unittest.TestCase):
    def test_display_name_is_aronic_only(self):
        # Display par sirf Aronic, sath AI nahi.
        self.assertIn('class="logo" aria-label="Aronic">Aron<span>ic</span>', HTML)
        self.assertIn('class="holo-title">Aron<span>ic</span>', HTML)
        self.assertIn("<title>Aronic", HTML)
        self.assertNotIn('class="logo">ARONI ', HTML)
        self.assertNotIn("ARONIC <span>AI</span>", HTML)

    def test_red_black_theme_and_previous_logo(self):
        # Theme black/blood-red, neela/cyan nahi; center mein purana
        # living-core logo hai, robot nahi.
        self.assertIn("--holo:#E00000", HTML)
        self.assertIn("--bg:#050505", HTML)
        self.assertIn("--card:#0B0B0B", HTML)
        self.assertIn("--accent-2:#FF2020", HTML)
        for blue in ("#38bdf8", "#22d3ee", "56,189,248", "34,211,238"):
            self.assertNotIn(blue, HTML)
        hero = HTML[HTML.index('class="holo-hero"'):]
        hero = hero[:hero.index('id="chatPanel"')]
        self.assertIn('class="hero-core"', hero)
        self.assertIn('<canvas id="core"', hero)
        self.assertNotIn("robot", hero)
        self.assertEqual(HTML.count('<canvas id="core"'), 1)

    def test_tiles_are_real_features_with_real_targets(self):
        for feature, target in FEATURES.items():
            self.assertIn(
                f'data-feature="{feature}" data-target="{target}"', HTML)
            # Har target asal panel/heading hai, decorative nahi.
            self.assertIn(f'id="{target}"', HTML)
        self.assertIn("/api/v5/status", HTML)
        self.assertIn("/api/providers", HTML)
        self.assertIn("/api/beta/operator", HTML)
        self.assertIn("/api/beta/marketplace", HTML)

    def test_no_decorative_app_tiles_in_hero(self):
        hero = HTML[HTML.index('class="holo-hero"'):]
        hero = hero[:hero.index('id="chatPanel"')]
        self.assertNotIn("data-holo-app", hero)
        for app in ("Discord", "iMessage", "Slack", "WhatsApp",
                    "Google Meet"):
            self.assertNotIn(f"<b>{app}</b>", hero)
        self.assertNotIn("holo-bars", hero)

    def test_every_feature_tile_target_exists_once(self):
        for target in FEATURES.values():
            self.assertEqual(
                len(re.findall(rf'id="{target}"', HTML)), 1, target)

    def test_safe_dom(self):
        self.assertNotIn("innerHTML", HTML)

    def _hacker_layer(self):
        marker = "BLACK & BLOOD RED HACKER THEME"
        self.assertIn(marker, HTML)
        return HTML[HTML.index(marker):HTML.index("</style>")]

    def test_hacker_theme_no_other_accent_colors(self):
        # Final theme layer mein blue/purple/cyan/green accent nahi;
        # status bhi red shades, matlab label se saaf.
        layer = self._hacker_layer().lower()
        for bad in ("#2ee6a8", "#3ecf8e", "46,230,168", "62,207,142",
                    "#38bdf8", "#22d3ee", "60,140,255", "150,90,255",
                    "#ffb020", "#ffd166", "blue", "purple", "cyan",
                    "teal", "violet", "green"):
            self.assertNotIn(bad, layer, bad)
        # Canvas mood rang bhi sirf red shades.
        mood = HTML[HTML.index("MOOD_COLORS"):][:220]
        for bad in ("60,140,255", "150,90,255", "255,190,40",
                    "46,230,168"):
            self.assertNotIn(bad, mood, bad)
        self.assertIn('calm:"224,0,0"', mood)

    def test_hacker_buttons_and_inputs(self):
        # Plain white button nahi: primary blood gradient,
        # secondary matte black + red border; inputs/switch/slider
        # bhi usi theme mein.
        layer = self._hacker_layer()
        self.assertIn("linear-gradient(135deg,#FF2020,#E00000", layer)
        self.assertIn("button,.btn,.mode", layer)
        self.assertIn("background:#0B0B0B", layer)
        self.assertNotIn("background:#fff", layer)
        self.assertNotIn("background:white", layer.lower())
        self.assertIn("accent-color:#E00000", layer)
        self.assertIn("input[type=range]::-webkit-slider-thumb", layer)
        self.assertIn("select option{background:#0B0B0B", layer)
        for feat in FEATURES:
            self.assertIn(f".feat-{feat}{{", layer, feat)

    def test_hacker_grid_scan_and_terminal(self):
        layer = self._hacker_layer()
        self.assertIn("body::before", layer)   # digital grid/circuit
        self.assertIn("body::after", layer)    # scanning sweep
        self.assertIn("@keyframes hackerScan", layer)
        self.assertIn('content:"> "', layer)   # terminal headings
        self.assertIn("prefers-reduced-motion:reduce", layer)
        self.assertIn("pointer-events:none", layer)

    def test_hacker_logo_larger_and_responsive(self):
        layer = self._hacker_layer()
        # Central purana logo bara + red holographic glow.
        self.assertIn(".hero-core{width:min(34vw,340px)", layer)
        self.assertIn("drop-shadow(0 0 34px rgba(224,0,0,.45))", layer)
        self.assertIn(".brand-mark{\n  width:54px;height:54px", layer)
        # Chhoti screen par bhi naam/logo clip nahi hota.
        self.assertIn("@media(max-width:520px)", layer)
        self.assertIn("@media(max-width:900px)", layer)
        self.assertIn("@media(max-width:1400px)", layer)

    def _stylish_layer(self):
        marker = "STYLISH FIX: no white controls, no clipped tiles"
        self.assertIn(marker, HTML)
        return HTML[HTML.index(marker):HTML.index("</style>")]

    def test_no_white_button_or_input_backgrounds_anywhere(self):
        # Screenshot regression: sidebar/chat button aur search input
        # safed thay. Poori CSS mein safed background nahi, aur final
        # layer har control (dynamic bhi) ko black/red force karta hai.
        css = HTML[HTML.index("<style>"):HTML.index("</style>")].lower()
        for bad in ("background:#fff", "background: #fff",
                    "background:white", "background: white",
                    "background-color:#fff", "background-color:white",
                    "background:#ffffff"):
            self.assertNotIn(bad, css, bad)
        layer = self._stylish_layer()
        self.assertIn("color-scheme:dark", layer)
        for sel in ("button,input,select,textarea,summary",
                    ".pro-nav-btn", ".msg-actions button",
                    "input[type=search]"):
            self.assertIn(sel, layer, sel)
        self.assertIn("#0B0B0B!important", layer)
        self.assertIn("select option{background:#0B0B0B!important", layer)
        self.assertIn("-webkit-appearance:none", layer)

    def test_tiles_never_clipped_at_laptop_width(self):
        # Screenshot regression: Settings tile right se kata tha.
        layer = self._stylish_layer()
        self.assertIn("overflow-x:clip", layer)
        self.assertIn("@media(max-width:1500px){.topbar-meta{display:none}}",
                      layer)
        self.assertIn(
            "grid-template-columns:minmax(0,1fr) minmax(220px,300px) "
            "minmax(0,1fr)", layer)
        self.assertIn(
            ".holo-dock,.holo-status{\n  display:grid;"
            "grid-template-columns:repeat(4,minmax(0,1fr))", layer)
        self.assertIn("@media(max-width:1400px)", layer)
        self.assertIn("@media(max-width:1240px)", layer)
        self.assertIn(".app-tile>span:last-child{min-width:0", layer)
        self.assertIn(".pro-nav-btn{\n  width:100%!important", layer)
        self.assertIn(".msg-actions button{", layer)

    def test_room_mode_says_aronic_full(self):
        # Screenshot regression: ROOM MODE — "ARONI" BOLO (C ghayab).
        self.assertIn("Room mode — “Aronic” bolo", HTML)
        self.assertNotIn("“Aroni” bolo", HTML)
        self.assertNotIn("bas Aroni bolo", HTML)
        self.assertNotIn("“Aroni Stop”", HTML)
        self.assertIn("“Aronic Stop”", HTML)


if __name__ == "__main__":
    unittest.main()


class CacheFixTests(unittest.TestCase):
    def test_build_marker_visible(self):
        html = read("index.html")
        self.assertIn("build-marker", html)
        self.assertIn("2026-12-23-stylish2", html)
        self.assertIn("#0B0809", html); self.assertIn("#14090C", html)
        self.assertIn("rgba(255,35,55,.30)", html)
    def test_ui_never_cached(self):
        src = read("aronic.py")
        self.assertIn('clean_path in ("/", "/index.html")', src)
        self.assertIn("no-store, no-cache, must-revalidate", src)
        self.assertIn("X-Aronic-Build", src)
    def test_installer_replaces_old(self):
        self.assertIn("taskkill /IM ARONIC.exe", read("CLEAN-OLD.bat"))
        self.assertIn("taskkill /IM ARONIC.exe", read("INSTALL-APP.bat"))
        self.assertIn("certutil -hashfile", read("INSTALL-APP.bat"))
        self.assertIn("--check-ui", read("BUILD-APP.bat"))
        self.assertIn("EBWebView", read("CLEAN-OLD.bat"))
