"""Agent workstation UI (build 2026-12-24-agent22).

Malik ki tasveer: center cute robot agent, peeche glass workstation
panels asal data ke saath, sides par feature tiles circuit lines se
jude hue, black + blood-red hacker glass. Hifazat wahi: display Aronic,
no white buttons, no clipping, safe DOM, build marker.
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


HTML = read("index.html")
CSS = HTML[HTML.index("<style>"):HTML.index("</style>")]

VIEWS = ["home", "chat", "voice", "vision", "operator", "research",
         "documents", "automate", "plugins", "memory", "guardian",
         "connect", "settings", "system"]


class NewUiTests(unittest.TestCase):
    def test_display_name_is_aronic_only(self):
        self.assertIn("<title>Aronic</title>", HTML)
        self.assertIn('class="brand-name">Aronic<', HTML)
        self.assertNotIn("ARONIC AI</", HTML)
        self.assertNotIn("Aroni bolo", HTML)

    def test_black_red_hacker_design_system(self):
        self.assertIn("--bg:#050505", CSS)
        self.assertIn("--red:#e00000", CSS)
        self.assertIn("--red-deep:#7a0008", CSS)
        self.assertIn("color-scheme:dark", CSS)
        self.assertIn("backdrop-filter:blur(20px)", CSS)

    def test_no_old_ui_remains(self):
        # Purani UI ka koi markup/CSS layer nahi bacha.
        for old in ("holo-hero", "holo-title", "app-tile", "pro-nav-btn",
                    "msg-actions", "BLACK & BLOOD RED HACKER THEME",
                    "RED GLASS CYBERPUNK", "STYLISH FIX",
                    "data-feature=", "data-holo-app", "stylish3",
                    "stylish2"):
            self.assertNotIn(old, HTML, old)

    def test_every_view_defined_once(self):
        for view in VIEWS:
            self.assertEqual(
                len(re.findall(rf'defineView\("{view}"', HTML)), 1, view)

    def test_features_wired_to_real_apis(self):
        for path in ("/api/providers", "/api/beta/vision",
                     "/api/beta/operator", "/api/beta/marketplace",
                     "/api/final/research", "/api/final/documents",
                     "/api/final/workflows", "/api/final/tasks",
                     "/api/final/reminders", "/api/final/memory",
                     "/api/final/diagnostics", "/api/v4/memory",
                     "/api/v4/plugins", "/api/v4/approvals",
                     "/api/v4/stop", "/api/v5/connectors",
                     "/api/v5/projects", "/api/nextgen",
                     "/api/professional", "/api/ultimate-pro",
                     "/api/setup", "/api/stable", "/api/action",
                     "/api/speak", "/api/transcribe",
                     "/api/ollama/chat", "/api/settings-backup"):
            self.assertIn(path, HTML, path)

    def test_safe_dom(self):
        self.assertNotIn("innerHTML", HTML)
        self.assertIn("textContent", HTML)

    def test_no_white_buttons_anywhere(self):
        css = CSS.lower()
        for bad in ("background:#fff", "background: #fff",
                    "background:white", "background: white",
                    "background-color:#fff", "background-color:white",
                    "background:#ffffff"):
            self.assertNotIn(bad, css, bad)
        self.assertIn(".btn.primary{background:linear-gradient", CSS)
        self.assertIn("accent-color:var(--red)", CSS)

    def test_responsive_no_clipping(self):
        self.assertIn("overflow-x:hidden", CSS)
        self.assertIn("minmax(0,1fr)", CSS)
        self.assertIn("@media (max-width:820px)", CSS)
        self.assertIn("@media (max-width:520px)", CSS)
        self.assertIn("prefers-reduced-motion", CSS)

    def test_robot_agent_and_brand_core(self):
        self.assertIn('id="brandCore"', HTML)
        self.assertIn("registerCore", HTML)
        self.assertIn("drawCore", HTML)
        self.assertIn("agent-robot", HTML)

    def test_room_and_live_and_stop(self):
        self.assertIn("Room Mode — “Aronic” bolo", HTML)
        self.assertIn("setLiveMode", HTML)
        self.assertIn('id="stopBtn"', HTML)
        self.assertIn("/api/v4/stop", HTML)

    def test_ack_and_pc_commands_preserved(self):
        self.assertIn("Abhi kar ke deta hon Malik", HTML)
        self.assertIn("function parsePcCommand", HTML)
        self.assertIn("function executePcCommand", HTML)
        self.assertIn("pendingConfirm", HTML)

    def test_gemini_live_and_auto_mode_preserved(self):
        self.assertIn("function startGeminiLive", HTML)
        self.assertIn("BidiGenerateContent", HTML)
        self.assertIn("let autoMode = false", HTML)
        self.assertIn("Auto Mode OFF hai (default)", HTML)

    def test_credit_and_personality(self):
        self.assertIn("Developed by <b>Malik Ahsan</b>", HTML)
        self.assertIn("PERSONALITIES", HTML)


class OriginalUiTests(unittest.TestCase):
    def test_no_magic_or_solar_clutter(self):
        for gone in ('id="magicField"', 'id="cursorGlow"', "initMagicField",
                     "initCursorGlowAndTilt", "solar-wrap", "golden-rays",
                     "orbit-spin", "planet", "#f5c542"):
            self.assertNotIn(gone, HTML, gone)
        self.assertIn("initWaveform", HTML)

    def test_state_driven_core_glow(self):
        for state in ("listening", "thinking", "speaking"):
            self.assertIn(f'body[data-core-state="{state}"]', CSS, state)
        self.assertIn("document.body.dataset.coreState = state", HTML)
        self.assertIn('data-core-state="idle"', HTML)

    def test_original_glass_and_core(self):
        self.assertIn("backdrop-filter:blur(16px) saturate(1.25)", CSS)
        self.assertIn("agent-scene", CSS)
        self.assertIn("agent-robot", HTML)
        self.assertIn("footer-tag", CSS)

    def test_reduced_motion_safe(self):
        self.assertIn("prefers-reduced-motion", CSS)
        self.assertIn("overflow-x:clip", CSS)


class CacheFixTests(unittest.TestCase):
    def test_build_marker_visible(self):
        self.assertIn("buildMarker", HTML)
        self.assertIn("Aronic · build 2026-12-24-agent22", HTML)
        self.assertIn('content="2026-12-24-agent22"', HTML)

    def test_ui_never_cached(self):
        src = read("aronic.py")
        self.assertIn('"/ui-settings.js"', src)
        self.assertIn("no-store, no-cache, must-revalidate", src)
        self.assertIn("X-Aronic-Build", src)

    def test_installer_replaces_old(self):
        self.assertIn("taskkill /IM ARONIC.exe", read("CLEAN-OLD.bat"))
        self.assertIn("taskkill /IM ARONIC.exe", read("INSTALL-APP.bat"))
        self.assertIn("certutil -hashfile", read("INSTALL-APP.bat"))
        self.assertIn("--check-ui", read("BUILD-APP.bat"))
        self.assertIn("EBWebView", read("CLEAN-OLD.bat"))


class BuildMarkerTests(unittest.TestCase):
    def test_build_marker_consistent(self):
        self.assertIn('BUILD_ID = "2026-12-24-agent22"', read("aronic.py"))
        self.assertIn("2026-12-24-agent22", read("BUILD-APP.bat"))
        self.assertIn("aronic.BUILD_ID", read("desktop.py"))
        self.assertIn('const BUILD = "2026-12-24-agent22"', HTML)

    def test_keys_never_in_localstorage(self):
        self.assertIn("migrate_credentials", HTML)
        self.assertIn("get_gemini_keys", HTML)
        self.assertNotIn('localStorage.setItem("aronic-gemini-key"',
                         HTML)


class ButtonsOnlyTests(unittest.TestCase):
    def test_home_is_robot_plus_feature_tiles(self):
        for marker in ("simple-home", "simple-panels", "simple-core",
                       "simple-grid", "pd-robot", "simple-output",
                       "footer-tag"):
            self.assertIn(marker, HTML, marker)
        self.assertIn("Developed by ", HTML)
        self.assertIn('el("b", null, "Malik Ahsan")', HTML)

    def test_feature_tiles_clickable(self):
        self.assertIn('el("button", "simple-card pd-module")', HTML)
        self.assertIn("card.addEventListener", HTML)
        self.assertIn("navigate(id)", HTML)
        self.assertIn("simple-grid", HTML)
        self.assertIn("simple-card.active", HTML)

    def test_responsive_and_reduced_motion(self):
        self.assertIn("@media (max-width:820px)", CSS)
        self.assertIn("@media (max-width:620px)", CSS)
        self.assertIn("prefers-reduced-motion", CSS)
        self.assertIn("overflow-x:clip", CSS)


if __name__ == "__main__":
    unittest.main()


class AgentWorkstationTests(unittest.TestCase):
    def test_central_robot_agent_same_as_image(self):
        for marker in ("upg-orb", "drawUpgOrb", "upg-orb-name",
                       "Aronic living core", "#ff303b"):
            self.assertIn(marker, HTML, marker)

    def test_features_scattered_both_sides_circuit_lines(self):
        for marker in ("simple-panels", "simple-core",
                       "simple-grid", "simple-output"):
            self.assertIn(marker, HTML, marker)
        for title in ("Chat", "Voice", "Vision", "Operator", "Research",
                      "Documents", "Automation", "Plugins", "Memory",
                      "Guardian", "Connect", "System"):
            self.assertIn('"' + title + '"', HTML, title)

    def test_backdrop_panels_real_data(self):
        for marker in ("Communication", "Tasks", "Agent Status",
                       "agentComm", "agentTasks", "agentStatus",
                       'api("/api/v5/status"',
                       'api("/api/final/tasks"', 'api("/api/nextgen"'):
            self.assertIn(marker, HTML, marker)

    def test_black_red_glass_and_no_white_buttons(self):
        for marker in ("--bg:#050505", "--red:#e00000",
                       "backdrop-filter:blur(20px)",
                       "rgba(255,35,55,.38)"):
            self.assertIn(marker, HTML, marker)
        self.assertNotIn("background:#fff", CSS.lower())
        self.assertNotIn("background:white", CSS.lower())

    def test_responsive_professionally_arranged(self):
        for marker in ("@media (max-width:1380px)",
                       "@media (max-width:1080px)",
                       "@media (max-width:620px)",
                       "overflow-x:clip", "minmax(0,1fr)",
                       "prefers-reduced-motion"):
            self.assertIn(marker, CSS, marker)

    def test_display_and_credit_and_safe_dom(self):
        self.assertIn('createTextNode("ARONIC")', HTML)
        self.assertIn("Developed by ", HTML)
        self.assertIn('el("b", null, "Malik Ahsan")', HTML)
        self.assertNotIn("innerHTML", HTML)


class Agent2WorkstationCopyTests(unittest.TestCase):
    """Malik correction: image copy, purani left sidebar nahi,
    theme tasveer ka, colour black + blood-red hacker."""

    def test_no_old_left_sidebar(self):
        for gone in ('class="rail"', 'id="rail"', 'id="nav"',
                     'id="menuBtn"', 'id="scrim"', ".rail{",
                     'class="nav-item"', "38bdf8", "7dd3fc", "04101f"):
            self.assertNotIn(gone, HTML, gone)
        for marker in ('id="viewJump"', 'id="homeBtn"', 'id="stopBtn"',
                       'class="foot-bar"', "build 2026-12-24-agent22"):
            self.assertIn(marker, HTML, marker)

    def test_dashboard_copy_search_nav_monitors_platform(self):
        for marker in ("simple-home", "simple-topbar", "simple-panels",
                       "pd-robot", "simple-grid", "simple-output",
                       "Communication", "Tasks", "Agent Status"):
            self.assertIn(marker, HTML, marker)

    def test_no_iso_3d_deck(self):
        for gone in ("iso-", "conduit", "pedestal", "rotateX(2deg)"):
            self.assertNotIn(gone, HTML, gone)

    def test_black_blood_red_hacker_palette(self):
        for marker in ("--bg:#050505", "--red:#e00000",
                       "--red-bright:#ff2020", "--red-deep:#7a0008",
                       "rgba(255,35,55,.38)"):
            self.assertIn(marker, CSS, marker)
        self.assertNotIn("background:#fff", CSS.lower())
        self.assertNotIn("background:white", CSS.lower())


class Agent3ViewportTests(unittest.TestCase):
    """Malik screenshot: robot pehli screen par, box compact neeche,
    4+4 tiles nerve lines se robot se jude."""

    def test_robot_layout_before_dashboard(self):
        for marker in ("simple-grid", "simple-ring", "simple-output",
                       '["chat","💬","Chat","Dialogue engine"]', '["system","⚙️","System","Settings & UI"]',
                       '["documents","📄","Documents","Files & docs"]',
                       "Developed by", "Malik Ahsan"):
            self.assertIn(marker, HTML, marker)
        self.assertNotIn("UPTIME</small>", HTML)
        self.assertNotIn("fonts.googleapis", HTML)


class Agent6VoiceRestoreTests(unittest.TestCase):
    """Malik: Dec22 Ultimate awaz theek thi — wahi queue pipeline."""

    def test_dec22_queue_pipeline_restored(self):
        for marker in ("enqueueSpeech", "waitSpeechQueue",
                       "speechQueueWaiters", "prepareTtsText",
                       "ttsAudioCache", "prefetchSpeech",
                       "finishSpeaking", "speakSeq",
                       "opts.priority", "stopPcmPlayback",
                       "pcmNextTime", "base64 === lastPcmChunk"):
            self.assertIn(marker, HTML, marker)
        # speak() pehli awaz kaatta nahi, line mein lagta hai
        self.assertIn("enqueueSpeech(text, opts)", HTML)
        self.assertNotIn("speakGen", HTML)

    def test_no_double_full_answer_speech(self):
        self.assertNotIn("speak(answer)", HTML)
        for marker in ("flushSpeechRemainder(answer)",
                       "spokenUpTo = base + end"):
            self.assertIn(marker, HTML, marker)

    def test_live_waits_for_voice_and_echo_guards(self):
        self.assertIn("await waitSpeechQueue();   // awaz poori",
                      HTML)
        self.assertIn("let ended = false", HTML)
        self.assertIn("apni awaz mic na sune", HTML)
        self.assertGreaterEqual(HTML.count("echoCancellation: true"), 3)


class Agent7ActiveButtonTests(unittest.TestCase):
    """Malik: jo button active ho, pata chalay — transparent nahi."""

    def test_active_states_solid_red(self):
        for marker in (".pd-module.active", ".mode.active",
                       'button[aria-pressed="true"]',
                       '[role="tab"][aria-selected="true"]',
                       ".mic-btn.listening",
                       "linear-gradient(150deg,#ff2020,#c40000",
                       "border:2px solid #ff8a8a",
                       'content:"\u2713"'):
            self.assertIn(marker, HTML, marker)

    def test_navigate_marks_active_view(self):
        for marker in ('querySelectorAll("[data-view]")',
                       'b.setAttribute("aria-current", "page")',
                       "card.dataset.view = id",
                       'data-view="home"', 'data-view="settings"'):
            self.assertIn(marker, HTML, marker)

    def test_toggles_mark_pressed(self):
        for marker in ("function markToggle", 'markToggle("liveModeBtn", on)',
                       'markToggle("roomModeBtn", on)',
                       'markToggle("autoModeBtn", autoMode)',
                       'markToggle("geminiLiveBtn", true)'):
            self.assertIn(marker, HTML, marker)

class UpgradedZipUiTests(unittest.TestCase):
    def test_upgraded_orb_shell(self):
        for token in ("upg-orb", "drawUpgOrb", "Aronic living core",
                      "grid-template-areas", "simple-panels", "simple-grid"):
            self.assertIn(token, HTML)
