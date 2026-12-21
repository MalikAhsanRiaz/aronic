#!/usr/bin/env python3
"""Tests for ARONIC AI v1. Run: python test_aronic.py"""

import os
import re
import threading
import unittest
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

    def test_script_block_present(self):
        scripts = re.findall(r"<script>(.*?)</script>", self.html, re.S)
        self.assertEqual(len(scripts), 1)
        self.assertGreater(len(scripts[0]), 5000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
