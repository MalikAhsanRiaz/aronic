#!/usr/bin/env python3
"""Tests for ARONIC AI v1. Run: python test_aronic.py"""

import io
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import wave
from unittest import mock

import aronic

HERE = os.path.dirname(os.path.abspath(__file__))


def read_index():
    with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
        return f.read()


class LauncherTests(unittest.TestCase):
    def test_find_free_port(self):
        port = aronic.find_free_port(18765)
        self.assertGreaterEqual(port, 18765)

    def test_server_serves_index(self):
        server = aronic.make_server(0)  # port 0 = any free port
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(
                "http://127.0.0.1:%d/" % port, timeout=5
            ) as res:
                body = res.read().decode("utf-8")
            self.assertIn("ARONIC", body)
        finally:
            server.shutdown()
            server.server_close()


class NeuralVoiceTests(unittest.TestCase):
    """POST /api/speak — human-like Asad/Uzma voices via edge-tts."""

    def setUp(self):
        self.server = aronic.make_server(0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self._real_synthesize = aronic.synthesize

    def tearDown(self):
        aronic.synthesize = self._real_synthesize
        self.server.shutdown()
        self.server.server_close()

    def post_speak(self, payload):
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/speak" % self.port,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as res:
                return res.status, res.headers.get_content_type(), res.read()
        except urllib.error.HTTPError as err:
            return err.code, err.headers.get_content_type(), err.read()

    def test_voice_catalogue(self):
        self.assertIn("ur-PK-AsadNeural", aronic.NEURAL_VOICES)
        self.assertIn("ur-PK-UzmaNeural", aronic.NEURAL_VOICES)
        self.assertEqual(aronic.DEFAULT_VOICE, "ur-PK-AsadNeural")

    def test_speak_returns_mp3(self):
        aronic.synthesize = lambda text, voice: b"ID3-fake-mp3-" + voice.encode()
        status, ctype, body = self.post_speak(
            {"text": "Assalam o alaikum", "voice": "ur-PK-UzmaNeural"})
        self.assertEqual(status, 200)
        self.assertEqual(ctype, "audio/mpeg")
        self.assertIn(b"ur-PK-UzmaNeural", body)

    def test_speak_501_without_edge_tts(self):
        def missing(text, voice):
            raise ImportError("No module named edge_tts")
        aronic.synthesize = missing
        status, ctype, body = self.post_speak({"text": "salaam"})
        self.assertEqual(status, 501)
        self.assertIn("edge-tts", body.decode("utf-8"))

    def test_speak_rejects_unknown_voice_and_empty_text(self):
        status, _, _ = self.post_speak(
            {"text": "salaam", "voice": "en-US-SomeoneElse"})
        self.assertEqual(status, 400)
        status, _, _ = self.post_speak({"text": "   "})
        self.assertEqual(status, 400)

    def test_voice_picker_in_page(self):
        html = read_index()
        self.assertIn('id="voicePicker"', html)
        self.assertIn('<option value="ur-PK-AsadNeural" selected>', html)
        self.assertIn('<option value="ur-PK-UzmaNeural">', html)
        self.assertIn('<option value="browser">', html)
        self.assertIn('fetchWithTimeout("/api/speak"', html)
        self.assertIn("browserSpeak", html)  # offline fallback stays


class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = read_index()

    def test_living_core_canvas(self):
        self.assertIn('<canvas id="core"', self.html)
        for state in ("idle", "listening", "thinking", "speaking"):
            self.assertIn(state, self.html)

    def test_voice_in_and_out(self):
        self.assertIn("SpeechRecognition", self.html)
        self.assertIn("speechSynthesis", self.html)
        self.assertIn("ur-PK", self.html)

    def test_ollama_with_demo_fallback(self):
        self.assertIn("http://localhost:11434", self.html)
        self.assertIn("/api/tags", self.html)
        self.assertIn("/api/chat", self.html)
        self.assertIn("demoReply", self.html)

    def test_memory_localstorage(self):
        self.assertIn("aronic-memory-v1", self.html)
        self.assertIn("learnFrom", self.html)
        self.assertIn("clearMemory", self.html)

    def test_personality_modes(self):
        for mode in ("Assistant", "Mentor", "Friend", "Guardian"):
            self.assertIn('data-mode="%s"' % mode, self.html)

    def test_guardian_tools(self):
        for marker in ("checkPhishing", "passwordStrength", "checkInjection"):
            self.assertIn(marker, self.html)

    def test_quick_actions(self):
        # Links waisay hi chalte hain, lekin interface par brand naam
        # nahi — sirf saaf action lafz (Video/Code/Profile/...).
        self.assertIn("https://github.com/MalikAhsanRiaz", self.html)
        self.assertIn('data-quick="video"', self.html)
        body = self.html.split("<script>")[0]
        for label in (">▶ Video<", "Code<", ">★ Profile<",
                      ">⌕ Search<", ">✉ Mail<", ">▣ Kaam<",
                      ">Live Awaz: ON<", ">Keys<", ">Cloud<"):
            self.assertIn(label, body)
        for brand in (">YouTube<", ">GitHub<", ">Portfolio<",
                      ">Google<", ">Gmail<", ">Fiverr<",
                      "Gemini Live:", "Gemini keys", ">Gemini<"):
            self.assertNotIn(brand, body)

    def test_no_fake_roadmap_claims(self):
        # Roadmap/help text README mein hai, interface par nahi.
        with open(os.path.join(HERE, "README.md"), encoding="utf-8") as f:
            self.assertIn("roadmap", f.read().lower())

    def test_clean_interface_no_extra_text(self):
        # Sirf buttons/controls + zaroori labels; wazahat README mein.
        body = self.html.split("<script>")[0]
        for gone in ("Clear, practical help", "AI dost + bodyguard",
                     "Roman Urdu mein bolo ya likho",
                     "These checks run on your device",
                     "Door se saaf sunne ke liye",
                     "Tell ARONIC things like",
                     "pc-examples", 'class="eyebrow"',
                     "Voice input works best"):
            self.assertNotIn(gone, body)
        for marker in ('<details class="settings">', ">Settings<",
                       'id="micBtn"', ">Bolo<", 'id="autoModeToggle"',
                       'id="roomModeToggle"', 'id="checkLink"'):
            self.assertIn(marker, body)

    def test_roman_urdu_default_replies(self):
        # Rule defined once and applied to all 4 personality prompts.
        self.assertIn("Always reply in simple Roman Urdu by default", self.html)
        self.assertGreaterEqual(self.html.count("ROMAN_URDU_RULE +"), 4)
        # Demo/offline intents answer common Roman Urdu phrases.
        for phrase in ("kaisay ho", "kya kar sakte", "allah hafiz",
                       "kitne baje", "joke", "madad"):
            self.assertIn(phrase, self.html)
        # Urdu voice is the default selection for TTS.
        self.assertIn('<option value="ur-PK" selected>', self.html)

    def test_vip_professional_layout(self):
        # Top header bar with logo, status and current mode.
        self.assertIn('class="topbar"', self.html)
        self.assertIn('id="headerMode"', self.html)
        # Three-column shell: sidebar | center stage | right panel.
        for marker in ('class="app-shell"', 'class="sidebar"',
                       'class="stage"', 'class="right-panel"'):
            self.assertIn(marker, self.html)
        # Responsive collapse to a single column on mobile.
        self.assertIn("@media(max-width:820px)", self.html)
        self.assertIn("backdrop-filter", self.html)  # glassmorphism

    def test_room_mode_toggle_and_guidance(self):
        # Roman Urdu toggle, live status, header indicator, mic guidance.
        for marker in ('id="roomModeToggle"', 'id="roomStatus"',
                       'id="roomPill"', "Room mode: OFF"):
            self.assertIn(marker, self.html)

    def test_room_mode_continuous_listening(self):
        # Musalsal sunna, interim wake word, auto-restart.
        for marker in ("rec.continuous = true", "rec.interimResults = true",
                       "rec.maxAlternatives = 3", "scheduleRoomRestart",
                       "startRoomListening"):
            self.assertIn(marker, self.html)

    def test_wake_word_variants_and_ignore(self):
        for marker in ("parseWakeCommand", '"aronic"', '"aronik"',
                       "ارونک", "awaitingCommandUntil",
                       "baaki baat ignore hai"):
            self.assertIn(marker, self.html)

    def test_room_mode_echo_pause_and_resume(self):
        # Bolte waqt sunna band, jawab ke baad khud resume; pasand yaad rahe.
        for marker in ("pauseRoomListening()", "resumeRoomListening()",
                       "aronic-room-mode", "echoCancellation"):
            self.assertIn(marker, self.html)

    def test_script_block_present(self):
        scripts = re.findall(r"<script>(.*?)</script>", self.html, re.S)
        self.assertEqual(len(scripts), 1)
        self.assertGreater(len(scripts[0]), 5000)


class DesktopAppTests(unittest.TestCase):
    """Desktop app — native window, exe build aur install scripts."""

    def read_file(self, name):
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            return f.read()

    def test_desktop_import_guard(self):
        # pywebview na bhi ho to import crash nahi karta, main()
        # saaf message de kar 1 wapis karta hai.
        import desktop
        self.assertEqual(desktop.WINDOW_TITLE, "ARONIC AI")
        self.assertEqual((desktop.WINDOW_WIDTH, desktop.WINDOW_HEIGHT),
                         (1280, 800))
        if desktop.webview is None:
            self.assertEqual(desktop.main(), 1)

    def test_desktop_starts_local_server(self):
        import desktop
        server, url = desktop.start_server()
        try:
            with urllib.request.urlopen(url, timeout=5) as res:
                self.assertIn("ARONIC", res.read().decode("utf-8"))
        finally:
            server.shutdown()
            server.server_close()

    def test_desktop_settings_survive_restart(self):
        # pywebview ka default private mode localStorage har band
        # honay par saaf kar deta hai — Gemini keys/memory/settings
        # bachanay ke liye private_mode=False + apna storage folder.
        import desktop
        src = self.read_file("desktop.py")
        self.assertIn("private_mode=False", src)
        self.assertIn("storage_path=storage_path()", src)
        path = desktop.storage_path()
        self.assertTrue(os.path.isdir(path))
        self.assertTrue(path.endswith("webview"))
        clean = self.read_file("CLEAN-OLD.bat")
        self.assertIn('cd /d "%~dp0"', clean)
        # Settings folder (%APPDATA%\ARONIC AI\webview) ko haath nahi
        # lagna chahiye; sirf puranay shortcuts/exe saaf hon
        self.assertNotIn("ARONIC AI\\webview", clean)
        self.assertNotIn('rmdir /s /q "%APPDATA%', clean)
        self.assertIn("Startup\\ARONIC AI.lnk", clean)
        self.assertIn("Programs\\ARONIC AI.lnk", clean)

    def test_build_and_install_scripts(self):
        build = self.read_file("BUILD-APP.bat")
        for marker in ('pip install -U pywebview pyinstaller edge-tts faster-whisper "av>=12" qrcode pyautogui psutil',
                       "PyInstaller --onefile --windowed --name ARONIC",
                       '--add-data "index.html;."', "dist\\ARONIC.exe"):
            self.assertIn(marker, build)
        install = self.read_file("INSTALL-APP.bat")
        for marker in ("dist\\ARONIC.exe", "Desktop\\ARONIC.exe",
                       "Start Menu\\Programs\\ARONIC AI.lnk",
                       "Programs\\Startup\\ARONIC AI.lnk"):
            self.assertIn(marker, install)

    def test_requirements_has_pywebview(self):
        self.assertIn("pywebview", self.read_file("requirements.txt"))

class FastStreamingTests(unittest.TestCase):
    """Streaming, fast mode, Gemini Charon aur speed indicator."""

    @classmethod
    def setUpClass(cls):
        cls.html = read_index()

    def test_streaming_chat(self):
        for marker in ("stream:true", "getReader()", "askOllamaStream",
                       "TextDecoder"):
            self.assertIn(marker, self.html)

    def test_sentence_queue_tts(self):
        for marker in ("extractSentences", "enqueueSpeech",
                       "processSpeechQueue", "waitSpeechQueue",
                       "pehla mukammal jumla foran"):
            self.assertIn(marker, self.html)

    def test_fast_mode_toggle_and_models(self):
        for marker in ('id="fastToggle"', "llama3.2:1b", "qwen2.5:1.5b",
                       "tez model lagao", "num_predict:180",
                       "aronic-fast", "FAST MODE"):
            self.assertIn(marker, self.html)

    def test_gemini_charon_voice(self):
        for marker in ("gemini-charon", "Charon",
                       "gemini-2.5-flash-preview-tts",
                       "generativelanguage.googleapis.com",
                       "responseModalities", "prebuiltVoiceConfig",
                       "pcmToWavBlob"):
            self.assertIn(marker, self.html)

    def test_gemini_key_local_only(self):
        for marker in ('id="geminiKey"', 'id="saveGeminiKey"',
                       "aronic-gemini-key", "aistudio.google.com/apikey",
                       "x-goog-api-key"):
            self.assertIn(marker, self.html)
        # Key URL query mein kabhi nahi jani chahiye (log ho sakti hai)
        self.assertNotIn("generateContent?key=", self.html)

    def test_gemini_fallback_to_asad(self):
        self.assertIn('makeSpeechBlob("ur-PK-AsadNeural", clean)',
                      self.html)

    def test_speed_indicator(self):
        for marker in ('id="speedPill"', 'id="speedValue"',
                       "firstTokenMs", "pehla lafz"):
            self.assertIn(marker, self.html)


class WhisperHearingTests(unittest.TestCase):
    """POST /api/transcribe — local Whisper sunna, fallback ke saath."""

    def setUp(self):
        self.server = aronic.make_server(0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self._real = aronic.transcribe_audio

    def tearDown(self):
        aronic.transcribe_audio = self._real
        self.server.shutdown(); self.server.server_close()

    def post_audio(self, data=b"fake-webm", ctype="audio/webm"):
        req = urllib.request.Request(
            "http://127.0.0.1:%d/api/transcribe" % self.port,
            data=data, headers={"Content-Type": ctype}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=5) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read())

    def test_transcribe_returns_text(self):
        aronic.transcribe_audio = lambda data, suffix=".webm", model=None: "youtube chalao"
        status, body = self.post_audio()
        self.assertEqual(status, 200)
        self.assertEqual(body["text"], "youtube chalao")

    def test_transcribe_501_without_whisper(self):
        def missing(data, suffix=".webm", model=None):
            raise ImportError("No module named faster_whisper")
        aronic.transcribe_audio = missing
        status, body = self.post_audio()
        self.assertEqual(status, 501)
        self.assertIn("faster-whisper", body["hint"])

    def test_whisper_ui_and_fallback(self):
        html = read_index()
        for marker in ("MediaRecorder", "/api/transcribe",
                       "startWhisperListening", "startBrowserListening",
                       "whisper-missing", "hearingStatus",
                       "Behtar sunne wala hissa install nahi hai"):
            self.assertIn(marker, html)


class FakeWindow:
    def __init__(self, title, left=0, top=0, width=1600, height=900):
        self.title = title
        self.isMinimized = True
        self.isActive = False
        self.maximized = False
        self.left, self.top = left, top
        self.width, self.height = width, height
    def restore(self):
        self.isMinimized = False
    def activate(self):
        self.isActive = True
    def maximize(self):
        self.maximized = True
    def minimize(self):
        self.isMinimized = True
    def close(self):
        self.closed = True


class FakeGui:
    """Nakli mouse/keyboard — asal khano jaisa bartao.

    Click se khana badalta hai, type usi khane mein jata hai,
    Ctrl+A/C/V clipboard se chalta hai — taake focus verify wala
    flow sach mein test ho, sirf marker na dekhe jayen.
    """
    def __init__(self, windows=None):
        self.clicks, self.typed, self.pressed, self.hotkeys = [], [], [], []
        self.fields = {}
        self.focus = "main"
        self.selected = False
        self.clipboard = ""
        self.windows = windows if windows is not None else [
            FakeWindow("ARONIC AI"), FakeWindow("WhatsApp"),
            FakeWindow("Google Chrome"), FakeWindow("Settings")]
        self.screenshots = []
    def size(self):
        return (1600, 900)
    def getAllWindows(self):
        return list(self.windows)
    def get_clipboard(self):
        return self.clipboard
    def set_clipboard(self, text):
        self.clipboard = text
        return True
    def screenshot(self, path=None):
        self.screenshots.append(path)
        return None
    def moveTo(self, x, y, duration=0):
        self.moves = getattr(self, "moves", [])
        self.moves.append((x, y, duration))
    def click(self, x, y):
        self.clicks.append((x, y))
        if y < 210:
            self.focus = "search"
        elif y > 740:
            self.focus = "message"
        else:
            self.focus = "main"
        self.selected = False
    def typewrite(self, text, interval=0):
        self.typed.append(text)
        if self.selected:
            self.fields[self.focus] = text
            self.selected = False
        else:
            self.fields[self.focus] = \
                self.fields.get(self.focus, "") + text
    def press(self, key):
        self.pressed.append(key)
        if key == "backspace":
            if self.selected:
                self.fields[self.focus] = ""
                self.selected = False
            else:
                self.fields[self.focus] = \
                    self.fields.get(self.focus, "")[:-1]
        elif key == "end":
            self.selected = False
        elif key == "enter" and self.focus == "message":
            self.sent = getattr(self, "sent", [])
            self.sent.append(self.fields.get("message", ""))
            self.fields["message"] = ""
    def scroll(self, amount):
        self.scrolled = getattr(self, "scrolled", [])
        self.scrolled.append(amount)
    def getActiveWindow(self):
        for w in self.windows:
            if getattr(w, "isActive", False):
                return w
        return self.windows[-1] if self.windows else None
    def hotkey(self, *keys):
        self.hotkeys.append(keys)
        if keys == ("ctrl", "a"):
            self.selected = True
        elif keys == ("ctrl", "c"):
            if self.selected:
                self.clipboard = self.fields.get(self.focus, "")
        elif keys == ("ctrl", "v"):
            self.typewrite(self.clipboard)
        elif keys == ("ctrl", "l"):
            self.focus = "address"
            self.selected = True
        elif keys in (("ctrl", "f"), ("ctrl", "k"), ("ctrl", "n"),
                      ("ctrl", "e")):
            self.focus = "search"
            self.selected = False


class PcControlTests(unittest.TestCase):
    """Whitelist PC actions — is se bahir kuch nahi chalta."""

    def test_youtube_play_first_video(self):
        opened = []
        r = aronic.perform_action(
            "youtube_search", {"query": "atif aslam gana", "play": True},
            opener=opened.append,
            youtube_fetcher=lambda u: '"videoId":"dQw4w9WgXcQ"')
        self.assertTrue(r["ok"])
        self.assertEqual(opened, ["https://www.youtube.com/watch?"
                                  "v=dQw4w9WgXcQ&autoplay=1"])

    def test_youtube_fallback_search_page(self):
        opened = []
        r = aronic.perform_action(
            "youtube_search", {"query": "lofi beats"},
            opener=opened.append,
            youtube_fetcher=lambda u: (_ for _ in ()).throw(OSError()))
        self.assertIn("results?search_query=lofi+beats", opened[0])
        self.assertIn("video chala di", r["message"])

    def test_whatsapp_message_visual_desktop_never_autosend(self):
        # Desktop app khule, naam search type ho, message saamne type
        # ho — lekin Send khud kabhi na dabay (Auto off hai)
        launched, gui = [], FakeGui()
        r = aronic.perform_action(
            "whatsapp_message",
            {"contact": "Ali", "message": "main aa raha hoon"},
            launcher=lambda name: launched.append(name) or {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertEqual(launched, ["whatsapp"])
        self.assertTrue(r["needs_confirm"])
        self.assertIn("Ali", gui.typed)               # naam search
        self.assertIn("main aa raha hoon", gui.typed)  # message type
        # Enter sirf chat kholne ke liye, send ke liye nahi
        self.assertEqual(gui.pressed.count("enter"), 1)
        self.assertEqual(gui.fields.get("message"),
                         "main aa raha hoon")
        self.assertIn("khud Send dabao", r["message"])

    def test_whatsapp_call_clicks_without_auto(self):
        # "Call karo" wazeh hukm hai — Auto OFF par bhi button
        # click hoga, sirf chat khol kar rukna shikayat thi
        launched, gui = [], FakeGui()
        r = aronic.perform_action(
            "whatsapp_call", {"contact": "Ali"},
            launcher=lambda name: launched.append(name) or {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertEqual(launched, ["whatsapp"])
        self.assertIn("Ali", gui.typed)
        self.assertIn((1600 - 100, 60), gui.clicks)  # voice call
        self.assertTrue(r["call_clicked"])
        self.assertIn("call laga di hai", r["message"])

    def test_google_and_apps_and_volume(self):
        opened, ran = [], []
        aronic.perform_action("google_search", {"query": "mausam"},
                              opener=opened.append)
        self.assertIn("google.com/search?q=mausam", opened[0])
        aronic.perform_action("open_app", {"app": "notepad"},
                              runner=ran.append)
        aronic.perform_action("volume", {"direction": "up"},
                              runner=ran.append)
        self.assertEqual(len(ran), 2)
        self.assertIsInstance(ran[0], list)  # shell string kabhi nahi

    def test_whitelist_refuses_everything_else(self):
        for action, params in [
                ("run_shell", {"cmd": "del /s"}),
                ("open_url", {"url": "https://evil.example"}),
                ("open_app", {"app": "cmd"}),
                ("volume", {"direction": "max"}),
                ("youtube_search", {"query": ""})]:
            with self.assertRaises(ValueError):
                aronic.perform_action(action, params,
                                      opener=lambda u: None,
                                      runner=lambda c: None)

    def test_pc_parser_in_page(self):
        html = read_index()
        for marker in ("parsePcCommand", "executePcAction",
                       "confirmPcAction", "needsConfirm",
                       "Haan, bhej do", "/api/action",
                       "Awaz barhana"):
            self.assertIn(marker, html)


class FakeUiaElement:
    """Nakli UIA element — asal naam/type/rect/children jaisa."""
    def __init__(self, name, control_type, rect, children=None):
        self.Name = name
        self.ControlTypeName = control_type + "Control"
        self.BoundingRectangle = rect
        self._children = children or []
        self.focused = False
    def GetChildren(self):
        return list(self._children)
    def SetFocus(self):
        self.focused = True


def fake_whatsapp_uia_tree():
    return FakeUiaElement("WhatsApp", "Window", (0, 0, 1600, 900), [
        FakeUiaElement("Search or start new chat", "Edit",
                       (60, 80, 162, 118)),
        FakeUiaElement("Alina, salaam, 9:00 PM", "ListItem",
                       (40, 220, 420, 280)),
        FakeUiaElement("Ali, main aa raha hoon, 9:41 PM", "ListItem",
                       (40, 290, 420, 350)),
        FakeUiaElement("Ali", "Text", (800, 30, 900, 70)),
        FakeUiaElement("Type a message", "Edit",
                       (700, 840, 1300, 880)),
        FakeUiaElement("Send", "Button", (1450, 840, 1520, 880)),
        FakeUiaElement("Video call", "Button",
                       (1420, 40, 1470, 80)),
        FakeUiaElement("Voice call", "Button",
                       (1490, 40, 1540, 80)),
    ])


class UiaSeeAndClickTests(unittest.TestCase):
    """Dekh kar click: UIA naam/type se exact element center."""

    def test_uia_find_each_whatsapp_element(self):
        gui = FakeGui()
        gui.uia_root = fake_whatsapp_uia_tree()
        rect = (0, 0, 1600, 900)
        cases = {
            "search": (111, 99), "message": (1000, 860),
            "send": (1485, 860), "voice": (1515, 60),
            "video": (1445, 60),
        }
        for kind, center in cases.items():
            info = aronic._uia_find(None, gui, kind, rect=rect)
            self.assertIsNotNone(info, kind)
            er = info["rect"]
            self.assertEqual(((er[0] + er[2]) // 2,
                              (er[1] + er[3]) // 2), center, kind)
        chat = aronic._uia_find(None, gui, "chat", contact="Ali",
                                rect=rect, sidebar=420)
        self.assertIn("Ali,", chat["name"])  # Alina/header nahi
        self.assertEqual(chat["rect"], (40, 290, 420, 350))

    def test_whatsapp_message_and_call_use_uia_exact_centers(self):
        gui = FakeGui()
        gui.uia_root = fake_whatsapp_uia_tree()
        r = aronic.perform_action(
            "whatsapp_message",
            {"contact": "Ali", "message": "salaam Malik"},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertTrue(r["needs_confirm"])
        self.assertIn((111, 99), gui.clicks)      # search exact
        self.assertIn((230, 320), gui.clicks)     # Ali chat exact
        self.assertIn((1000, 860), gui.clicks)    # message exact
        self.assertEqual(gui.fields.get("message"), "salaam Malik")
        self.assertTrue(any("Dekh kar" in step
                            for step in r["steps"]))

        gui2 = FakeGui()
        gui2.uia_root = fake_whatsapp_uia_tree()
        r2 = aronic.perform_action(
            "whatsapp_call", {"contact": "Ali", "auto": True},
            launcher=lambda name: {"name": "WA"},
            gui=gui2, sleeper=lambda s: None)
        self.assertTrue(r2["auto_call"])
        self.assertIn((1515, 60), gui2.clicks)    # voice exact
        self.assertNotIn((1445, 60), gui2.clicks)  # video nahi

    def test_uia_absent_falls_back_without_error(self):
        gui = FakeGui()  # koi uia_root nahi, Windows bhi nahi
        self.assertIsNone(aronic._uia_find(
            None, gui, "search", rect=(0, 0, 1600, 900)))
        self.assertFalse(aronic._uia_click(
            None, gui, "voice", [], "call", rect=(0, 0, 1600, 900)))


def fake_ocr_data(lines):
    """lines: [(text, x, y, w, h)] — pytesseract jaisa dict."""
    data = {"text": [], "left": [], "top": [], "width": [],
            "height": [], "block_num": [], "par_num": [],
            "line_num": []}
    for i, (text, x, y, w, h) in enumerate(lines):
        words = text.split()
        step = w // max(1, len(words))
        for j, word in enumerate(words):
            data["text"].append(word)
            data["left"].append(x + j * step)
            data["top"].append(y)
            data["width"].append(step)
            data["height"].append(h)
            data["block_num"].append(1)
            data["par_num"].append(1)
            data["line_num"].append(i + 1)
    return data


class AronicEyesTests(unittest.TestCase):
    """ARONIC Eyes: har app/site par dekh kar exact click."""

    def test_eyes_uia_generic_button_exact_not_similar(self):
        gui = FakeGui()
        gui.uia_root = FakeUiaElement("Chrome", "Window",
                                      (0, 0, 1600, 900), [
            FakeUiaElement("Display settings", "Button",
                           (100, 100, 300, 150)),
            FakeUiaElement("Play", "Button", (700, 400, 760, 460)),
            FakeUiaElement("Playlist", "Button",
                           (900, 400, 1100, 460)),
        ])
        steps = []
        self.assertTrue(aronic._eyes_click(
            None, gui, "play", steps, rect=(0, 0, 1600, 900),
            sleeper=lambda s: None))
        self.assertEqual(gui.clicks, [(730, 430)])
        self.assertTrue(any("Dekh kar click kar raha hon" in s
                            for s in steps))

    def test_eyes_ocr_exact_line_center(self):
        gui = FakeGui()
        gui.ocr_data = fake_ocr_data([
            ("Alina", 100, 200, 120, 30),
            ("Ali Raza", 100, 300, 200, 30),
        ])
        found = aronic._eyes_find(None, gui, "Ali Raza",
                                  rect=(0, 0, 1600, 900))
        self.assertEqual(found["source"], "ocr")
        self.assertEqual(found["center"], (200, 315))

    def test_eyes_template_icon_center(self):
        gui = FakeGui()
        gui.locateCenterOnScreen = lambda *a, **k: (700, 300)
        steps = []
        self.assertTrue(aronic._eyes_click(
            None, gui, "play", steps, rect=(0, 0, 1600, 900),
            template="play.png", sleeper=lambda s: None))
        self.assertEqual(gui.clicks, [(700, 300)])

    def test_eyes_verify_fail_retries_alternate(self):
        gui = FakeGui()
        gui.uia_root = FakeUiaElement("Settings", "Window",
                                      (0, 0, 1600, 900), [
            FakeUiaElement("Wi-Fi", "Button", (100, 200, 300, 250)),
            FakeUiaElement("Wi-Fi", "Button", (100, 400, 300, 450)),
        ])
        # pehle screen, pehle click ke baad ghalat, doosre ke baad sahi
        gui.ocr_text = ["Settings", "Bluetooth", "Wi-Fi connected"]
        steps = []
        self.assertTrue(aronic._eyes_click(
            None, gui, "wifi", steps, rect=(0, 0, 1600, 900),
            verify_text="Wi-Fi", sleeper=lambda s: None))
        self.assertEqual(gui.clicks, [(200, 225), (200, 425)])
        self.assertTrue(any("doosri jagah" in s for s in steps))

    def test_eyes_site_search_and_result_facebook(self):
        gui = FakeGui()
        gui.uia_root = FakeUiaElement("Chrome", "Window",
                                      (0, 0, 1600, 900), [
            FakeUiaElement("Search Facebook", "Edit",
                           (80, 100, 320, 140)),
            FakeUiaElement("Ali Raza", "Link",
                           (500, 360, 900, 420)),
        ])
        steps = aronic._visual_site_search(
            "facebook", "Ali Raza", gui, lambda s: None,
            runner=lambda cmd: None, profiles=[])
        self.assertIn((200, 120), gui.clicks)   # search exact
        self.assertIn((700, 390), gui.clicks)   # natija exact
        self.assertIn("Ali Raza", gui.typed)
        self.assertTrue(any("Dekh kar click kar raha hon" in s
                            for s in steps))

    def test_eyes_generic_app_and_settings(self):
        gui = FakeGui(windows=[FakeWindow("ARONIC AI"),
                               FakeWindow("Word"),
                               FakeWindow("Settings")])
        gui.uia_root = FakeUiaElement("Word", "Window",
                                      (0, 0, 1600, 900), [
            FakeUiaElement("Search", "Edit", (600, 60, 1000, 100)),
        ])
        app, steps = aronic._visual_generic_app(
            "word", search="report", gui=gui,
            launcher=lambda name: {"name": "Word"},
            sleeper=lambda s: None)
        self.assertIn((800, 80), gui.clicks)
        self.assertIn("report", gui.typed)

        gui2 = FakeGui()
        gui2.uia_root = FakeUiaElement("Settings", "Window",
                                       (0, 0, 1600, 900), [
            FakeUiaElement("Find a setting", "Edit",
                           (60, 70, 340, 110)),
            FakeUiaElement("Wi-Fi", "ListItem",
                           (100, 300, 500, 360)),
        ])
        gui2.ocr_text = ["Settings", "Wi-Fi"]
        steps2 = aronic._visual_settings(
            "Wi-Fi", gui2, lambda s: None, opener=lambda u: None)
        self.assertIn((200, 90), gui2.clicks)    # search exact
        self.assertIn((300, 330), gui2.clicks)   # topic exact
        self.assertIn("Wi-Fi", gui2.typed)


class MobileRemoteTests(unittest.TestCase):
    """LAN mode, PIN hifazat, mobile URL/QR."""

    def test_pin_logic(self):
        cfg = aronic.ServerConfig(lan=True, pin="123456")
        self.assertTrue(aronic.check_pin(cfg, "127.0.0.1", None))
        self.assertTrue(aronic.check_pin(cfg, "192.168.1.5", "123456"))
        self.assertFalse(aronic.check_pin(cfg, "192.168.1.5", "000000"))
        self.assertFalse(aronic.check_pin(cfg, "192.168.1.5", None))
        off = aronic.ServerConfig(lan=False)
        self.assertTrue(aronic.check_pin(off, "192.168.1.5", None))
        self.assertIsNone(off.pin)

    def test_lan_server_status_shows_url_and_pin_locally(self):
        server = aronic.make_server(0, lan=True, pin="654321")
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/status" % port,
                    timeout=5) as res:
                body = json.loads(res.read())
            self.assertTrue(body["lan"])
            self.assertEqual(body["pin"], "654321")
            self.assertIn(":%d/" % port, body["mobile_url"])
            self.assertIn("youtube_search", body["actions"])
        finally:
            server.shutdown(); server.server_close()

    def test_action_endpoint_and_pin_guard(self):
        # LAN off: apna PC action kar sakta hai (whitelist phir bhi)
        server = aronic.make_server(0, lan=True, pin="111111")
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/action" % port,
                data=json.dumps({"action": "run_shell",
                                 "params": {}}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST")
            try:
                urllib.request.urlopen(req, timeout=5)
                self.fail("whitelist se bahir action chal gaya")
            except urllib.error.HTTPError as err:
                self.assertEqual(err.code, 400)
        finally:
            server.shutdown(); server.server_close()

    def test_mobile_ui_and_instructions(self):
        html = read_index()
        for marker in ('id="mobileUrl"', 'id="mobilePin"',
                       'id="mobileQr"', 'id="pinInput"',
                       "aronic-pin", "X-Aronic-Pin",
                       "--lan", "/api/ollama/chat",
                       "ollamaViaProxy"):
            self.assertIn(marker, html)

    def test_lan_flag_in_launcher_and_desktop(self):
        with open(os.path.join(HERE, "aronic.py"), encoding="utf-8") as f:
            self.assertIn('"--lan"', f.read())
        with open(os.path.join(HERE, "desktop.py"), encoding="utf-8") as f:
            self.assertIn('"--lan" in sys.argv', f.read())
        with open(os.path.join(HERE, "requirements.txt"),
                  encoding="utf-8") as f:
            req = f.read()
        self.assertIn("faster-whisper", req)
        self.assertIn("qrcode", req)


class AutoModeTests(unittest.TestCase):
    """Hands-free Auto mode — default OFF, warning ke saath ON."""

    def test_auto_message_sends_visually(self):
        gui = FakeGui()
        r = aronic.perform_action(
            "whatsapp_message",
            {"contact": "Ali", "message": "salaam", "auto": True},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertTrue(r["auto_sent"])
        self.assertIn("salaam", gui.typed)
        self.assertIn("enter", gui.pressed)  # Auto on: send khud

    def test_confirm_mode_still_default(self):
        gui = FakeGui()
        r = aronic.perform_action(
            "whatsapp_message", {"contact": "Ali", "message": "salaam"},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertTrue(r["needs_confirm"])
        self.assertEqual(gui.pressed.count("enter"), 1)  # sirf chat

    def test_auto_call_clicks_and_speaks_script(self):
        gui, spoken = FakeGui(), []
        r = aronic.perform_action(
            "whatsapp_call",
            {"contact": "Ali", "script": "main late ho jaunga",
             "auto": True},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None, speaker=spoken.append)
        self.assertIn((1600 - 100, 60), gui.clicks)  # voice call button
        self.assertEqual(spoken, ["main late ho jaunga"])
        self.assertTrue(r["spoken"])
        self.assertIn("virtual cable", r["message"])

    def test_auto_ui_default_off_with_warning(self):
        html = read_index()
        for marker in ('id="autoModeToggle"', "Auto: OFF",
                       "aronic-auto-mode", "khud SEND ho jayega",
                       "confirm(", "needsConfirm && !autoMode",
                       "script:cleanQuery"):
            self.assertIn(marker, html)


class VisualDesktopTests(unittest.TestCase):
    """Har kaam screen par saamne + kai choice hon to pehle poochho."""

    def test_scan_and_find_installed_apps(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("WhatsApp.lnk", "Visual Studio Code.lnk",
                         "Code Runner.lnk", "notes.txt"):
                open(os.path.join(tmp, name), "w").close()
            apps = aronic.scan_installed_apps(roots=[tmp])
            names = [a["name"] for a in apps]
            self.assertIn("WhatsApp", names)
            self.assertNotIn("notes", names)
            self.assertEqual(
                aronic.find_installed_app("whatsapp", apps)["name"],
                "WhatsApp")
            # Kai milti julti apps -> choice, exact naam -> koi sawal nahi
            cands = aronic.find_installed_app_candidates("code", apps)
            self.assertEqual(len(cands), 2)
            self.assertEqual(len(aronic.find_installed_app_candidates(
                "whatsapp", apps)), 1)
            self.assertIsNone(aronic.find_installed_app("cmd", apps))
            self.assertIsNone(aronic.find_installed_app("nahi hai", apps))

    def test_launch_lnk_and_appid(self):
        opened, ran = [], []
        apps = [{"name": "WhatsApp", "kind": "lnk", "path": "C:/WA.lnk"},
                {"name": "Store App", "kind": "appid",
                 "appid": "Pkg_1!App"}]
        aronic.launch_installed_app("whatsapp", apps=apps,
                                    opener=opened.append)
        self.assertEqual(opened, ["C:/WA.lnk"])
        aronic.launch_installed_app("store app", apps=apps,
                                    runner=ran.append)
        self.assertEqual(ran[0][0], "explorer.exe")
        self.assertIn("shell:AppsFolder\\Pkg_1!App", ran[0][1])
        with self.assertRaises(ValueError):
            aronic.launch_installed_app("cmd", apps=apps)

    def test_open_any_installed_app_with_visual_search_and_text(self):
        gui, launched = FakeGui(), []
        r = aronic.perform_action(
            "open_app", {"app": "word", "search": "report"},
            launcher=lambda name: launched.append(name) or
            {"name": "Word"}, gui=gui, sleeper=lambda s: None)
        self.assertTrue(r["visual"])
        self.assertEqual(launched, ["word"])
        self.assertEqual(gui.fields.get("search"), "report")
        gui2 = FakeGui()
        aronic.perform_action(
            "open_app", {"app": "notepad", "text": "salaam Malik"},
            runner=lambda cmd: None, gui=gui2, sleeper=lambda s: None)
        self.assertIn("salaam Malik", gui2.typed)

    def test_ambiguous_app_asks_choice(self):
        apps = [{"name": "Code Runner", "kind": "lnk", "path": "a"},
                {"name": "Visual Studio Code", "kind": "lnk",
                 "path": "b"}]
        r = aronic.perform_action("open_app", {"app": "code"},
                                  apps=apps, sleeper=lambda s: None)
        self.assertTrue(r["needs_choice"])
        self.assertEqual(len(r["choices"]), 2)
        # Chuni hui app baghair sawal khulti hai
        opened = []
        r2 = aronic.perform_action(
            "open_app", {"app": "code", "app_id": "Code Runner"},
            apps=apps, opener=opened.append, sleeper=lambda s: None)
        self.assertTrue(r2["ok"])
        self.assertEqual(opened, ["a"])

    def test_youtube_and_search_typed_visibly(self):
        gui, ran = FakeGui(), []
        r = aronic.perform_action(
            "youtube_search", {"query": "atif aslam gana"},
            gui=gui, runner=ran.append, sleeper=lambda s: None,
            apps=[{"name": "Chrome", "kind": "lnk", "path": "c.lnk"}],
            opener=lambda u: None)
        self.assertTrue(r["visual"])
        # Site seedhi URL se khulti hai (picker bypass), search type hota hai
        self.assertTrue(any("https://youtube.com" in str(c) for c in ran))
        self.assertIn("atif aslam gana", gui.typed)
        self.assertIn("enter", gui.pressed)
        gui2 = FakeGui()
        aronic.perform_action(
            "google_search", {"query": "mausam"},
            gui=gui2, runner=lambda c: None, sleeper=lambda s: None,
            apps=[{"name": "Chrome", "kind": "lnk", "path": "c.lnk"}],
            opener=lambda u: None)
        self.assertIn("mausam", gui2.typed)

    def test_song_choices_ask_first(self):
        html = ('"videoId":"dQw4w9WgXcQ","title":{"runs":[{"text":'
                '"Pehla Gana"}]} "videoId":"abc12345678","title":'
                '{"runs":[{"text":"Doosra Gana"}]}')
        r = aronic.perform_action(
            "youtube_search", {"query": "gana", "ask_choice": True},
            youtube_fetcher=lambda u: html, sleeper=lambda s: None)
        self.assertTrue(r["needs_choice"])
        self.assertEqual(r["choices"], ["Pehla Gana", "Doosra Gana"])

    def test_chrome_profiles_names_only_and_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = {"profile": {"info_cache": {
                "Default": {"name": "Malik Personal"},
                "Profile 1": {"name": "Malik Kaam"},
                "System Profile": {"name": "System"}}}}
            with open(os.path.join(tmp, "Local State"), "w") as f:
                json.dump(state, f)
            profiles = aronic.scan_chrome_profiles(tmp)
            self.assertEqual([p["name"] for p in profiles],
                             ["Malik Personal", "Malik Kaam"])
            ran = []
            aronic._launch_browser_profile(
                "Profile 1", profiles=profiles, runner=ran.append)
            self.assertIn("--profile-directory=Profile 1", ran[0])
            self.assertIn("--no-first-run", ran[0])
            with self.assertRaises(ValueError):
                aronic._launch_browser_profile(
                    "Profile 99", profiles=profiles, runner=ran.append)

    def test_mail_and_settings_visual(self):
        gui = FakeGui()
        r = aronic.perform_action(
            "open_mail", {}, gui=gui, runner=lambda c: None,
            sleeper=lambda s: None,
            apps=[{"name": "Chrome", "kind": "lnk", "path": "c.lnk"}],
            opener=lambda u: None)
        self.assertTrue(r["visual"])
        gui2, opened = FakeGui(), []
        r2 = aronic.perform_action(
            "open_app", {"app": "settings", "search": "wifi"},
            gui=gui2, opener=opened.append, sleeper=lambda s: None)
        self.assertEqual(opened, ["ms-settings:"])
        self.assertIn("wifi", gui2.typed)
        self.assertTrue(r2["visual"])

    def test_whatsapp_window_brought_front_and_verified(self):
        # Asal bug: app khulti thi, ARONIC samne rehta tha, click
        # wahin lagta tha. Ab WhatsApp window samne + maximize,
        # naam aur message parh kar verify bhi hota hai.
        gui = FakeGui()
        r = aronic.perform_action(
            "whatsapp_message",
            {"contact": "Ali", "message": "salaam bhai"},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        wa = [w for w in gui.windows if w.title == "WhatsApp"][0]
        self.assertTrue(wa.isActive)
        self.assertTrue(wa.maximized)
        self.assertEqual(gui.fields.get("search"), "Ali")
        self.assertEqual(gui.fields.get("message"), "salaam bhai")
        self.assertTrue(any("confirm" in step for step in r["steps"]))
        self.assertEqual(gui.pressed.count("enter"), 1)  # sirf chat

    def test_whatsapp_focus_fail_is_loud_not_silent(self):
        # Khana focus hi na ho to jhooti "ho gaya" nahi — saaf error
        class DeadGui(FakeGui):
            def typewrite(self, text, interval=0):
                self.typed.append(text)  # kahin likha hi nahi jata
            def hotkey(self, *keys):
                self.hotkeys.append(keys)
                if keys == ("ctrl", "c"):
                    self.clipboard = ""
        gui = DeadGui()
        with self.assertRaises(aronic.VisualActionError) as ctx:
            aronic.perform_action(
                "whatsapp_message",
                {"contact": "Ali", "message": "salaam"},
                launcher=lambda name: {"name": "WA"},
                gui=gui, sleeper=lambda s: None)
        self.assertIn("focus nahi", str(ctx.exception))
        self.assertTrue(ctx.exception.steps)

    def test_whatsapp_video_call_button(self):
        gui = FakeGui()
        r = aronic.perform_action(
            "whatsapp_call",
            {"contact": "Ali", "video": True, "auto": True},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertTrue(r["auto_call"])
        self.assertIn((1600 - 136, 60), gui.clicks)  # video icon
        self.assertEqual(gui.fields.get("search"), "Ali")

    def test_site_search_facebook_visual(self):
        gui, ran = FakeGui(), []
        r = aronic.perform_action(
            "site_search", {"site": "facebook", "query": "Ali Raza"},
            gui=gui, runner=ran.append, sleeper=lambda s: None,
            apps=[{"name": "Chrome", "kind": "lnk", "path": "c.lnk"}],
            opener=lambda u: None)
        self.assertTrue(r["visual"])
        self.assertEqual(gui.fields.get("search"), "Ali Raza")
        self.assertIn("enter", gui.pressed)
        with self.assertRaises(ValueError):
            aronic.perform_action(
                "site_search", {"site": "evil", "query": "x"},
                gui=FakeGui(), sleeper=lambda s: None)

    def test_visual_log_written(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "visual.log")
            old = os.environ.get("ARONIC_VISUAL_LOG")
            os.environ["ARONIC_VISUAL_LOG"] = log
            try:
                aronic.perform_action(
                    "whatsapp_message",
                    {"contact": "Ali", "message": "salaam"},
                    launcher=lambda name: {"name": "WA"},
                    gui=FakeGui(), sleeper=lambda s: None)
            finally:
                if old is None:
                    os.environ.pop("ARONIC_VISUAL_LOG", None)
                else:
                    os.environ["ARONIC_VISUAL_LOG"] = old
            with open(log, encoding="utf-8") as f:
                self.assertIn("chat khol di", f.read())

    def test_settings_backup_roundtrip_and_skip(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.json")
            saved = aronic.save_settings_backup({
                "aronic-gemini-key": "key1,key2",
                "aronic-memory-v1": "{\"name\":\"Malik\"}",
                "aronic-pin": "123456",
                "aronic-gemini-reply-cache": "{}",
                "other": "x"}, path=path)
            self.assertIn("aronic-gemini-key", saved)
            self.assertNotIn("aronic-pin", saved)
            loaded = aronic.load_settings_backup(path)
            self.assertEqual(loaded["aronic-gemini-key"], "key1,key2")
            self.assertIn("Malik", loaded["aronic-memory-v1"])
            self.assertEqual(aronic.load_settings_backup(
                os.path.join(tmp, "nahi.json")), {})

    def test_backup_and_overlay_ui_in_page(self):
        html = read_index()
        for marker in ("restoreSettingsBackup", "scheduleSettingsBackup",
                       "/api/settings-backup", "stepOverlay",
                       "showStepOverlay", "rememberTask",
                       "rememberContact", "aronic-task-history",
                       "site_search", "facebook"):
            self.assertIn(marker, html)

    def test_settings_backup_merge_and_deleted(self):
        # Khaali save purani keys na mitaye; delete ki hui wapis na aye
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.json")
            aronic.save_settings_backup(
                {"aronic-gemini-key": "k1",
                 "aronic-memory-v1": "{}"}, path=path)
            aronic.save_settings_backup({}, path=path)
            loaded = aronic.load_settings_backup(path)
            self.assertEqual(loaded["aronic-gemini-key"], "k1")
            aronic.save_settings_backup(
                {}, path=path, deleted=["aronic-gemini-key"])
            loaded = aronic.load_settings_backup(path)
            self.assertNotIn("aronic-gemini-key", loaded)
            self.assertIn("aronic-memory-v1", loaded)

    def test_settings_reset_clears_backup_and_ui(self):
        # Reinstall par purani settings backup file se wapis ati
        # hain; Reset dabane par backup + local dono saaf hon
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.json")
            aronic.save_settings_backup(
                {"aronic-gemini-key": "k1",
                 "aronic-memory-v1": "{}"}, path=path)
            self.assertEqual(aronic.clear_settings_backup(path), {})
            self.assertEqual(aronic.load_settings_backup(path), {})
        html = read_index()
        for marker in ('id="resetSettings"', "Settings reset karo",
                       "Pakka reset karun Malik",
                       "JSON.stringify({reset:true})",
                       "_origRemoveItem(k)"):
            self.assertIn(marker, html)
        with open(aronic.__file__, encoding="utf-8") as f:
            py = f.read()
        self.assertIn('data.get("reset") is True', py)

    def test_whatsapp_call_button_single_click(self):
        # Kai jagah click se search/menu khul sakta hai — sirf ek
        gui = FakeGui()
        aronic.perform_action(
            "whatsapp_call",
            {"contact": "Ali", "auto": True},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        call_clicks = [c for c in gui.clicks if c[1] == 60]
        self.assertEqual(call_clicks, [(1600 - 100, 60)])

    def test_restore_before_start_and_remove_backup(self):
        html = read_index()
        self.assertIn("await restoreSettingsBackup();", html)
        self.assertIn("localStorage.removeItem = k =>", html)
        self.assertIn("_backupDeleted", html)
        build = self.read_file("BUILD-APP.bat") \
            if hasattr(self, "read_file") else \
            open(os.path.join(HERE, "BUILD-APP.bat"),
                 encoding="utf-8").read()
        self.assertIn('--add-data "docs;docs"', build)

    def test_choice_and_profile_ui_in_page(self):
        html = read_index()
        for marker in ("function askChoice", "function answerChoice",
                       "pendingChoice", "chooseChromeProfile",
                       "/api/chrome-profiles", "aronic-chrome-profile",
                       "profile|account", "needs_choice",
                       "aronic-song-", "aronic-file-",
                       "saamne dekho", "type kar raha hon"):
            self.assertIn(marker, html)

    def test_profile_choice_before_launch_no_picker(self):
        # Regression fix: page pehle poochhta hai (10s timeout ->
        # default), lekin server tak baghair choice aye to bhi
        # default account se foran khulta hai — pehle needs_choice
        # par atka rehta tha aur kuch khulta hi nahi tha
        profiles = [{"id": "Default", "name": "Malik Personal"},
                    {"id": "Profile 1", "name": "Malik Kaam"}]
        ran = []
        r = aronic.perform_action(
            "youtube_home", {}, gui=FakeGui(), runner=ran.append,
            sleeper=lambda s: None, profiles=profiles)
        self.assertTrue(r["visual"])
        self.assertIn("--profile-directory=Default", ran[0])
        self.assertIn("https://youtube.com", ran[0])
        self.assertTrue(any("default account" in step
                            for step in r["steps"]))
        # Ghalat saved profile par bhi default se khulta hai, rukta nahi
        ran.clear()
        r2 = aronic.perform_action(
            "site_search", {"site": "youtube", "query": "gana",
                            "profile": "Profile 99"},
            gui=FakeGui(), runner=ran.append,
            sleeper=lambda s: None, profiles=profiles)
        self.assertTrue(r2["visual"])
        self.assertIn("--profile-directory=Default", ran[0])
        # Chuna hua profile: seedha URL ke saath, picker bypass
        ran.clear()
        gui = FakeGui()
        r3 = aronic.perform_action(
            "youtube_home", {"profile": "Profile 1"}, gui=gui,
            runner=ran.append, sleeper=lambda s: None,
            profiles=profiles)
        self.assertTrue(r3["visual"])
        self.assertIn("--profile-directory=Profile 1", ran[0])
        self.assertIn("--no-first-run", ran[0])
        self.assertIn("https://youtube.com", ran[0])
        # Ek hi profile: sawal nahi, wahi khule
        ran2 = []
        r4 = aronic.perform_action(
            "youtube_home", {}, gui=FakeGui(), runner=ran2.append,
            sleeper=lambda s: None, profiles=profiles[:1])
        self.assertTrue(r4["visual"])
        self.assertIn("--profile-directory=Default", ran2[0])

    def test_scan_profiles_folders_without_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            for folder in ("Default", "Profile 2", "Profile 10"):
                os.makedirs(os.path.join(tmp, folder))
            profiles = aronic.scan_chrome_profiles(tmp)
            self.assertEqual([x["id"] for x in profiles],
                             ["Default", "Profile 2", "Profile 10"])

    def test_whatsapp_clicks_relative_to_window_rect(self):
        # Window screen ke beech mein hai (bari nahi) — click window
        # ke hisaab se hon, screen ke puranay coordinate par nahi
        wa = FakeWindow("WhatsApp", left=200, top=100,
                        width=1200, height=700)
        gui = FakeGui(windows=[FakeWindow("ARONIC AI"), wa])
        r = aronic.perform_action(
            "whatsapp_message",
            {"contact": "Ali", "message": "salaam"},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertTrue(r["needs_confirm"])
        self.assertEqual(gui.fields.get("search"), "Ali")
        self.assertEqual(gui.fields.get("message"), "salaam")
        # Message click khane ke center par (bottom-34), chat par nahi
        self.assertTrue(any(y == 100 + 700 - 34 for _x, y in gui.clicks))
        # Ctrl+F chat ke andar search kholta tha, naam wahan type ho
        # jata tha aur chat khulti hi nahi thi — ab click pehle hai
        self.assertNotIn(("ctrl", "f"), gui.hotkeys)

    def test_whatsapp_layout_14inch_1366x768(self):
        # Malik ka 14-inch laptop: tang sidebar, click rect ke andar
        lay = aronic._whatsapp_layout((0, 0, 1366, 768))
        self.assertTrue(lay["narrow"])
        self.assertLessEqual(lay["sidebar"], 430)
        for x, y in lay["search"] + lay["message"] + [lay["voice"], lay["video"]]:
            self.assertTrue(0 <= x <= 1366 and 0 <= y <= 768)
        # Message khana sidebar se dayein, call icon dayein kinare par
        self.assertGreater(lay["message"][0][0], lay["sidebar"])
        self.assertGreater(lay["voice"][0], 1366 - 120)
        self.assertLess(lay["video"][0], lay["voice"][0])
        # Window beech mein ho tab bhi call click rect ke andar
        lay2 = aronic._whatsapp_layout((200, 50, 1566, 818))
        self.assertEqual(lay2["voice"], (1566 - 100, 110))

    def test_choice_voice_answer_in_live_ui(self):
        html = read_index()
        for marker in ("pendingConfirm", "answerConfirm",
                       "choice_ids", "choice_kind === \"profile\"",
                       "Malik se ye sawal Roman Urdu"):
            self.assertIn(marker, html)

    def test_ctypes_window_rect_no_recursion(self):
        # _CtypesWindow ke left/top properties _window_rect ko bulati
        # thi aur _window_rect unhi ko parhta tha — ctypes wala rasta
        # (pygetwindow fail ho to) RecursionError se crash karta tha
        win = aronic._CtypesWindow(12345)
        self.assertIsNone(aronic._window_rect(win))  # crash nahi
        self.assertEqual((win.left, win.top, win.width, win.height),
                         (0, 0, 0, 0))

    def test_whatsapp_web_tab_not_picked_over_desktop_app(self):
        # Chrome mein khuli WhatsApp Web tab desktop app se pehle
        # mil jati thi aur message browser mein type hota tha
        web = FakeWindow("WhatsApp Web - Google Chrome")
        web.process = "chrome.exe"
        app = FakeWindow("WhatsApp")
        app.process = "WhatsApp.exe"
        gui = FakeGui(windows=[FakeWindow("ARONIC AI"), web, app])
        self.assertIs(aronic._find_window(["whatsapp"], gui), app)
        # Sirf web tab ho to koi window nahi — ghalat jagah type nahi
        gui2 = FakeGui(windows=[FakeWindow("ARONIC AI"), web])
        self.assertIsNone(aronic._find_window(["whatsapp"], gui2))

    def test_required_window_missing_fails_loud_no_alt_tab(self):
        # Window na mile to Alt+Tab se kisi bhi app mein type nahi —
        # saaf error, koi hotkey/click nahi
        gui = FakeGui(windows=[FakeWindow("ARONIC AI")])
        with self.assertRaises(aronic.VisualActionError):
            aronic.perform_action(
                "whatsapp_message",
                {"contact": "Ali", "message": "salaam"},
                launcher=lambda name: {"name": "WA"},
                gui=gui, sleeper=lambda s: None)
        self.assertNotIn(("alt", "tab"), gui.hotkeys)
        self.assertEqual(gui.typed, [])

    def test_minimize_aronic_only_own_window(self):
        # Title mein aronic anay wali har window minimize nahi hoti —
        # code editor / folder wali window mehfooz rahe
        code = FakeWindow("aronic.py - Visual Studio Code")
        code.isMinimized = False
        desk = FakeWindow("ARONIC AI")
        desk.isMinimized = False
        gui = FakeGui(windows=[code, desk])
        aronic._minimize_aronic(gui, lambda s: None, ["whatsapp"])
        self.assertFalse(code.isMinimized)
        self.assertTrue(desk.isMinimized)
        # Chrome saamne lana ho to ARONIC wali Chrome window peeche nahi
        tab = FakeWindow("ARONIC AI - Google Chrome")
        tab.isMinimized = False
        gui2 = FakeGui(windows=[tab])
        aronic._minimize_aronic(gui2, lambda s: None, ["chrome"])
        self.assertFalse(tab.isMinimized)

    def test_site_search_click_below_browser_chrome(self):
        # Search click address bar (y<92) par nahi, site ke khane par
        for site in ("youtube", "facebook", "github", "gmail", "x"):
            for _x, y in aronic.VISUAL_SITES[site]["search_pos"]:
                self.assertGreater(y, 100, site)
        # Facebook par Ctrl+K address bar kholta hai, shortcut nahi
        self.assertEqual(aronic.VISUAL_SITES["facebook"]["search_keys"],
                         [])
        # Chrome window beech mein ho to click uske rect se
        chrome = FakeWindow("Google Chrome", left=100, top=50,
                            width=1366, height=768)
        gui = FakeGui(windows=[FakeWindow("ARONIC AI"), chrome])
        aronic.perform_action(
            "site_search", {"site": "facebook", "query": "Ali Raza"},
            gui=gui, runner=lambda c: None, sleeper=lambda s: None,
            opener=lambda u: None, profiles=[])
        self.assertIn((100 + 235, 50 + 120), gui.clicks)
        self.assertEqual(gui.fields.get("search"), "Ali Raza")

    def test_profile_picker_never_launched_without_choice(self):
        # Baghair choice ke bhi picker nahi khulta — default account
        # seedha URL ke saath khulta hai (rukna regression tha)
        profiles = [{"id": "Default", "name": "Personal"},
                    {"id": "Profile 1", "name": "Kaam"}]
        ran = []
        aronic._visual_browser(FakeGui(), lambda s: None,
                               runner=ran.append,
                               profiles=profiles,
                               url="https://youtube.com")
        self.assertIn("--profile-directory=Default", ran[0])
        self.assertIn("--no-first-run", ran[0])
        # "google chrome" naam par bhi foran khulta hai
        ran.clear()
        r = aronic.perform_action(
            "open_app", {"app": "google chrome"}, gui=FakeGui(),
            runner=ran.append, sleeper=lambda s: None,
            profiles=profiles)
        self.assertTrue(r["ok"])
        self.assertTrue(ran)

    def test_window_focus_fail_still_opens_youtube(self):
        # Window saamne na aye to bhi site khulegi (direct URL
        # fallback) — pehle pura action abort ho jata tha
        class NoWindowGui(FakeGui):
            def getAllWindows(self):
                return []
        ran = []
        r = aronic.perform_action(
            "youtube_search", {"query": "atif aslam"},
            gui=NoWindowGui(), runner=ran.append,
            sleeper=lambda s: None, profiles=[],
            opener=lambda u: None)
        self.assertTrue(r["ok"])
        self.assertTrue(any("youtube.com" in str(c) for c in ran))

    def test_origin_check_never_blocks_own_app(self):
        # Desktop WebView ka Origin: null aur localhost<->127.0.0.1
        # local action na rokay; asal website ka origin band rahe
        self.assertTrue(aronic._origin_allowed(
            "null", "127.0.0.1:8765", "127.0.0.1"))
        self.assertTrue(aronic._origin_allowed(
            "http://localhost:8765", "127.0.0.1:8765", "127.0.0.1"))
        self.assertTrue(aronic._origin_allowed(
            "http://127.0.0.1:8765", "127.0.0.1:8765", "127.0.0.1"))
        self.assertFalse(aronic._origin_allowed(
            "https://evil.example", "127.0.0.1:8765", "127.0.0.1"))
        self.assertFalse(aronic._origin_allowed(
            "null", "127.0.0.1:8765", "192.168.1.50"))

    def test_choice_timeout_and_instant_ack_in_page(self):
        html = read_index()
        for marker in ("CHOICE_TIMEOUT_MS = 10000",
                       "Jawab nahi aya Malik, default",
                       "savedFast", "chromeProfilesCache",
                       "_acked", "deadline = Date.now() + 10000"):
            self.assertIn(marker, html)

    def test_visual_youtube_sleep_budget_fast(self):
        # Timing: visual YouTube ke kul sleeper waits napo — pehle
        # ~7s+ thay, ab budget ke andar honay chahiye
        waits = []
        aronic.perform_action(
            "youtube_search", {"query": "atif aslam gana"},
            gui=FakeGui(), runner=lambda c: None,
            sleeper=waits.append, profiles=[],
            opener=lambda u: None)
        self.assertLess(sum(waits), 4.0)

    def test_profile_scan_cached(self):
        import time as _time
        aronic._profile_scan_cache.update(
            at=_time.time(),
            profiles=[{"id": "Default", "name": "Cached"}])
        try:
            got = aronic.scan_chrome_profiles()
            self.assertEqual(got[0]["name"], "Cached")
        finally:
            aronic._profile_scan_cache.update(at=0, profiles=[])

    def test_song_choice_id_opens_chosen_video(self):
        html = ('"videoId":"dQw4w9WgXcQ","title":{"runs":[{"text":'
                '"Pehla Gana"}]} "videoId":"abc12345678","title":'
                '{"runs":[{"text":"Doosra Gana"}]}')
        r = aronic.perform_action(
            "youtube_search", {"query": "gana", "ask_choice": True},
            youtube_fetcher=lambda u: html, sleeper=lambda s: None)
        self.assertEqual(r["choice_ids"],
                         ["dQw4w9WgXcQ", "abc12345678"])
        # Chuni hui (doosri) video seedhi khulti hai, andaza click nahi
        gui = FakeGui()
        aronic.perform_action(
            "youtube_search",
            {"query": "gana", "choice_id": "abc12345678"},
            gui=gui, runner=lambda c: None, sleeper=lambda s: None,
            opener=lambda u: None, profiles=[])
        self.assertIn("youtube.com/watch?v=abc12345678&autoplay=1",
                      gui.typed)

    def test_whatsapp_search_opens_chat_only(self):
        gui = FakeGui()
        r = aronic.perform_action(
            "whatsapp_open", {"contact": "Ali"},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertTrue(r["visual"])
        self.assertEqual(gui.fields.get("search"), "Ali")
        self.assertIn("Ali ki chat", r["message"])

    def test_14inch_layout_and_window_size(self):
        html = read_index()
        self.assertIn("@media(max-width:1400px)", html)
        self.assertIn("@media(max-height:820px)", html)
        import desktop
        # 1366x768 (taskbar ke baad ~728) aur 1280x720 scaled
        self.assertEqual(desktop.window_size((1366, 728)), (1280, 704))
        self.assertEqual(desktop.window_size((1280, 680)), (1256, 656))
        self.assertEqual(desktop.window_size((1920, 1040)), (1280, 800))
        build = open(os.path.join(HERE, "BUILD-APP.bat"),
                     encoding="utf-8").read()
        for marker in ("--collect-all pyperclip", "--collect-all PIL",
                       "--check-visual", "Pillow"):
            self.assertIn(marker, build)



class DailyCompanionTests(unittest.TestCase):
    """Briefing, reminders, screen, files, news, system, power."""

    def test_file_search_whitelist_only(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            downloads = os.path.join(tmp, "Downloads")
            os.makedirs(downloads)
            with open(os.path.join(downloads, "Malik-CV.pdf"), "w") as f:
                f.write("cv")
            found = aronic.search_files("cv", roots=[downloads])
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0]["name"], "Malik-CV.pdf")
            opened = []
            aronic.open_file(found[0]["path"], opener=opened.append,
                             roots=[downloads])
            self.assertEqual(opened, [found[0]["path"]])
            with self.assertRaises(ValueError):
                aronic.open_file("/etc/passwd", roots=[downloads])

    def test_system_info_and_news(self):
        info = aronic.system_info()
        self.assertTrue(info["ok"])
        self.assertIn("cpu_cores", info)
        titles = aronic.fetch_news(
            "urdu",
            fetcher=lambda u: b"<rss><channel>"
                              b"<item><title>Khabar 1</title></item>"
                              b"<item><title>Khabar 2</title></item>"
                              b"</channel></rss>")
        self.assertEqual(titles, ["Khabar 1", "Khabar 2"])
        with self.assertRaises(ValueError):
            aronic.fetch_news("https://evil.example/feed")

    def test_power_needs_confirm(self):
        with self.assertRaises(ValueError):
            aronic.perform_power("shutdown", confirm=False)
        with self.assertRaises(ValueError):
            aronic.perform_power("format", confirm=True)
        ran = []
        r = aronic.perform_power("lock", confirm=True, runner=ran.append)
        self.assertTrue(r["ok"])
        self.assertEqual(len(ran), 1)

    def test_fast_shutdown_restart_cancel_mocked(self):
        # Asal shutdown kabhi nahi — runner mock hai, Windows farz kiya
        ran = []
        with mock.patch.object(aronic.platform, "system",
                               return_value="Windows"):
            r = aronic.perform_power("shutdown", confirm=True,
                                     runner=ran.append)
            self.assertEqual(ran[-1], ["shutdown", "/s", "/f", "/t", "3"])
            self.assertEqual(r["countdown"], 3)
            r = aronic.perform_power("restart", confirm=True,
                                     runner=ran.append)
            self.assertEqual(ran[-1], ["shutdown", "/r", "/f", "/t", "3"])
            self.assertEqual(r["countdown"], 3)
            # Cancel par dobara confirm nahi — 3 second hi hain
            r = aronic.perform_power("cancel_shutdown", confirm=False,
                                     runner=ran.append)
            self.assertEqual(ran[-1], ["shutdown", "/a"])
            self.assertEqual(r["countdown"], 0)
            with self.assertRaises(ValueError):
                aronic.perform_power("restart", confirm=False,
                                     runner=ran.append)

    def test_shutdown_voice_flow_markers(self):
        html = read_index()
        for marker in ("laptop band karun", "shutdown cancel karo",
                       "cancelShutdown", "executePower",
                       "powerCountdownTimers", "pendingConfirm = {powerAction",
                       "cmd.powerAction"):
            self.assertIn(marker, html)

    def test_daily_ui_markers(self):
        html = read_index()
        for marker in ('id="briefingBtn"', 'id="reminderList"',
                       'id="screenBtn"', 'id="clipboardBtn"',
                       'id="moodSelect"', 'id="customName"',
                       'id="saveCustom"', "MOOD_COLORS", "timeGreeting",
                       "morningBriefing", "api.open-meteo.com",
                       "aronic-reminders", "getDisplayMedia",
                       "ollama pull llava", "parseDailyCommand",
                       "confirmPower", "/api/files/search",
                       "/api/system", "/api/news"):
            self.assertIn(marker, html)


class SpeedFixTests(unittest.TestCase):
    """Brain picker, Gemini cloud streaming, preload, timings."""

    @classmethod
    def setUpClass(cls):
        cls.html = read_index()

    def test_brain_picker_auto_default(self):
        for marker in ('id="brainPicker"', 'value="auto"',
                       'value="gemini"', 'value="ollama"',
                       "aronic-brain", "effectiveBrain",
                       "geminiAvailable() ? \"gemini\" : \"ollama\"",
                       'id="brainStatus"', "renderBrain"):
            self.assertIn(marker, self.html)

    def test_gemini_flash_streaming(self):
        for marker in ("GEMINI_BRAIN_MODELS", "gemini-2.5-flash",
                       "streamGenerateContent?alt=sse",
                       "askGeminiStream", "askBrainStream",
                       "systemInstruction", "maxOutputTokens",
                       "local se jawab de raha hoon"):
            self.assertIn(marker, self.html)
        # Key header mein, URL query mein kabhi nahi
        self.assertNotIn("streamGenerateContent?key=", self.html)

    def test_gemini_model_fallback_chain(self):
        # 404 par aglay models tartib se, jo chale wo yaad
        for marker in ("gemini-2.5-flash", "gemini-flash-latest",
                       "gemini-2.0-flash", "gemini-3-flash-preview",
                       "GEMINI_TTS_MODELS",
                       "gemini-2.5-flash-preview-tts",
                       "gemini-2.5-pro-preview-tts",
                       "geminiModelOrder", "rememberGeminiModel",
                       "aronic-gemini-brain-model",
                       "aronic-gemini-tts-model",
                       "try kiye models: "):
            self.assertIn(marker, self.html)
        brain = self.html.split("GEMINI_BRAIN_MODELS")[1][:260]
        order = [brain.index(m) for m in (
            "gemini-2.5-flash-lite", "gemini-2.5-flash",
            "gemini-flash-latest", "gemini-2.0-flash",
            "gemini-3-flash-preview")]
        self.assertEqual(order, sorted(order))

    def test_ollama_speed_settings(self):
        for marker in ('keep_alive:"30m"', "num_predict:180",
                       "num_ctx:2048", "preloadOllama",
                       "/api/generate"):
            self.assertIn(marker, self.html)
        self.assertNotIn("num_ctx:4096", self.html)

    def test_timing_breakdown(self):
        for marker in ('id="timingBreakdown"', "turnTiming",
                       "Sunna ", "Sochna ", "Bolna ",
                       "markSpeakingStarted", "lastListenMs",
                       "renderTiming"):
            self.assertIn(marker, self.html)

    def test_whisper_speed_options_ui(self):
        for marker in ('id="whisperModel"', 'value="tiny"',
                       'value="base" selected', 'value="small"',
                       "aronic-whisper-model",
                       "/api/transcribe?model=", "blobToWav16k",
                       "encodeWav16k", "audio/wav"):
            self.assertIn(marker, self.html)

    def test_preload_chooses_fast_model_with_keep_alive(self):
        calls = []

        class FakeRes:
            def __init__(self, payload):
                self.payload = payload
            def read(self):
                return self.payload
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else req
            calls.append((url, getattr(req, "data", None)))
            if url.endswith("/api/tags"):
                return FakeRes(json.dumps({"models": [
                    {"name": "llama3.2:latest"},
                    {"name": "llama3.2:1b"}]}).encode())
            return FakeRes(b"{}")

        with mock.patch.object(aronic.urllib.request, "urlopen",
                               fake_urlopen):
            self.assertEqual(aronic.preload_ollama(), "llama3.2:1b")
        gen = [c for c in calls if c[0].endswith("/api/generate")]
        self.assertEqual(len(gen), 1)
        body = json.loads(gen[0][1].decode())
        self.assertEqual(body["model"], "llama3.2:1b")
        self.assertEqual(body["keep_alive"], "30m")

    def test_preload_quiet_when_ollama_offline(self):
        with mock.patch.object(
                aronic.urllib.request, "urlopen",
                side_effect=OSError("connection refused")):
            self.assertIsNone(aronic.preload_ollama())


class WhisperMetadataErrorsRegressionTests(unittest.TestCase):
    """Purana PyAV: open() unexpected keyword 'metadata_errors'.

    Browser WAV bhejta hai, server khud decode karke Whisper ko
    array deta hai — av.open chalta hi nahi.
    """

    def make_wav(self, rate=16000, seconds=0.25):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            frames = b"".join(
                struct.pack("<h", int(8000 * ((i % 40) / 40 - 0.5)))
                for i in range(int(rate * seconds)))
            wav.writeframes(frames)
        return buf.getvalue()

    def test_wav_decodes_to_16k_array(self):
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("numpy nahi hai is machine par")
        audio = aronic.decode_wav_to_array(self.make_wav(rate=8000))
        self.assertEqual(len(audio), 4000)  # 0.25s @16k
        self.assertEqual(str(audio.dtype), "float32")

    def test_transcribe_wav_bypasses_av_open(self):
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("numpy nahi hai is machine par")
        seen = {}

        class Seg:
            text = " youtube chalao "

        class FakeModel:
            def transcribe(self, audio, **kwargs):
                seen["audio_type"] = type(audio).__name__
                seen["kwargs"] = kwargs
                if isinstance(audio, str):
                    # puranay av wala asal bug
                    raise TypeError(
                        "open() got an unexpected keyword argument "
                        "'metadata_errors'")
                return [Seg()], None

        with mock.patch.object(aronic, "_load_whisper",
                               return_value=FakeModel()):
            text = aronic.transcribe_audio(
                self.make_wav(), ".wav", "base")
        self.assertEqual(text, "youtube chalao")
        self.assertEqual(seen["audio_type"], "ndarray")
        self.assertEqual(seen["kwargs"]["beam_size"], 5)
        self.assertEqual(seen["kwargs"]["temperature"], 0)
        self.assertEqual(seen["kwargs"]["language"], "ur")

    def test_metadata_errors_path_gives_clear_hint(self):
        class FakeModel:
            def transcribe(self, audio, **kwargs):
                raise TypeError(
                    "open() got an unexpected keyword argument "
                    "'metadata_errors'")

        with mock.patch.object(aronic, "_load_whisper",
                               return_value=FakeModel()):
            with self.assertRaises(RuntimeError) as ctx:
                aronic.transcribe_audio(b"fake-webm", ".webm", "base")
        self.assertIn("pip install -U av", str(ctx.exception))

    def test_no_metadata_errors_kwarg_and_av_pinned(self):
        with open(os.path.join(HERE, "aronic.py"),
                  encoding="utf-8") as f:
            src = f.read()
        # Sirf comment/hint mein zikr hai, asal call mein kwarg nahi
        self.assertNotIn("metadata_errors=", src)
        with open(os.path.join(HERE, "requirements.txt"),
                  encoding="utf-8") as f:
            self.assertIn("av>=12", f.read())


class HearingAndLiveModeTests(unittest.TestCase):
    """Sunna behtar + Live guftagu (barge-in, loop, backchannel)."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()

    def test_mic_constraints_meter_and_normalize(self):
        for marker in ("MIC_CONSTRAINTS", "echoCancellation: true",
                       "noiseSuppression: true", "autoGainControl: true",
                       'id="micMeterFill"', "setMicMeter",
                       "normalizeSamples", "rms > 0.016",
                       "elapsed >= minRecordMs", "Suna: "):
            self.assertIn(marker, self.html)

    def test_live_mode_toggle_loop_and_barge_in(self):
        for marker in ('id="liveModeToggle"', "Live: OFF", "setLiveMode",
                       "aronic-live-mode", "liveConversation",
                       "scheduleLiveListening", "startLiveListening",
                       "startBargeMonitor", "interruptedTurn",
                       "BACKCHANNELS", "isLiveStopPhrase",
                       "pendingLiveText", "LIVE MODE:"):
            self.assertIn(marker, self.html)

    def test_room_whisper_chunk_fallback(self):
        for marker in ("startRoomWhisperChunks", "roomWhisperRec",
                       "roomErrorStreak >= 3"):
            self.assertIn(marker, self.html)

    def test_server_normalizes_quiet_audio(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy nahi hai")
        quiet = (np.sin(np.linspace(0, 20, 1600)) * 0.01).astype("float32")
        loud = aronic.normalize_audio_array(quiet)
        self.assertGreater(float(np.max(np.abs(loud))), 0.1)  # 12x cap
        self.assertLessEqual(float(np.max(np.abs(loud))), 1.0)

    def test_transcribe_retries_language_when_empty(self):
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("numpy nahi hai")
        calls = []

        class Seg:
            def __init__(self, text, lp=-0.2, ns=0.05):
                self.text = text
                self.avg_logprob = lp
                self.no_speech_prob = ns

        class FakeModel:
            def transcribe(self, audio, **kwargs):
                calls.append(kwargs["language"])
                if kwargs["language"] == "ur":
                    return [Seg("", -2.0, 0.9)], None
                return [Seg("youtube par gana chalao")], None

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(16000)
            wav.writeframes(b"\x00\x10" * 4000)
        with mock.patch.object(aronic, "_load_whisper",
                               return_value=FakeModel()):
            text = aronic.transcribe_audio(buf.getvalue(), ".wav", "base")
        self.assertEqual(text, "youtube par gana chalao")
        self.assertEqual(calls, ["ur", None])

    def test_professional_polish_and_assistant_behaviour(self):
        for marker in ("professional polish", "prefers-reduced-motion",
                       "msgIn", "ASSISTANT_RULE", "reportTaskDone",
                       "Ho gaya Malik", "_todayReminders",
                       "Developed by <b>Malik Ahsan</b>"):
            self.assertIn(marker, self.html)

    def test_footer_credit_tag(self):
        self.assertIn('class="footer-tag"', self.html)
        self.assertIn("Developed by <b>Malik Ahsan</b>", self.html)

    def test_transcribe_prompt_echo_stripped(self):
        self.assertEqual(
            aronic._clean_transcript(
                "Assalam o alaikum Malik, main ARONIC hoon. "
                "YouTube chalao"), "YouTube chalao")


class FinalAuditRegressionTests(unittest.TestCase):
    def test_speak_sends_pin_header_for_mobile(self):
        with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
            html = f.read()
        speak = html.split('fetchWithTimeout("/api/speak"')[1][:300]
        self.assertIn("apiHeaders", speak)

    def test_static_files_whitelist_no_code_leak(self):
        import threading
        import urllib.error
        import urllib.request
        server = aronic.make_server(0, lan=True, pin="123456")
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for path, want in [("/index.html", 200), ("/aronic.py", 404),
                               ("/docs/../aronic.py", 404),
                               ("/BUILD-APP.bat", 404)]:
                try:
                    with urllib.request.urlopen(
                            "http://127.0.0.1:%d%s" % (port, path),
                            timeout=5) as res:
                        res.read()
                        got = res.status
                except urllib.error.HTTPError as exc:
                    got = exc.code
                self.assertEqual(got, want, path)
        finally:
            server.shutdown()
            server.server_close()


class ApiLimitAckNarrationTests(unittest.TestCase):
    """429 cooldown/key rotation/cache, ack, step narration, live speed."""

    @classmethod
    def setUpClass(cls):
        cls.html = read_index()

    def test_multiple_keys_rotate_on_429(self):
        for marker in ("function geminiKeys", "split(/[\\s,;]+/)",
                       "geminiKeyOrder", "markGeminiCooldown",
                       "aronic-gemini-cooldowns",
                       "aronic-gemini-key-index",
                       "res.status === 429", "retry-after",
                       "GEMINI_COOLDOWN_MS", "geminiAvailable",
                       'placeholder="Key, key, key"'):
            self.assertIn(marker, self.html)

    def test_429_switches_silently_note_once(self):
        for marker in ("noteGeminiLimitOnce", "geminiLimitNoteAt",
                       "Limit aa gayi hai Malik",
                       "dimagh local par hai",
                       "awaz Asad se chalegi",
                       "limit cooldown par hai"):
            self.assertIn(marker, self.html)
        # Cooldown mein effectiveBrain local — bar bar Gemini call nahi
        self.assertIn("return geminiAvailable() ? \"gemini\" : \"ollama\"",
                      self.html)

    def test_reply_and_tts_cache_common_phrases(self):
        for marker in ("geminiReplyCacheGet", "geminiReplyCacheSet",
                       "aronic-gemini-reply-cache", "COMMON_PHRASE_RE",
                       "ttsAudioCache", "ttsCacheGet", "ttsCacheSet",
                       "prewarmAckVoice"):
            self.assertIn(marker, self.html)

    def test_tokens_reduced(self):
        for marker in ("history.slice(-4)", "maxOutputTokens: liveMode ? 160",
                       "fastMode ? 220 : 400", "num_predict:140"):
            self.assertIn(marker, self.html)

    def test_acknowledgement_before_task(self):
        for marker in ('ACK_PHRASE = "Abhi kar ke deta hon Malik."',
                       "function acknowledgeCommand",
                       "Sun liya Malik. ",
                       '{voice:"ur-PK-AsadNeural", cache:true, priority:true}',
                       "acknowledgeCommand(voiceHeard); await executePcAction(pcCmd)",
                       "reportTaskDone"):
            self.assertIn(marker, self.html)

    def test_step_narration_voice_and_chat(self):
        for marker in ("function narrateStep", "function pcActionSteps",
                       "Browser khol raha hon, saamne dekho.",
                       "Video chal gayi hai, saamne dekho.",
                       "Desktop app khol raha hon, saamne dekho.",
                       "Message saamne type karke bhej raha hon",
                       "Message bhej diya hai.",
                       "Mausam aur aaj ke reminder dekh raha hon.",
                       "Khabrain la raha hon."):
            self.assertIn(marker, self.html)

    def test_live_faster(self):
        for marker in ("gemini-2.5-flash-lite",
                       "silenceMs = (liveMode && liveConversation) ? 450 : 800",
                       'liveConversation) ? "base"',
                       "LIVE MODE: jawab sirf 1-2 chhote jumlay",
                       "scheduleLiveListening(150)",
                       "prewarmAckVoice();",
                       "Parallel: transcribe ke saath"):
            self.assertIn(marker, self.html)
        brain = self.html.split("GEMINI_BRAIN_MODELS")[1][:120]
        self.assertLess(brain.index("gemini-2.5-flash-lite"),
                        brain.index('"gemini-2.5-flash"'))


class VoiceOptionsTests(unittest.TestCase):
    """Zyada Urdu awazein, test-play, talafuz preprocessing."""

    @classmethod
    def setUpClass(cls):
        cls.html = read_index()

    def test_server_whitelist_all_voices(self):
        for voice in ("ur-PK-AsadNeural", "ur-PK-UzmaNeural",
                      "ur-IN-GulNeural", "ur-IN-SalmanNeural",
                      "hi-IN-SwaraNeural", "hi-IN-MadhurNeural"):
            self.assertIn(voice, aronic.NEURAL_VOICES)
        self.assertEqual(aronic.DEFAULT_VOICE, "ur-PK-AsadNeural")
        with self.assertRaises(ValueError):
            aronic.synthesize("salaam", "en-US-AriaNeural")

    def test_picker_options_and_test_play(self):
        for marker in ('value="ur-IN-GulNeural">Gul',
                       'value="ur-IN-SalmanNeural">Salman',
                       'value="hi-IN-SwaraNeural">Swara',
                       'value="hi-IN-MadhurNeural">Madhur',
                       'value="ur-PK-UzmaNeural">Uzma ★',
                       'id="testVoice"', "▶ Suno",
                       '$("testVoice").onclick'):
            self.assertIn(marker, self.html)

    def test_tts_preprocessing_server(self):
        out = aronic.prepare_tts_text(
            "ARONIC: WhatsApp par API ka PIN bhejo; main abhi hon "
            "https://example.com ✅")
        self.assertIn("Aronic, Whats App", out)
        self.assertIn("A P I", out)
        self.assertIn("hoon", out)
        self.assertNotIn("example.com", out)
        self.assertNotIn(";", out)

    def test_tts_preprocessing_client(self):
        for marker in ("function prepareTtsText", "Whats App",
                       "You Tube", "giga byte",
                       "const clean = prepareTtsText(text);"):
            self.assertIn(marker, self.html)

    def test_gemini_voices_grouped_picker(self):
        for marker in ('<optgroup label="Urdu">',
                       '<optgroup label="Hindi">',
                       '<optgroup label="Cloud">',
                       'value="gemini-charon">Charon',
                       'value="gemini-puck">Puck',
                       'value="gemini-kore">Kore',
                       'value="gemini-fenrir">Fenrir',
                       'value="gemini-aoede">Aoede',
                       "GEMINI_VOICES", "GEMINI_VOICES[voice]"):
            self.assertIn(marker, self.html)

    def test_all_urdu_edge_voices_present(self):
        # edge-tts ki tamam Urdu awazein: ur-PK Asad/Uzma, ur-IN Gul/Salman
        for voice in ("ur-PK-AsadNeural", "ur-PK-UzmaNeural",
                      "ur-IN-GulNeural", "ur-IN-SalmanNeural"):
            self.assertIn(voice, aronic.NEURAL_VOICES)
            self.assertIn('value="%s"' % voice, self.html)


class UrduVoiceDetectorTests(unittest.TestCase):
    """Urdu voice detector: ur-PK + Whisper race, echo, silent retry."""

    @classmethod
    def setUpClass(cls):
        cls.html = read_index()

    def test_browser_urpk_primary_with_whisper_race(self):
        for marker in ("startVoiceRaceListening", "startBrowserRace",
                       "startWhisperRace", "recordWhisperOnce",
                       'rec.lang = (liveMode && liveConversation) ? "ur-PK"',
                       "rec.interimResults = true",
                       "rec.maxAlternatives = 5",
                       "showInterimTranscript",
                       '"Sun raha hoon: "',
                       "isGoodTranscript(text, confidence)",
                       "acceptVoiceTranscript(text)"):
            self.assertIn(marker, self.html)
        # Live ab sirf Whisper par nahi — race chalti hai
        live = self.html.split("async function startLiveListening")[1][:500]
        self.assertIn('startVoiceRaceListening({source:"live"})', live)

    def test_echo_back_heard_then_execute(self):
        for marker in ("function echoBackPhrase",
                       '"Malik, aap ne kaha: "',
                       '". Abhi kar ke deta hon."',
                       "acknowledgeCommand(voiceHeard)",
                       "pendingVoiceHeard = heard",
                       "const voiceHeard = pendingVoiceHeard"):
            self.assertIn(marker, self.html)

    def test_never_says_dobara_bolo_silent_retry_best_guess(self):
        self.assertNotIn('enqueueSpeech("Saaf nahi suna', self.html)
        self.assertNotIn("Saaf nahi suna — qareeb se dobara bolo", self.html)
        for marker in ("handleVoiceRaceFailure",
                       "liveEmptyRetries < 2",
                       '"Phir sun raha hoon Malik…"',
                       "bestTranscript(voiceGuessCandidates)",
                       "scheduleLiveListening(1800)"):
            self.assertIn(marker, self.html)

    def test_mic_gain_and_noise_settings(self):
        for marker in ("echoCancellation: true", "noiseSuppression: true",
                       "autoGainControl: true", "sampleRate: {ideal: 48000}",
                       "gain.gain.value = 2.2", "rms > 0.016"):
            self.assertIn(marker, self.html)

    def test_fuzzy_urdu_commands_in_node(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node nahi hai")
        helpers = self.html.split("const ACK_PHRASE")[1]
        helpers = "const ACK_PHRASE" + helpers.split("/* Har step bol kar")[0]
        cases = r'''
const out = {};
for (const c of ["یوٹیوب پر گانا چلاؤ", "واٹس ایپ کھولو", "آواز کم کرو",
                 "yutube par gana chalado", "awaj barhado", "salaam",
                 "hmm", ""])
  out[c] = [fuzzyNormalizeCommand(c), isGoodTranscript(c),
            isGoodTranscript(c, 0.1)];
out.echo = echoBackPhrase("youtube par gana chalao.");
out.best = bestTranscript([{text:"hmm"},
  {text:"gana chalao", confidence:0.2}, {text:""}]);
console.log(JSON.stringify(out));
'''
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", encoding="utf-8", delete=False) as f:
            f.write(helpers + cases)
            path = f.name
        try:
            res = subprocess.run([node, path], capture_output=True,
                                 text=True, timeout=30)
        finally:
            os.unlink(path)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertEqual(out["یوٹیوب پر گانا چلاؤ"][0],
                         "youtube par gana chalao")
        self.assertEqual(out["واٹس ایپ کھولو"][0], "whatsapp kholo")
        self.assertEqual(out["آواز کم کرو"][0], "awaz kam karo")
        self.assertIn("youtube", out["yutube par gana chalado"][0])
        self.assertIn("awaz barha", out["awaj barhado"][0])
        # Aadha/ek lafz bhi qabool, shor aur khaali nahi
        self.assertTrue(out["salaam"][1])
        self.assertTrue(out["salaam"][2])  # kam confidence par bhi
        self.assertFalse(out["hmm"][1])
        self.assertFalse(out[""][1])
        self.assertEqual(
            out["echo"],
            "Malik, aap ne kaha: youtube par gana chalao. "
            "Abhi kar ke deta hon.")
        self.assertEqual(out["best"], "gana chalao")

    def test_whisper_thresholds_accept_partial(self):
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("numpy nahi hai")
        seen = {}

        class Seg:
            text = "gana chalao"
            avg_logprob = -1.4
            no_speech_prob = 0.6

        class FakeModel:
            def transcribe(self, audio, **kwargs):
                seen.update(kwargs)
                return [Seg()], None

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(16000)
            wav.writeframes(b"\x00\x10" * 4000)
        with mock.patch.object(aronic, "_load_whisper",
                               return_value=FakeModel()):
            text = aronic.transcribe_audio(buf.getvalue(), ".wav", "base")
        self.assertEqual(text, "gana chalao")
        self.assertEqual(seen["vad_parameters"]["threshold"], 0.25)
        self.assertEqual(seen["no_speech_threshold"], 0.7)
        self.assertEqual(seen["log_prob_threshold"], -1.8)


class OpenSourceVoiceDetectorTests(unittest.TestCase):
    """Silero VAD + openWakeWord — dono optional, fallback pakka."""

    def test_silero_trim_keeps_only_speech(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy nahi hai")
        samples = np.zeros(48000, dtype=np.float32)
        samples[16000:32000] = 0.5  # beech mein ek second boli hui awaz
        with mock.patch.object(aronic, "silero_vad_available",
                               return_value=True), \
             mock.patch.object(aronic, "_load_silero_vad",
                               return_value=object()), \
             mock.patch.object(
                 aronic, "_silero_speech_timestamps",
                 return_value=[{"start": 14400, "end": 33600}]):
            trimmed = aronic.trim_speech_silero(samples)
        self.assertEqual(len(trimmed), 19200)
        self.assertGreater(float(np.max(np.abs(trimmed))), 0.4)

    def test_silero_unavailable_or_error_keeps_original(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy nahi hai")
        samples = (np.ones(48000, dtype=np.float32) * 0.3)
        # Package na ho
        with mock.patch.object(aronic, "silero_vad_available",
                               return_value=False):
            self.assertEqual(len(aronic.trim_speech_silero(samples)), 48000)
        # Model load fail
        with mock.patch.object(aronic, "silero_vad_available",
                               return_value=True), \
             mock.patch.object(aronic, "_load_silero_vad",
                               return_value=None):
            self.assertEqual(len(aronic.trim_speech_silero(samples)), 48000)
        # Speech bilkul na mile tab bhi asal audio (best guess)
        with mock.patch.object(aronic, "silero_vad_available",
                               return_value=True), \
             mock.patch.object(aronic, "_load_silero_vad",
                               return_value=object()), \
             mock.patch.object(aronic, "_silero_speech_timestamps",
                               return_value=[]):
            self.assertEqual(len(aronic.trim_speech_silero(samples)), 48000)

    def test_openwakeword_needs_custom_model_else_browser(self):
        # Model file na ho to available nahi — browser wake hi rasta hai
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ARONIC_WAKE_MODEL", None)
            with mock.patch.object(aronic, "wake_model_path",
                                   return_value=""):
                self.assertFalse(aronic.openwakeword_available())
                self.assertIsNone(aronic.detect_wake_word([0.0] * 16000))

    def test_openwakeword_detect_with_mock_model(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy nahi hai")

        class FakeWake:
            def reset(self):
                pass

            def predict(self, frame):
                return {"aronic": 0.9 if np.max(np.abs(frame)) > 1000
                        else 0.1}

        loud = np.ones(16000, dtype=np.float32) * 0.8
        quiet = np.zeros(16000, dtype=np.float32)
        with mock.patch.object(aronic, "openwakeword_available",
                               return_value=True), \
             mock.patch.object(aronic, "_load_openwakeword",
                               return_value=FakeWake()):
            self.assertTrue(aronic.detect_wake_word(loud)["wake"])
            self.assertFalse(aronic.detect_wake_word(quiet)["wake"])

    def test_wake_check_endpoint_falls_back_to_browser(self):
        server = aronic.make_server(0)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wav:
                wav.setnchannels(1); wav.setsampwidth(2)
                wav.setframerate(16000)
                wav.writeframes(b"\x00\x00" * 8000)
            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/wake-check" % port,
                data=buf.getvalue(),
                headers={"Content-Type": "audio/wav"})
            with mock.patch.object(aronic, "openwakeword_available",
                                   return_value=False):
                with urllib.request.urlopen(req, timeout=5) as res:
                    data = json.loads(res.read().decode("utf-8"))
            self.assertFalse(data["available"])
            self.assertEqual(data["engine"], "browser")
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/api/status" % port,
                    timeout=5) as res:
                status = json.loads(res.read().decode("utf-8"))
            self.assertIn("silero_vad_available", status)
            self.assertIn("openwakeword_available", status)
        finally:
            server.shutdown()
            server.server_close()

    def test_bats_install_optional_non_fatal(self):
        for name in ("START-ARONIC.bat", "BUILD-APP.bat"):
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                bat = f.read()
            self.assertIn("silero-vad", bat, name)
            self.assertIn("openwakeword", bat, name)
        with open(os.path.join(HERE, "START-ARONIC.bat"),
                  encoding="utf-8") as f:
            start = f.read()
        # Pooch kar, default NAHI, fail ho to bhi ARONIC chalta hai
        self.assertIn("choice /c YN /t 8 /d N", start)
        with open(os.path.join(HERE, "requirements.txt"),
                  encoding="utf-8") as f:
            req = f.read()
        self.assertIn("# silero-vad", req)
        self.assertIn("# openwakeword", req)

    def test_client_uses_wake_check_only_when_available(self):
        html = read_index()
        for marker in ("checkWakeWord", '"/api/wake-check"',
                       "serverStatus.openwakeword_available",
                       "Sunna: Tayyar"):
            self.assertIn(marker, html)


class GeminiLiveTests(unittest.TestCase):
    """Gemini Live speech-to-speech — mock WebSocket se asal flow."""

    @classmethod
    def setUpClass(cls):
        cls.html = read_index()

    def test_live_protocol_markers(self):
        for marker in (
                'id="geminiLiveToggle"',
                "gemini-live-1",
                "gemini-2.5-flash-native-audio-latest",
                "geminiLiveQuickCloses",
                "BidiGenerateContent?key=",
                "wss://generativelanguage.googleapis.com/ws/",
                'responseModalities:["AUDIO"]',
                "inputAudioTranscription:{}",
                "outputAudioTranscription:{}",
                "automaticActivityDetection",
                "START_SENSITIVITY_LOW",
                "START_OF_ACTIVITY_INTERRUPTS",
                '"audio/pcm;rate=16000"',
                "createBuffer(1, samples.length, 24000)",
                "sc.interrupted",
                "geminiLiveFlushPlayback",
                "AudioWorkletNode",
                "createScriptProcessor(2048, 1, 1)",
                "Malik, aap ne kaha:",
                "Abhi kar ke deta hon",
                "geminiLiveMaybeCommand",
                "geminiLiveFallbackToOldLive",
                'localStorage.getItem("aronic-gemini-live") !== "0"',
                "prewarmGeminiLive",
                "geminiLiveParkWarm",
                "geminiLiveStartKeepAlive",
                "silenceDurationMs:500",
                "Ji Malik, abhi karta hon"):
            self.assertIn(marker, self.html)
        # Default ON sirf key ke saath
        wanted = self.html.split("function geminiLiveWanted")[1][:220]
        self.assertIn("hasGeminiKey()", wanted)
        # Live on karne par Gemini Live pehle
        live = self.html.split("async function setLiveMode")[1][:700]
        self.assertIn("geminiLiveWanted()", live)
        self.assertIn("startGeminiLive()", live)

    def test_existing_pipeline_latency_reduced(self):
        for marker in ("thinkingBudget:0",
                       "spokenBuffer.length > 70",
                       "m[1].trim().length >= 8",
                       "prefetchSpeech(speechQueue[0])",
                       "? 450 : 800",
                       "? 500 : 900"):
            self.assertIn(marker, self.html)

    def test_gemini_live_mock_websocket_flow(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node nahi hai")
        module = self.html.split(
            "/* ---------- Gemini Live")[1].split(
            "/* ---------- chat ---------- */")[0]
        module = "/* ---------- Gemini Live" + module
        harness = r'''
const out = {sent:[], msgs:[], executed:[], started:0, stopped:0};
const store = new Map();
const localStorage = {
  getItem:k => store.has(k) ? store.get(k) : null,
  setItem:(k,v) => store.set(k, String(v)),
  removeItem:k => store.delete(k)};
const els = {};
const $ = id => els[id] || (els[id] = {textContent:"", value:"gemini-charon",
  classList:{toggle(){}}, setAttribute(){}, style:{}});
let liveMode = true, liveConversation = false, roomMode = false;
let speakReplies = true, geminiLiveActive = false;
let history = [], turnTiming = {};
const GEMINI_LIVE_MODELS = ["gemini-live-1",
                "gemini-2.5-flash-native-audio-latest",
                "geminiLiveQuickCloses",
  "gemini-live-1"];
const GEMINI_VOICES = {"gemini-charon":"Charon"};
const MIC_CONSTRAINTS = {echoCancellation:true};
function hasGeminiKey(){ return true; }
function geminiKeyOrder(){ return [{key:"TESTKEY", index:0}]; }
function geminiModelOrder(models){ return [...models]; }
function rememberGeminiModel(k,m){ out.remembered = m; }
function markGeminiCooldown(){ out.cooldown = true; }
function noteGeminiLimitOnce(){}
function systemPrompt(){ return "Roman Urdu assistant."; }
function memoryLine(){ return ""; }
function addMsg(who, text){
  const div = {who, childNodes:[null, {textContent:text}]};
  out.msgs.push(div); return div;
}
function setCoreState(state){ (out.coreStates = out.coreStates || []).push(state); }
function setRoomStatus(t){ out.roomStatus = t; }
function showInterimTranscript(t){ out.interim = t; }
function setMicMeter(){}
function renderTiming(){}
function setSpeed(){}
function pauseRoomListening(){}
function stopVoiceRace(){}
function stopSpeaking(){}
function setRoomMode(){ out.fallbackRoom = true; }
function scheduleLiveListening(){ out.fallbackLive = true; }
function fuzzyNormalizeCommand(t){ return t.toLowerCase().trim(); }
function parseDailyCommand(){ return null; }
function parsePcCommand(t){
  return t.includes("youtube")
    ? {action:"youtube_search", params:{query:"gana"}, label:"YouTube"}
    : null;
}
function confirmPcAction(){}
function executePcAction(cmd){ out.executed.push(cmd.action); }
function learnFrom(){ return ""; }
const startedSources = [];
class FakeAudioContext {
  constructor(opts){ this.sampleRate = (opts && opts.sampleRate) || 48000;
    this.currentTime = 0; this.state = "running"; this.destination = {};
    FakeAudioContext.instances.push(this); }
  async resume(){} async close(){}
  createMediaStreamSource(){ return {connect(){}}; }
  createScriptProcessor(){ this.processor = {connect(){},
    onaudioprocess:null}; return this.processor; }
  createGain(){ return {gain:{value:1}, connect(){}}; }
  createBuffer(ch, len, rate){ return {duration:len/rate,
    getChannelData:() => new Float32Array(len)}; }
  createBufferSource(){ const src = {buffer:null, connect(){},
    start(){ out.started++; startedSources.push(src); },
    stop(){ out.stopped++; }}; return src; }
}
FakeAudioContext.instances = [];
const window = globalThis;
window.AudioContext = FakeAudioContext;
const navigator = {mediaDevices:{getUserMedia: async () =>
  ({getTracks:() => [{stop(){}}]})}};
class WebSocket {
  static OPEN = 1;
  constructor(url){ this.url = url; this.readyState = 1;
    this.sent = []; WebSocket.instances.push(this); }
  send(data){ this.sent.push(JSON.parse(data)); out.sent.push(JSON.parse(data)); }
  close(){ this.readyState = 3; }
}
WebSocket.instances = [];
'''
        cases = r'''
(async () => {
  const t0 = Date.now();
  const warmP = prewarmGeminiLive();
  await new Promise(r => setTimeout(r, 30));
  const ws = WebSocket.instances[0];
  out.url = ws.url;
  ws.onopen();
  out.setup = ws.sent[0].setup;
  await ws.onmessage({data: JSON.stringify({setupComplete:{}})});
  out.warmReady = await warmP;
  out.activeBeforeLive = geminiLiveActive;
  out.sentAfterWarm = ws.sent.length;
  const p = startGeminiLive();
  out.active = await p;
  out.startMs = Date.now() - t0;
  out.wsCount = WebSocket.instances.length;
  out.greeting = ws.sent[1];
  // Mic samples bhejo (48kHz -> 16kHz PCM)
  const micCtx = FakeAudioContext.instances[0];
  const samples = new Float32Array(4096).fill(0.25);
  micCtx.processor.onaudioprocess(
    {inputBuffer:{getChannelData:() => samples}});
  out.audioMsg = ws.sent[ws.sent.length - 1];
  // Server: user transcript + jawab transcript + audio chunk
  const pcm = Buffer.alloc(4800);
  for(let i = 0; i < 2400; i++) pcm.writeInt16LE(8000, i * 2);
  await ws.onmessage({data: JSON.stringify({serverContent:{
    inputTranscription:{text:"youtube par gana chalao"}}})});
  await ws.onmessage({data: JSON.stringify({serverContent:{
    outputTranscription:{text:"Ji Malik, abhi karta hon."},
    modelTurn:{parts:[{inlineData:{data:pcm.toString("base64"),
      mimeType:"audio/pcm;rate=24000"}}]}}})});
  out.userShown = out.msgs.some(m => m.who === "user" &&
    m.childNodes[1].textContent.includes("youtube"));
  out.botShown = out.msgs.some(m => m.who === "bot" &&
    m.childNodes[1].textContent.includes("abhi karta hon"));
  // Tail truncation fix: turnComplete playback khatam honay se
  // pehle aye to flush nahi, 300ms khamoshi tail schedule ho
  const stoppedBeforeTail = out.stopped;
  await ws.onmessage({data: JSON.stringify(
    {serverContent:{turnComplete:true}})});
  out.tailStopped = out.stopped - stoppedBeforeTail;
  out.tailNextPlayAt = geminiLiveNextPlayAt;
  out.tailSources = geminiLiveSources.length;
  out.tailMs = Math.round(geminiLiveTailUntil - performance.now());
  // Report tail ke doran nahi jayegi (awaz kaat deti thi)
  const sentBeforeReport = ws.sent.length;
  geminiLiveReportDone("test");
  out.reportSentDuringTail = ws.sent.length - sentBeforeReport;
  // Late chunk turnComplete ke baad: tail cancel karke chunk
  // schedule, phir tail dobara — chunk katta nahi
  const startedBeforeLate = out.started;
  await ws.onmessage({data: JSON.stringify({serverContent:{
    modelTurn:{parts:[{inlineData:{data:pcm.toString("base64"),
      mimeType:"audio/pcm;rate=24000"}}]}}})});
  out.lateChunkStarted = out.started - startedBeforeLate;
  out.lateNextPlayAt = geminiLiveNextPlayAt;
  out.lateSources = geminiLiveSources.length; out.lateTurnDone = geminiLiveTurnDone; out.lateTail = !!geminiLiveTailSource; out.lateTailStart = geminiLiveTailStartAt;
  // Tail ke doran echo interrupted: flush nahi hona chahiye
  const stoppedBeforeEcho = out.stopped;
  await ws.onmessage({data: JSON.stringify(
    {serverContent:{interrupted:true}})});
  out.echoStopped = out.stopped - stoppedBeforeEcho;
  out.sourcesAfterEcho = geminiLiveSources.length;
  // Playback + tail asal mein khatam: report ab jaye, listening
  for(const src of [...geminiLiveSources])
    if(src.onended) src.onended();
  out.sourcesAfterEnd = geminiLiveSources.length;
  out.reportSentAfterTail = ws.sent.length - sentBeforeReport;
  out.lastCoreState = out.coreStates[out.coreStates.length - 1];
  // Naya jawab chal raha ho to asal barge-in ab bhi flush kare
  await ws.onmessage({data: JSON.stringify({serverContent:{
    outputTranscription:{text:"Ek aur jawab."},
    modelTurn:{parts:[{inlineData:{data:pcm.toString("base64"),
      mimeType:"audio/pcm;rate=24000"}}]}}})});
  const stoppedBeforeBarge = out.stopped;
  await ws.onmessage({data: JSON.stringify(
    {serverContent:{interrupted:true}})});
  out.bargeStopped = out.stopped - stoppedBeforeBarge;
  await new Promise(r => setTimeout(r, 160));
  out.executedAfterInterrupt = [...out.executed];
  await p;
  console.log(JSON.stringify(out, (k,v) => k === "msgs" ? undefined : v));
})().catch(e => { console.error(e); process.exit(1); });
'''
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", encoding="utf-8", delete=False) as f:
            f.write(harness + module + cases)
            path = f.name
        try:
            res = subprocess.run([node, path], capture_output=True,
                                 text=True, timeout=30)
        finally:
            os.unlink(path)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertIn("BidiGenerateContent?key=TESTKEY", out["url"])
        setup = out["setup"]
        self.assertEqual(
            setup["model"],
            "models/gemini-live-1")
        self.assertEqual(
            setup["generationConfig"]["responseModalities"], ["AUDIO"])
        self.assertEqual(
            setup["generationConfig"]["speechConfig"]["voiceConfig"]
            ["prebuiltVoiceConfig"]["voiceName"], "Charon")
        self.assertIn("inputAudioTranscription", setup)
        self.assertIn("outputAudioTranscription", setup)
        vad = setup["realtimeInputConfig"]["automaticActivityDetection"]
        self.assertEqual(vad["startOfSpeechSensitivity"],
                         "START_SENSITIVITY_LOW")
        self.assertIn("Roman Urdu",
                      setup["systemInstruction"]["parts"][0]["text"])
        instruction = setup["systemInstruction"]["parts"][0]["text"]
        self.assertIn("Ji Malik, abhi karta hon", instruction)
        self.assertNotIn("aap ne kaha", instruction)
        # Awaz katne ka fix: 12 alfaaz ki sakht hadd nahi, mukammal
        # jumlay, jitter buffer, goonj gate, keepalive sirf idle
        self.assertNotIn("12 alfaaz", instruction)
        self.assertIn("mukammal jumlay", instruction)
        for marker in ("now + 0.1", "now + 0.08",
                       "rms < (geminiLiveTurnDone ? 0.12 : 0.07)",
                       "if(geminiLiveActive || geminiLivePlaybackBusy()) return;",
                       "GEMINI_LIVE_TAIL_MS = 300",
                       "geminiLiveScheduleTail",
                       "sc.generationComplete || sc.turnComplete",
                       "maxOutputTokens:400"):
            self.assertIn(marker, self.html)
        self.assertEqual(vad["silenceDurationMs"], 500)
        # Pre-warm: session tayyar, mic/active abhi nahi, salaam
        # wala extra turn bhi nahi; Live start wohi socket reuse
        self.assertTrue(out["warmReady"])
        self.assertFalse(out["activeBeforeLive"])
        self.assertEqual(out["sentAfterWarm"], 1)
        self.assertTrue(out["active"])
        self.assertEqual(out["wsCount"], 1)
        self.assertLess(out["startMs"], 1000)
        self.assertNotIn("greeting", out)
        audio = out["audioMsg"]["realtimeInput"]["audio"]
        self.assertEqual(audio["mimeType"], "audio/pcm;rate=16000")
        # 4096 samples @48k -> ~1365 samples @16k -> 2730 bytes PCM
        import base64 as b64mod
        self.assertAlmostEqual(len(b64mod.b64decode(audio["data"])),
                               2730, delta=4)
        self.assertTrue(out["userShown"])
        self.assertTrue(out["botShown"])
        self.assertGreaterEqual(out["started"], 1)   # jawab baja
        # Tail: turnComplete par flush nahi, 300ms tail schedule
        # (chunk 0.1s @0.1 jitter + 0.3 tail = nextPlayAt 0.5)
        self.assertEqual(out["tailStopped"], 0)
        self.assertAlmostEqual(out["tailNextPlayAt"], 0.5, places=6)
        self.assertEqual(out["tailSources"], 2)  # chunk + tail
        self.assertGreater(out["tailMs"], 400)
        self.assertEqual(out["reportSentDuringTail"], 0)
        # Late chunk: chunk + naya tail start, nextPlayAt 0.6
        self.assertEqual(out["lateChunkStarted"], 2, out)
        self.assertAlmostEqual(out["lateNextPlayAt"], 0.6, places=6)
        self.assertEqual(out["lateSources"], 3)
        # Echo interrupted tail mein flush nahi karta
        self.assertEqual(out["echoStopped"], 0)
        self.assertEqual(out["sourcesAfterEcho"], 3)
        # Playback khatam honay ke baad hi report + listening
        self.assertEqual(out["sourcesAfterEnd"], 0)
        self.assertEqual(out["reportSentAfterTail"], 1)
        self.assertEqual(out["lastCoreState"], "listening")
        # Asal barge-in (naya jawab chal raha) ab bhi band karta hai
        self.assertGreaterEqual(out["bargeStopped"], 1)
        self.assertIn("youtube_search", out["executedAfterInterrupt"])

    def test_gemini_live_fallback_when_ws_fails(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node nahi hai")
        module = self.html.split(
            "/* ---------- Gemini Live")[1].split(
            "/* ---------- chat ---------- */")[0]
        module = "/* ---------- Gemini Live" + module
        harness = r'''
const out = {msgs:[], modelsTried:[]};
const store = new Map();
const localStorage = {getItem:k => store.get(k) || null,
  setItem:(k,v) => store.set(k, String(v)), removeItem:k => store.delete(k)};
const els = {};
const $ = id => els[id] || (els[id] = {textContent:"",
  value:"gemini-charon", classList:{toggle(){}}, setAttribute(){}});
let liveMode = true, liveConversation = false, roomMode = true;
let speakReplies = true, geminiLiveActive = false;
let history = [], turnTiming = {};
const GEMINI_LIVE_MODELS = ["model-a", "model-b"];
const GEMINI_VOICES = {"gemini-charon":"Charon"};
const MIC_CONSTRAINTS = {};
function hasGeminiKey(){ return true; }
function geminiKeyOrder(){ return [{key:"K", index:0}]; }
function geminiModelOrder(m){ return [...m]; }
function rememberGeminiModel(){}
function markGeminiCooldown(){ out.cooldown = true; }
function noteGeminiLimitOnce(){}
function systemPrompt(){ return "x"; }
function memoryLine(){ return ""; }
function addMsg(who, text){ out.msgs.push(text);
  return {childNodes:[null,{textContent:text}]}; }
function setCoreState(){}
function setRoomStatus(){}
function showInterimTranscript(){}
function setMicMeter(){}
function renderTiming(){}
function setSpeed(){}
function pauseRoomListening(){}
function stopVoiceRace(){}
function stopSpeaking(){}
function setRoomMode(){ out.fallbackRoom = true; }
function scheduleLiveListening(){ out.fallbackLive = true; }
function fuzzyNormalizeCommand(t){ return t; }
function parseDailyCommand(){ return null; }
function parsePcCommand(){ return null; }
function confirmPcAction(){}
function executePcAction(){}
function learnFrom(){ return ""; }
class FakeAudioContext {
  constructor(){ this.sampleRate = 48000; this.currentTime = 0;
    this.state = "running"; this.destination = {}; }
  async resume(){} async close(){}
  createMediaStreamSource(){ return {connect(){}}; }
  createScriptProcessor(){ return {connect(){}, onaudioprocess:null}; }
  createGain(){ return {gain:{value:1}, connect(){}}; }
}
const window = globalThis;
window.AudioContext = FakeAudioContext;
const navigator = {mediaDevices:{getUserMedia: async () =>
  ({getTracks:() => [{stop(){}}]})}};
class WebSocket {
  static OPEN = 1;
  constructor(url){ this.readyState = 1; WebSocket.instances.push(this); }
  send(data){ const m = JSON.parse(data);
    if(m.setup) out.modelsTried.push(m.setup.model); }
  close(){ this.readyState = 3; }
}
WebSocket.instances = [];
'''
        cases = r'''
(async () => {
  const p = startGeminiLive();
  for(let i = 0; i < 40; i++){
    await new Promise(r => setTimeout(r, 20));
    for(const ws of WebSocket.instances)
      if(ws.readyState === 1 && ws.onopen){
        const open = ws.onopen; ws.onopen = null; open();
        if(ws.onerror) ws.onerror(new Error("fail"));
      }
  }
  out.result = await p;
  out.active = geminiLiveActive;
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
'''
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", encoding="utf-8", delete=False) as f:
            f.write(harness + module + cases)
            path = f.name
        try:
            res = subprocess.run([node, path], capture_output=True,
                                 text=True, timeout=30)
        finally:
            os.unlink(path)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        # Network error par har model try karna aur key ko bina
        # wajah cooldown par dalna purani susti thi
        self.assertEqual(out["modelsTried"], ["models/model-a"])
        self.assertFalse(out["result"])
        self.assertFalse(out["active"])
        self.assertFalse(out.get("cooldown"))
        # Sach bata kar purana Live rasta
        self.assertTrue(any("purana Live rasta" in m
                            for m in out["msgs"]))
        self.assertTrue(out.get("fallbackLive") or
                        out.get("fallbackRoom"))



class AuditFixRegressionTests(unittest.TestCase):
    """Live/hearing/speed + keys persistence + interface + bats audit."""

    @classmethod
    def setUpClass(cls):
        cls.html = read_index()

    def test_host_origin_guard_blocks_rebinding(self):
        self.assertTrue(aronic._host_allowed("127.0.0.1:8765", False))
        self.assertTrue(aronic._host_allowed("localhost:8765", False))
        self.assertFalse(aronic._host_allowed("evil.example.com", False))
        self.assertFalse(aronic._host_allowed("evil.example.com", True))
        self.assertTrue(aronic._host_allowed("192.168.1.5:8765", True))
        self.assertFalse(aronic._host_allowed("8.8.8.8:8765", True))
        server = aronic.make_server(0)
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever,
                         daemon=True).start()
        try:
            for headers in ({"Host": "evil.example.com"},
                            {"Origin": "https://evil.example.com"}):
                req = urllib.request.Request(
                    "http://127.0.0.1:%d/api/settings-backup" % port,
                    headers=headers)
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(req, timeout=5)
                self.assertEqual(cm.exception.code, 403)
            req = urllib.request.Request(
                "http://127.0.0.1:%d/aronic.py" % port, method="HEAD")
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(cm.exception.code, 404)
        finally:
            server.shutdown(); server.server_close()

    def test_duplicate_port_bind_fails(self):
        server = aronic.make_server(0)
        try:
            with self.assertRaises(OSError):
                aronic.make_server(server.server_address[1])
        finally:
            server.server_close()

    def test_settings_backup_oversize_and_bad_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "settings.json")
            aronic.save_settings_backup(
                {"aronic-memory-v1": '{"name":"Malik"}'}, path=path)
            # Adhoora JSON banane wali kaat nahi: bari value chhoro,
            # purani sahi value mehfooz rahe; ghalat type bhi na jaye
            aronic.save_settings_backup(
                {"aronic-memory-v1": "x" * 200001,
                 "aronic-gemini-key": None,
                 "aronic-mode": 123}, path=path)
            loaded = aronic.load_settings_backup(path)
            self.assertEqual(loaded["aronic-memory-v1"],
                             '{"name":"Malik"}')
            self.assertNotIn("aronic-gemini-key", loaded)
            self.assertNotIn("aronic-mode", loaded)

    def test_visual_log_not_in_repo_folder(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("APPDATA", None)
            os.environ.pop("ARONIC_VISUAL_LOG", None)
            self.assertNotEqual(
                os.path.dirname(aronic._visual_log_path()), HERE)

    def test_transcribe_accepts_good_text_without_retry(self):
        calls = []

        class Seg:
            text = "youtube par gana chalao"
            avg_logprob = -2.5
            no_speech_prob = 0.2

        class Model:
            def transcribe(self, audio, language=None, **kw):
                calls.append(language)
                return [Seg()], None

        with mock.patch.object(aronic, "_load_whisper",
                               return_value=Model()):
            text = aronic.transcribe_audio(b"RIFFfake", ".wav")
        self.assertEqual(text, "youtube par gana chalao")
        self.assertEqual(calls, ["ur"])  # 3 zubaanen dobara nahi

    def test_js_audit_markers(self):
        for marker in ("fetchWithTimeout", "geminiLiveGen",
                       "geminiLiveFailKind", "sessionResumption",
                       "storedObject", "storedArray",
                       "_backupReady", "renderLiveToggle();\nsetMode",
                       "aronic-speak", "aronic-voice-lang",
                       "aronic-model", "makeSpeechBlob",
                       "URL.revokeObjectURL", "pushHistory",
                       "partialReply", "roomWhisperOn = true",
                       "resumeRoomListening(); // roomPaused",
                       "id:f.path", 'hr = 0'):
            self.assertIn(marker, self.html, marker)

    def test_bats_exe_lean_and_autostart(self):
        def read(name):
            with open(os.path.join(HERE, name),
                      encoding="utf-8") as f:
                return f.read()
        build = read("BUILD-APP.bat")
        self.assertIn("--exclude-module torch", build)
        self.assertIn("--clean --noconfirm", build)
        self.assertNotIn("pip install -q silero-vad", build)
        self.assertIn("where ollama", read("START-ARONIC.bat"))
        self.assertIn("ARONIC AI.lnk", read("REMOVE-AUTOSTART.bat"))


class WhatsAppYouTubeFixTests(unittest.TestCase):
    """Malik ki shikayat: msg nahi hota, ghalat gana chalta hai."""

    def test_parser_sample_commands_in_node(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node nahi hai")
        html = read_index()
        seg = html.split("function cleanQuery")[1]
        seg = "function cleanQuery" + seg.split("let autoMode")[0]
        cases = r"""
const cmds = [
  "ali ko whatsapp par message karo ke main aa raha hoon",
  "ali ko whatsapp par message karo main aa raha hoon",
  "ali ko msg bhejo kal ghar ana",
  "whatsapp par ali ko likho salaam kaisay ho",
  "ali ko whatsapp karo ke meeting kal hai",
  "ahmed bhai ko message kar do ke file bhej di hai",
  "ali ko call karo whatsapp par",
  "whatsapp call ali ko karo",
  "ali se whatsapp par baat karo",
  "whatsapp par ali ko salaam bhejo",
  "ali ko whatsapp par salaam likh do",
  "youtube par atif aslam ka gana chalao",
  "mujhe youtube par rahat fateh ali khan sunao",
];
console.log(JSON.stringify(cmds.map(c => parsePcCommand(c))));
"""
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", encoding="utf-8", delete=False) as f:
            f.write(seg + cases)
            path = f.name
        try:
            res = subprocess.run([node, path], capture_output=True,
                                 text=True, timeout=30)
        finally:
            os.unlink(path)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        for cmd in out[:6]:
            self.assertEqual(cmd["action"], "whatsapp_message", cmd)
            self.assertTrue(cmd["params"]["contact"])
            self.assertTrue(cmd["params"]["message"])
        self.assertEqual(out[0]["params"]["contact"], "ali")
        self.assertEqual(out[0]["params"]["message"],
                         "main aa raha hoon")
        self.assertEqual(out[2]["params"]["message"], "kal ghar ana")
        for cmd in out[6:9]:
            self.assertEqual(cmd["action"], "whatsapp_call", cmd)
            self.assertEqual(cmd["params"]["contact"], "ali")
        for cmd in out[9:11]:
            self.assertEqual(cmd["action"], "whatsapp_message", cmd)
            self.assertEqual(cmd["params"]["message"], "salaam")
        self.assertIn("atif aslam", out[11]["params"]["query"])
        self.assertIn("rahat fateh ali khan", out[12]["params"]["query"])
        self.assertNotIn("mujhe", out[12]["params"]["query"])

    def test_youtube_best_match_not_first_result(self):
        data = {"contents": [
            {"videoRenderer": {"videoId": "aaaaaaaaaaa",
             "title": {"runs": [{"text": "Atif Aslam Song Status"}]},
             "ownerText": {"runs": [{"text": "Status Hub"}]}}},
            {"videoRenderer": {"videoId": "bbbbbbbbbbb",
             "title": {"runs": [{"text":
                 "Atif Aslam - Tajdar-e-Haram Official Audio"}]},
             "ownerText": {"runs": [{"text": "Atif Aslam"}]}}},
            {"videoRenderer": {"videoId": "ccccccccccc",
             "title": {"runs": [{"text":
                 "Tajdar-e-Haram Cover by Someone"}]},
             "ownerText": {"runs": [{"text": "Covers"}]}}}]}
        html = ("<script>var ytInitialData = " + json.dumps(data) +
                ";</script>")
        results = aronic._youtube_results("atif aslam tajdar e haram",
                                          fetcher=lambda u: html)
        self.assertEqual([r["id"] for r in results],
                         ["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"])
        self.assertEqual(results[1]["channel"], "Atif Aslam")
        opened = []
        r = aronic.perform_action(
            "youtube_search",
            {"query": "atif aslam tajdar e haram", "ask_choice": True},
            opener=opened.append, youtube_fetcher=lambda u: html,
            sleeper=lambda s: None)
        # Saaf match: sawal nahi, seedha sahi video
        self.assertNotIn("needs_choice", r)
        self.assertIn("watch?v=bbbbbbbbbbb", opened[0])

    def test_youtube_ambiguous_asks_sorted(self):
        html = ('"videoId":"aaaaaaaaaaa","title":{"runs":[{"text":'
                '"Pehla Gana"}]} "videoId":"bbbbbbbbbbb","title":'
                '{"runs":[{"text":"Doosra Gana"}]}')
        r = aronic.perform_action(
            "youtube_search", {"query": "gana", "ask_choice": True},
            youtube_fetcher=lambda u: html, sleeper=lambda s: None)
        self.assertTrue(r["needs_choice"])
        self.assertEqual(r["choice_ids"],
                         ["aaaaaaaaaaa", "bbbbbbbbbbb"])

    def test_whatsapp_auto_send_verified(self):
        gui = FakeGui()
        r = aronic.perform_action(
            "whatsapp_message",
            {"contact": "Ali", "message": "salaam", "auto": True},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertTrue(r["auto_sent"])
        self.assertEqual(getattr(gui, "sent", []), ["salaam"])
        self.assertEqual(gui.fields.get("message"), "")

    def test_confirm_haan_variants_in_page(self):
        html = read_index()
        for marker in ("theek hai|thik hai", "send karo|bhejo",
                       "Timeout wala andaza yaad mat karo"):
            self.assertIn(marker, html)


class AuditFixTests(unittest.TestCase):
    """2026-12-21 audit: jo bug probe se sabit hue, un ke test."""

    class RealClipboardGui(FakeGui):
        # Asal Windows: khaali selection par Ctrl+C clipboard
        # badalta hi nahi (FakeGui khaali text copy kar deta tha,
        # is liye ye bug teston se chhup gaya tha).
        def hotkey(self, *keys):
            if keys == ("ctrl", "c"):
                self.hotkeys.append(keys)
                if self.selected and self.fields.get(self.focus, ""):
                    self.clipboard = self.fields[self.focus]
                return
            super().hotkey(*keys)

    def test_old_clipboard_not_prepended_to_whatsapp_message(self):
        gui = self.RealClipboardGui()
        gui.clipboard = "purana copy kiya text"
        r = aronic.perform_action(
            "whatsapp_message",
            {"contact": "Ali", "message": "salam bhai"},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertTrue(r["needs_confirm"])
        self.assertEqual(gui.fields.get("message"), "salam bhai")
        self.assertEqual(gui.clipboard, "purana copy kiya text")

    def test_auto_send_once_with_old_clipboard(self):
        gui = self.RealClipboardGui()
        gui.clipboard = "purana copy kiya text"
        r = aronic.perform_action(
            "whatsapp_message",
            {"contact": "Ali", "message": "salam\nkal ana",
             "auto": True},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertTrue(r["auto_sent"])
        # Newline ek line bana, send sirf ek dafa, clipboard wapis
        self.assertEqual(getattr(gui, "sent", []), ["salam kal ana"])
        self.assertEqual(gui.clipboard, "purana copy kiya text")

    def test_youtube_rank_whole_word_not_substring(self):
        results = [
            {"id": "aaaaaaaaaaa", "title": "Malik Official Song",
             "channel": "Malik"},
            {"id": "bbbbbbbbbbb", "title": "Ali Song",
             "channel": "Ali Music"}]
        best, clear = aronic._youtube_best("ali", results)
        self.assertEqual(best["id"], "bbbbbbbbbbb")
        self.assertTrue(clear)
        # Alive mein "live" aur Discover mein "cover" sazaa nahi
        ranked = aronic._youtube_rank("alive", [
            {"id": "aaaaaaaaaaa", "title": "Alive Official",
             "channel": "X"},
            {"id": "bbbbbbbbbbb", "title": "Alive Live Cover",
             "channel": "Y"}])
        self.assertEqual(ranked[0][1]["id"], "aaaaaaaaaaa")

    def test_youtube_results_document_order(self):
        def vr(vid, title):
            return {"videoRenderer": {
                "videoId": vid,
                "title": {"runs": [{"text": title}]},
                "ownerText": {"runs": [{"text": "C"}]}}}
        data = {"a": {"b": {"c": [vr("aaaaaaaaaaa", "Pehla")]}},
                "d": [vr("bbbbbbbbbbb", "Doosra")]}
        html = ("<script>var ytInitialData = " + json.dumps(data) +
                ";</script>")
        results = aronic._youtube_results(
            "x", fetcher=lambda u: html)
        self.assertEqual([r["id"] for r in results],
                         ["aaaaaaaaaaa", "bbbbbbbbbbb"])

    def test_second_action_while_first_running_refused(self):
        started, release = threading.Event(), threading.Event()

        def slow_launcher(name):
            started.set()
            release.wait(5)
            return {"name": "WA"}

        gui = FakeGui()
        errors = []

        def run_first():
            try:
                aronic.perform_action(
                    "whatsapp_message",
                    {"contact": "Ali", "message": "salaam"},
                    launcher=slow_launcher, gui=gui,
                    sleeper=lambda s: None)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        thread = threading.Thread(target=run_first)
        thread.start()
        try:
            self.assertTrue(started.wait(5))
            with self.assertRaises(ValueError):
                aronic.perform_action(
                    "youtube_search", {"query": "gana"},
                    opener=lambda u: None,
                    youtube_fetcher=lambda u: "")
            # Shutdown cancel lock se bahir hai — hamesha chalega
            ran = []
            aronic.perform_power("cancel_shutdown",
                                 runner=ran.append)
            self.assertTrue(ran)
        finally:
            release.set()
            thread.join(5)
        self.assertEqual(errors, [])

    def test_power_failure_is_honest(self):
        class Failed:
            returncode = 1116
        with self.assertRaises(ValueError):
            aronic.perform_power("cancel_shutdown",
                                 runner=lambda cmd: Failed())
        with self.assertRaises(ValueError):
            aronic.perform_power("shutdown", confirm=True,
                                 runner=lambda cmd: Failed())

    def test_message_and_question_do_not_trigger_shutdown(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node nahi hai")
        html = read_index()
        seg = "function cleanQuery" + \
            html.split("function cleanQuery")[1].split("let autoMode")[0]
        daily = "function parseDailyCommand" + html.split(
            "function parseDailyCommand")[1].split(
                "document.querySelectorAll")[0]
        stubs = """
let pendingConfirm = null;
const calls = [];
function morningBriefing(){calls.push("briefing")}
function readNews(){} function systemInfo(){}
function screenAwareness(){} function readClipboard(){}
function startTimer(){} function addReminder(){}
function searchMyFiles(){}
function cancelShutdown(){calls.push("CANCEL")}
function executePower(a){calls.push("EXEC:" + a)}
function confirmPower(a){calls.push("CONFIRM:" + a)}
"""
        cases = """
const cmds = [
  "haan ali ko whatsapp par message karo ke laptop band karo",
  "ali ko message karo ke briefing sunao",
  "haan laptop band karne ka tareeqa batao",
  "laptop band karo",
  "shutdown cancel karo",
  "laptop shutdown kr do",
  "band kr do laptop",
  "laptop off karo",
  "foran shutdown karo",
  "pakka laptop band kar do",
  "completely shutdown kar do",
  "shutdown karo",
  "لیپ ٹاپ بند کرو",
  "laptop band hai",
];
console.log(JSON.stringify(cmds.map(c => {
  calls.length = 0;
  const d = parseDailyCommand(c);
  if(d) d();
  return {daily: calls.slice(),
          pc: d ? null : (parsePcCommand(c) || {}).action || null};
})));
"""
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", encoding="utf-8",
                delete=False) as f:
            f.write(stubs + seg + daily + cases)
            path = f.name
        try:
            res = subprocess.run([node, path], capture_output=True,
                                 text=True, timeout=30)
        finally:
            os.unlink(path)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertEqual(out[0], {"daily": [],
                                  "pc": "whatsapp_message"})
        self.assertEqual(out[1], {"daily": [],
                                  "pc": "whatsapp_message"})
        self.assertEqual(out[2]["daily"], [])
        self.assertEqual(out[3]["daily"], ["CONFIRM:shutdown"])
        self.assertEqual(out[4]["daily"], ["CANCEL"])
        # Har andaaz pakra jaye; foran/pakka/completely par
        # confirm par atka nahi, seedha EXEC
        self.assertEqual(out[5]["daily"], ["CONFIRM:shutdown"])
        self.assertEqual(out[6]["daily"], ["CONFIRM:shutdown"])
        self.assertEqual(out[7]["daily"], ["CONFIRM:shutdown"])
        self.assertEqual(out[8]["daily"], ["EXEC:shutdown"])
        self.assertEqual(out[9]["daily"], ["EXEC:shutdown"])
        self.assertEqual(out[10]["daily"], ["EXEC:shutdown"])
        self.assertEqual(out[11]["daily"], ["CONFIRM:shutdown"])
        self.assertEqual(out[12]["daily"], ["CONFIRM:shutdown"])
        self.assertEqual(out[13]["daily"], [])  # haal hai, hukm nahi

    def test_power_scheduled_retry_cancel_then_shutdown(self):
        # Pehle se scheduled shutdown par naya hukm fail hota tha
        # aur laptop band hi nahi hota tha — cancel + dobara
        class Result:
            def __init__(self, code):
                self.returncode = code
        ran, codes = [], [1191, 0, 0]
        def runner(cmd):
            ran.append(cmd)
            return Result(codes.pop(0))
        with mock.patch.object(aronic.platform, "system",
                               return_value="Windows"):
            r = aronic.perform_power("shutdown", confirm=True,
                                     runner=runner)
        self.assertTrue(r["ok"])
        self.assertEqual(ran, [["shutdown", "/s", "/f", "/t", "3"],
                               ["shutdown", "/a"],
                               ["shutdown", "/s", "/f", "/t", "3"]])
        self.assertEqual(r["countdown"], 3)

    def test_haan_confirm_sends_message_in_page(self):
        html = read_index()
        self.assertIn("params:{...cmd.params, auto:true}", html)
        self.assertIn("Message bhejun?", html)
        self.assertIn("Haan, bhej do", html)

    def test_whatsapp_header_mismatch_retries_search(self):
        # Khuli chat kisi aur ki ho to dobara search; phir bhi
        # confirm na ho to warning ke saath aage, khamosh nahi
        gui = FakeGui()
        tree = fake_whatsapp_uia_tree()
        tree._children[3].Name = "Alina"  # header wala naam
        gui.uia_root = tree
        r = aronic.perform_action(
            "whatsapp_message",
            {"contact": "Ali", "message": "salaam"},
            launcher=lambda name: {"name": "WA"},
            gui=gui, sleeper=lambda s: None)
        self.assertTrue(any("dobara search" in step
                            for step in r["steps"]))
        self.assertEqual(gui.typed.count("Ali"), 2)
        self.assertEqual(gui.fields.get("message"), "salaam")

    def test_stale_confirm_and_row_cleanup_in_page(self):
        html = read_index()
        for marker in ("Date.now() - pendingConfirm._at > 90000",
                       "cmd._row.remove()",
                       "pendingChoice.row",
                       'if(!res.ok || d.error) throw new Error('
                       'd.error || "cancel fail")'):
            self.assertIn(marker, html)


class HearingSearchAccuracyTests(unittest.TestCase):
    """Chizain theek se sunay, search accurate karay."""

    def test_misheard_names_and_songs_corrected_in_node(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node nahi hai")
        html = read_index()
        seg = html.split("function cleanQuery")[1]
        seg = "function cleanQuery" + seg.split("let autoMode")[0]
        cases = r"""
const cmds = [
  "ahmad ko whatsapp par message karo ke main aa raha hoon",
  "jainab ko call karo whatsapp par",
  "youtube par atif islam ka gana chalao",
  "youtube par arjit sing sunao",
  "facebook par ahmad raza search karo",
  "xyzabc ko whatsapp par message karo ke salaam",
  "ali ko whatsapp par message karo ke main aa raha hoon"
];
console.log(JSON.stringify(cmds.map(c => parsePcCommand(c))));
"""
        with tempfile.NamedTemporaryFile(
                "w", suffix=".js", encoding="utf-8", delete=False) as f:
            f.write(seg + cases)
            path = f.name
        try:
            res = subprocess.run([node, path], capture_output=True,
                                 text=True, timeout=30)
        finally:
            os.unlink(path)
        self.assertEqual(res.returncode, 0, res.stderr)
        out = json.loads(res.stdout)
        self.assertEqual(out[0]["params"]["contact"], "ahmed")
        self.assertEqual(out[0]["label"], "Message ahmed ko")
        self.assertNotIn("uncertainName", out[0])
        self.assertEqual(out[1]["params"]["contact"], "zainab")
        self.assertIn("atif aslam", out[2]["params"]["query"])
        self.assertEqual(out[3]["params"]["query"], "arijit singh")
        self.assertEqual(out[4]["params"]["query"], "ahmed raza")
        # Bilkul ajnabi naam: shak ka nishan, search se pehle confirm
        self.assertEqual(out[5]["uncertainName"], "xyzabc")
        self.assertNotIn("uncertainName", out[6])

    def test_uncertain_name_confirmed_before_search_in_page(self):
        html = read_index()
        for marker in ("naam theek suna hai",
                       "cmd.uncertainName || cmd.uncertainQuery",
                       "race.heldTimer",
                       "Whisper wala saaf transcript jeet sakta hai",
                       "knownContacts().slice(0, 20)"):
            self.assertIn(marker, html)

    def test_youtube_fuzzy_query_and_rank(self):
        self.assertEqual(
            aronic._correct_search_query("atif islam tajdar"),
            "atif aslam tajdar")
        ranked = aronic._youtube_rank("atif aslm tajdar e haram", [
            {"id": "aaaaaaaaaaa", "title": "Random Song",
             "channel": "X"},
            {"id": "bbbbbbbbbbb",
             "title": "Atif Aslam - Tajdar-e-Haram Official",
             "channel": "Atif Aslam"}])
        self.assertEqual(ranked[0][1]["id"], "bbbbbbbbbbb")
        self.assertEqual(aronic._phonetic_key("ahmed"),
                         aronic._phonetic_key("ahmad"))
        self.assertEqual(aronic._phonetic_key("zainab"),
                         aronic._phonetic_key("jainab"))


class UltimateUpgradeTests(unittest.TestCase):
    """Ultimate prompt: desktop/files/browser/services/planner/
    permissions/history/emergency — sab mock se asal flow."""

    def test_planner_splits_multi_step(self):
        steps = aronic.plan_steps(
            "Chrome kholo aur phir YouTube par motivational "
            "videos search karo")
        self.assertEqual(len(steps), 2)
        self.assertIn("Chrome", steps[0])
        # message ke andar ka 'aur' nahi tutta
        self.assertEqual(len(aronic.plan_steps(
            "Ali ko message karo ke main aa raha hon aur khana "
            "kha liya hai")), 1)

    def test_file_crud_with_confirm_and_sandbox(self):
        with tempfile.TemporaryDirectory() as td:
            roots = [os.path.join(td, d) for d in
                     ("Downloads", "Documents", "Desktop")]
            for r in roots:
                os.makedirs(r)
            r = aronic.file_operation(
                "create_folder", {"folder": "documents",
                                  "name": "Notes"}, roots)
            self.assertTrue(os.path.isdir(r["path"]))
            aronic.file_operation(
                "create_file", {"folder": "documents",
                                "name": "a.txt", "text": "salaam"},
                roots)
            aronic.file_operation(
                "copy", {"folder": "documents", "name": "a.txt",
                         "dest": "b.txt"}, roots)
            aronic.file_operation(
                "rename", {"folder": "documents", "name": "b.txt",
                           "new_name": "c.txt"}, roots)
            # confirm ke baghair delete nahi
            r = aronic.file_operation(
                "delete", {"folder": "documents", "name": "c.txt"},
                roots)
            self.assertTrue(r["needs_confirm"])
            self.assertTrue(os.path.exists(
                os.path.join(roots[1], "c.txt")))
            aronic.file_operation(
                "delete", {"folder": "documents", "name": "c.txt",
                           "confirm": True}, roots)
            self.assertFalse(os.path.exists(
                os.path.join(roots[1], "c.txt")))
            with self.assertRaises(ValueError):
                aronic.file_operation(
                    "create_file", {"folder": "documents",
                                    "name": "../evil.txt"}, roots)

    def test_window_scroll_type_browser_brightness(self):
        gui = FakeGui()
        gui.windows[-1].isActive = True
        r = aronic.perform_action(
            "window_control", {"what": "minimize"}, gui=gui,
            sleeper=lambda x: None)
        self.assertTrue(r["ok"])
        self.assertTrue(gui.windows[-1].isMinimized)
        aronic.perform_action("scroll", {"direction": "down"},
                              gui=gui, sleeper=lambda x: None)
        self.assertLess(gui.scrolled[-1], 0)
        aronic.perform_action("browser_control",
                              {"what": "new_tab"}, gui=gui,
                              sleeper=lambda x: None)
        self.assertIn(("ctrl", "t"), gui.hotkeys)
        aronic.perform_action("browser_control",
                              {"what": "pause"}, gui=gui,
                              sleeper=lambda x: None)
        self.assertIn(("k",), gui.hotkeys)
        cmds = []
        aronic.perform_action("brightness", {"level": 70},
                              runner=cmds.append)
        self.assertTrue(cmds)
        with self.assertRaises(ValueError):
            aronic.perform_action("press_key", {"key": "win"},
                                  gui=gui, sleeper=lambda x: None)

    def test_screen_read_and_whatsapp_unread_ocr(self):
        gui = FakeGui()
        gui.windows[1].isActive = True
        gui.ocr_text = "WhatsApp\nAli (2) unread\nKal meeting hai\nAhmed: salaam"
        r = aronic.perform_action("screen_read", {}, gui=gui,
                                  sleeper=lambda x: None)
        self.assertIn("Ali", r["summary"] + r["text"])
        with mock.patch.object(aronic, "_visual_open_whatsapp",
                               lambda *a, **k: None), \
             mock.patch.object(aronic, "_bring_window_front",
                               lambda *a, **k: gui.windows[1]):
            r = aronic.perform_action(
                "whatsapp_unread", {}, gui=gui,
                sleeper=lambda x: None)
        self.assertTrue(r["unread"])

    def test_service_open_search_draft_no_send(self):
        opened = []
        r = aronic.perform_action(
            "service", {"service": "upwork", "what": "search",
                        "query": "ai chatbot"},
            opener=opened.append, runner=lambda c: None,
            profiles=[])
        self.assertIn("upwork.com", r["url"])
        self.assertIn("ai+chatbot", r["url"])
        gui = FakeGui()
        r = aronic.perform_action(
            "service", {"service": "fiverr", "what": "draft",
                        "query": "chatbot order"},
            opener=opened.append, runner=lambda c: None,
            gui=gui, profiles=[])
        self.assertTrue(r["needs_confirm"])
        self.assertIn("chatbot order", r["draft"])
        self.assertEqual(gui.clipboard, r["draft"])
        with self.assertRaises(ValueError):
            aronic.perform_action(
                "service", {"service": "evil", "what": "open"})

    def test_permissions_history_emergency(self):
        with self.assertRaises(ValueError):
            aronic.perform_action(
                "file_op", {"op": "list", "folder": "documents",
                            "permissions": {"files": False}})
        aronic.perform_action("plan", {"text": "Chrome kholo"})
        r = aronic.perform_action("stop_all", {},
                                  runner=lambda c: None)
        self.assertTrue(r["stopped"])
        hist = aronic.perform_action("history", {})
        self.assertTrue(any(h["action"] == "stop_all"
                            for h in hist["history"]))

    def test_ultimate_parser_and_ui_in_node(self):
        html = read_index()
        for marker in ("waveform", "emergencyStop", "historyBtn",
                       "aronic-permissions", "planSteps",
                       "Developed by <b>Malik Ahsan</b>"):
            self.assertIn(marker, html)
        start = html.index("function cleanQuery")
        end = html.index("let autoMode")
        stub = ("const localStorage={getItem:()=>null,"
                "setItem:()=>{},removeItem:()=>{}};"
                "function storedObject(){return null}"
                "function storedArray(){return []}"
                "const document={querySelectorAll:()=>[]};"
                "const $=()=>({});"
                "let pendingConfirm=null,pendingChoice=null,"
                "liveConversation=false;\n")
        code = stub + html[start:end] + r"""
const cmds = ["aronic stop", "brightness barhao",
  "brightness 70 percent kar do", "chrome window band karo",
  "page neeche scroll karo", "naya tab kholo", "video pause karo",
  "whatsapp par unread message dikhao",
  "fiverr kholo", "upwork par ai chatbot jobs search karo",
  "linkedin par draft banao cyber security",
  "documents mein notes folder banao",
  "purani file delete karo", "screen par kya hai",
  "hey aronic chrome kholo"];
console.log(JSON.stringify(cmds.map(c => {
  const p = parsePcCommand(c);
  return p ? {action:p.action, params:p.params} : null;
})));
console.log(JSON.stringify(planSteps(
  "Chrome kholo aur phir YouTube par gana chalao")));
"""
        res = subprocess.run(["node", "-e", code],
                             capture_output=True, text=True,
                             timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        lines = res.stdout.strip().splitlines()
        out = json.loads(lines[0])
        actions = [o["action"] if o else None for o in out]
        self.assertEqual(actions, [
            "stop_all", "brightness", "brightness",
            "window_control", "scroll", "browser_control",
            "browser_control", "whatsapp_unread", "service",
            "service", "service", "file_op", "file_op",
            "screen_read", "open_app"])
        self.assertEqual(len(json.loads(lines[1])), 2)



if __name__ == "__main__":
    unittest.main(verbosity=2)
