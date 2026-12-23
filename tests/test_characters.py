"""Kal (Dec22 Ultimate) walay characters wapas (build agent9)."""
import os, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()

class CharacterTests(unittest.TestCase):
    def test_four_modes_exact(self):
        for mode in ("Assistant", "Mentor", "Friend", "Guardian"):
            self.assertIn('"%s"' % mode, HTML)
        self.assertIn("security-first", HTML)
        self.assertIn("Guardian hazir", HTML)
        self.assertIn("Haan Malik, bolo", HTML)

    def test_moods_exact(self):
        for mood in ("calm", "happy", "guardian", "sleepy", "excited"):
            self.assertIn(mood, HTML)
        self.assertIn("MOOD_COLORS", HTML)
        self.assertIn("aronic-mood", HTML)

    def test_custom_personality(self):
        self.assertIn("aronic-custom-personality", HTML)
        self.assertIn("customName", HTML)
        self.assertIn("Character save karo", HTML)
        self.assertIn("2026-12-23-agent11", HTML)

if __name__ == "__main__":
    unittest.main()
