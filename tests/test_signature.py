import tempfile
import unittest
from pathlib import Path

from aronic_core.signature import (SignatureAssistant, calculate,
                                   convert_unit, detect_language,
                                   normalize_command)


def fake_fetch(url):
    if "aladhan" in url:
        return {"data": {"timings": {
            "Fajr": "05:30", "Sunrise": "06:50", "Dhuhr": "12:30",
            "Asr": "15:45", "Maghrib": "18:10", "Isha": "19:40"}}}
    if "geocoding" in url:
        return {"results": [{"name": "Lahore", "latitude": 31.5,
                             "longitude": 74.3}]}
    if "open-meteo" in url:
        return {"current": {"temperature_2m": 30,
                            "relative_humidity_2m": 40,
                            "wind_speed_10m": 12}}
    if "er-api" in url:
        return {"rates": {"PKR": 280}}
    raise AssertionError(url)


class SignatureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sig = SignatureAssistant(
            Path(self.tmp.name) / "sig.json", fetcher=fake_fetch,
            clipboard_reader=lambda: "Pehla jumla. Doosra jumla. "
                                     "Teesra jumla. Chautha.",
            clock=lambda: 1700000000)

    def tearDown(self):
        self.tmp.cleanup()

    def test_normalize_filler_punctuation(self):
        self.assertEqual(normalize_command("Please, open up Chrome!"),
                         "open chrome")
        self.assertEqual(normalize_command("I said stop."), "stop")

    def test_language_detect(self):
        self.assertEqual(detect_language("یوٹیوب کھولو"), "ur")
        self.assertEqual(detect_language("youtube kholo"), "roman_ur")
        self.assertEqual(detect_language("open youtube"), "en")

    def test_calculator_roman_and_percent(self):
        self.assertEqual(calculate("2500 guna 18 kitne hue"), 45000)
        self.assertEqual(calculate("15 percent of 2400"), 360)
        self.assertIn("45,000",
                      self.sig.handle("2500 guna 18 kitne hue")["message"])

    def test_units_and_currency(self):
        self.assertAlmostEqual(convert_unit(5, "km", "miles"), 3.106,
                               places=2)
        self.assertIn("28,000",
                      self.sig.handle("100 dollar kitne rupees")
                      ["message"])

    def test_todo_focus_persist(self):
        self.sig.handle("add task FYP report")
        self.assertIn("FYP report",
                      self.sig.handle("todo list batao")["message"])
        self.assertIn("mukammal",
                      self.sig.handle("mark task 1 done")["message"])
        self.assertIn("Focus mode shuru",
                      self.sig.handle("pomodoro 50 minutes")["message"])
        again = SignatureAssistant(Path(self.tmp.name) / "sig.json")
        self.assertEqual(len(again.todos), 1)

    def test_prayer_weather_clipboard(self):
        self.assertIn("namaz", self.sig.handle("next namaz kab hai")
                      ["message"].lower())
        self.assertIn("30°C", self.sig.handle("Lahore ka mausam")
                      ["message"])
        self.assertIn("khulasa", self.sig.handle(
            "clipboard summarize karo")["message"])

    def test_repeat_and_do_again(self):
        self.sig.handle("calculate 2+2")
        self.assertIn("Jawab hai 4", self.sig.handle("dobara bolo")
                      ["message"])
        self.assertEqual(self.sig.handle("phir se karo")
                         ["repeat_action"], "calculate 2+2")

    def test_unknown_returns_none(self):
        self.assertIsNone(self.sig.handle("mujhe kahani sunao"))


if __name__ == "__main__":
    unittest.main()
