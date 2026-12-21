#!/usr/bin/env python3
"""Tests for ARONIC AI v1. Run: python test_aronic.py"""

import json
import os
import re
import threading
import unittest
import urllib.error
import urllib.request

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
        self.assertIn('fetch("/api/speak"', html)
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
        self.assertIn("https://github.com/MalikAhsanRiaz", self.html)
        self.assertIn("https://www.youtube.com", self.html)

    def test_no_fake_roadmap_claims(self):
        # Screen awareness / wake word must stay labelled as roadmap.
        self.assertIn("roadmap", self.html.lower())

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
                       'id="roomPill"', "Room mode — door se bulao",
                       "mic ki ijazat", "sensitivity"):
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

    def test_build_and_install_scripts(self):
        build = self.read_file("BUILD-APP.bat")
        for marker in ("pip install pywebview pyinstaller edge-tts",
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
                       "ollama pull llama3.2:1b", "num_predict:120",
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
        self.assertIn('neuralSpeak(clean, "ur-PK-AsadNeural", seq)',
                      self.html)

    def test_speed_indicator(self):
        for marker in ('id="speedPill"', 'id="speedValue"',
                       "firstTokenMs", "pehla lafz"):
            self.assertIn(marker, self.html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
