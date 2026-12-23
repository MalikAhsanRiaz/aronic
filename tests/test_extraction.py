"""First monolith extraction: aronic.py text helpers -> aronic_core.textutil.

Backward compat contract: every moved name is still reachable as
``aronic.<name>`` and is the *same object* as in textutil (no wrapper,
no copy), with byte-for-byte the old behaviour. See docs/AUDIT.md.
"""
import unittest

import aronic
from aronic_core import textutil

MOVED = ("_TTS_EXPANSIONS", "prepare_tts_text", "_WHISPER_PROMPT_ECHOES",
         "_clean_transcript", "normalize_model_name", "_clean",
         "_phone_digits")


class ExtractionIdentityTests(unittest.TestCase):
    def test_moved_names_reexported_identically(self):
        for name in MOVED:
            self.assertIs(getattr(aronic, name), getattr(textutil, name),
                          name)
        self.assertEqual(sorted(textutil.__all__), sorted(MOVED))

    def test_functions_now_live_in_textutil(self):
        for name in ("prepare_tts_text", "_clean_transcript",
                     "normalize_model_name", "_clean", "_phone_digits"):
            self.assertEqual(getattr(textutil, name).__module__,
                             "aronic_core.textutil", name)


class PrepareTtsTextTests(unittest.TestCase):
    def test_expansions_url_emoji_punctuation(self):
        out = aronic.prepare_tts_text(
            "ARONIC: WhatsApp par API ka PIN bhejo; main abhi hon "
            "https://example.com ✅")
        self.assertIn("Aronic, Whats App", out)
        self.assertIn("A P I", out)
        self.assertIn("hoon", out)
        self.assertNotIn("example.com", out)
        self.assertNotIn(";", out)

    def test_empty_and_none(self):
        self.assertEqual(textutil.prepare_tts_text(""), "")
        self.assertEqual(textutil.prepare_tts_text(None), "")

    def test_titles_money_and_roman_urdu_fixes(self):
        out = textutil.prepare_tts_text(
            "Dr. Ali aur Mr. Khan ko Rs. 500 do, kia nhi samjha...")
        self.assertIn("Doctor Ali", out)
        self.assertIn("Mister Khan", out)
        self.assertIn("rupees 500", out)
        self.assertIn("kya nahi", out)


class CleanTranscriptTests(unittest.TestCase):
    def test_prompt_echo_stripped(self):
        self.assertEqual(
            aronic._clean_transcript(
                "Assalam o alaikum Malik, main ARONIC hoon. "
                "YouTube chalao"), "YouTube chalao")

    def test_repeated_echo_and_whitespace(self):
        self.assertEqual(
            textutil._clean_transcript(
                "  Roman Urdu mein baat karo   gana   chalao "
                "roman urdu mein baat karo "),
            "gana chalao")

    def test_empty_and_none(self):
        self.assertEqual(textutil._clean_transcript(""), "")
        self.assertEqual(textutil._clean_transcript(None), "")


class NormaliserTests(unittest.TestCase):
    def test_normalize_model_name(self):
        self.assertEqual(aronic.normalize_model_name("Qwen3:Latest"),
                         "qwen3")
        self.assertEqual(textutil.normalize_model_name(" qwen3:8b "),
                         "qwen3:8b")
        self.assertEqual(textutil.normalize_model_name(None), "")

    def test_clean_trims_and_limits(self):
        self.assertEqual(aronic._clean("  salaam  "), "salaam")
        self.assertEqual(textutil._clean("abcdef", 3), "abc")
        self.assertEqual(textutil._clean(None), "")
        self.assertEqual(textutil._clean(0), "")

    def test_phone_digits_bounds(self):
        self.assertEqual(aronic._phone_digits("+92 300-1234567"),
                         "923001234567")
        self.assertEqual(textutil._phone_digits("123456"), "")   # < 7
        self.assertEqual(textutil._phone_digits("1" * 16), "")   # > 15
        self.assertEqual(textutil._phone_digits(None), "")


if __name__ == "__main__":
    unittest.main()
