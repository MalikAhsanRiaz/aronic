"""Voice pipeline: VAD cutoff, device, STT config, wake/stop words.

Sab synthetic audio/frames par hai — asal mic/Windows yahan test
nahi hota, wo Malik ke laptop par hi confirm hoga.
"""
import math
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from aronic_core.intent import parse_intent, parse_intents
from aronic_core.voice import (EnergyVAD, STTAdapter, VADConfig,
                               VoiceSession, VoiceSettings,
                               WakeWordDetector, clean_transcript,
                               frame_rms, is_stop_command, segment_speech,
                               select_microphone, whisper_language)

SR = 16000


def tone(seconds, amp=0.3, freq=220):
    return [amp * math.sin(2 * math.pi * freq * i / SR)
            for i in range(int(seconds * SR))]


def silence(seconds):
    return [0.0] * int(seconds * SR)


def noise(seconds, amp=0.01, seed=7):
    rng = random.Random(seed)
    return [rng.uniform(-amp, amp) for _ in range(int(seconds * SR))]


def frames(samples, frame_ms=20):
    size = SR * frame_ms // 1000
    return [samples[i:i + size] for i in range(0, len(samples), size)]


class VadSegmentTests(unittest.TestCase):
    def test_pause_inside_sentence_does_not_cut(self):
        # 400ms ki khamoshi jumlay ke beech: hangover 800ms, aik hisa
        audio = silence(0.5) + tone(0.6) + silence(0.4) + tone(0.6) \
            + silence(0.5)
        segs = segment_speech(audio)
        self.assertEqual(len(segs), 1, segs)

    def test_long_pause_splits(self):
        audio = tone(0.6) + silence(1.5) + tone(0.6)
        self.assertEqual(len(segment_speech(audio)), 2)

    def test_click_rejected_min_speech(self):
        audio = silence(0.5) + tone(0.04, amp=0.9) + silence(0.5)
        self.assertEqual(segment_speech(audio), [])

    def test_silence_and_fan_noise_only(self):
        self.assertEqual(segment_speech(silence(2)), [])
        self.assertEqual(segment_speech(noise(2, amp=0.01)), [])

    def test_quiet_speech_over_fan_noise(self):
        # Pankha rms ~0.006, halki awaz amp 0.06 (rms ~0.042)
        audio = noise(0.5) + [a + b for a, b in
                              zip(tone(0.8, amp=0.06), noise(0.8))]
        segs = segment_speech(audio)
        self.assertEqual(len(segs), 1, segs)

    def test_pre_roll_keeps_first_consonant(self):
        audio = silence(1.0) + tone(0.6) + silence(0.5)
        (start, _end), = segment_speech(audio)
        self.assertLessEqual(start, 0.75)  # 1.0 - 0.3 pre-roll ke aas paas
        self.assertGreaterEqual(start, 0.6)


class VadStreamingTests(unittest.TestCase):
    def run_vad(self, audio, cfg=None):
        vad = EnergyVAD(cfg)
        events = []
        for frame in frames(audio):
            event = vad.push_frame(frame)
            if event:
                events.append(event)
        return vad, events

    def test_hangover_waits_then_ends(self):
        # Boli, 500ms khamoshi (cut nahi), boli, 1s khamoshi (cut)
        audio = silence(0.3) + tone(0.5) + silence(0.5) + tone(0.5) \
            + silence(1.0)
        vad, events = self.run_vad(audio)
        self.assertEqual(events, ["speech_start", "speech_end"])
        self.assertGreaterEqual(vad.last_speech_ms, 900)

    def test_single_click_does_not_start(self):
        audio = silence(0.3) + tone(0.02, amp=0.9) + silence(0.5)
        _vad, events = self.run_vad(audio)
        self.assertNotIn("speech_start", events)

    def test_fan_noise_floor_adapts(self):
        audio = noise(1.0, amp=0.012) + tone(0.6, amp=0.08) \
            + silence(1.0)
        _vad, events = self.run_vad(audio)
        self.assertEqual(events, ["speech_start", "speech_end"])

    def test_max_speech_forces_cut(self):
        cfg = VADConfig(max_speech_ms=1000)
        _vad, events = self.run_vad(silence(0.3) + tone(3), cfg)
        self.assertIn("speech_end", events)

    def test_frame_rms(self):
        self.assertAlmostEqual(frame_rms([0.5] * 100), 0.5)
        self.assertEqual(frame_rms([]), 0.0)


class DeviceSelectionTests(unittest.TestCase):
    DEVICES = [
        {"deviceId": "default", "kind": "audioinput",
         "label": "Default - Headset Mic"},
        {"deviceId": "mic-a", "kind": "audioinput",
         "label": "Headset Mic (USB)"},
        {"deviceId": "mic-b", "kind": "audioinput",
         "label": "Realtek Microphone Array"},
        {"deviceId": "cam", "kind": "videoinput", "label": "Camera"},
    ]

    def test_saved_id_wins(self):
        picked = select_microphone(self.DEVICES, preferred_id="mic-b")
        self.assertEqual(picked["deviceId"], "mic-b")

    def test_stale_id_falls_back_to_real_device(self):
        # Saved id gayab (Windows par badal jati hai): pseudo "default"
        # nahi, asal pehla mic mile, camera kabhi nahi.
        picked = select_microphone(self.DEVICES, preferred_id="purani-id")
        self.assertEqual(picked["deviceId"], "mic-a")

    def test_label_match_when_id_changed(self):
        picked = select_microphone(self.DEVICES, preferred_id="purani",
                                   preferred_label="realtek")
        self.assertEqual(picked["deviceId"], "mic-b")

    def test_no_mic(self):
        self.assertIsNone(select_microphone([]))
        self.assertIsNone(select_microphone(
            [{"deviceId": "c", "kind": "videoinput", "label": "Cam"}]))

    def test_constraints_drop_stale_exact_id(self):
        v = VoiceSettings(microphone_id="mic-a")
        self.assertEqual(v.mic_constraints()["audio"]["deviceId"],
                         {"exact": "mic-a"})  # purana rawaiya
        self.assertEqual(
            v.mic_constraints(available_ids=["mic-a"])["audio"]["deviceId"],
            {"exact": "mic-a"})
        stale = v.mic_constraints(available_ids=["mic-b"])
        self.assertNotIn("deviceId", stale["audio"])  # default mic chalega
        self.assertTrue(stale["audio"]["noiseSuppression"])
        self.assertTrue(stale["audio"]["echoCancellation"])


class SttConfigTests(unittest.TestCase):
    def test_language_mapping(self):
        self.assertEqual(whisper_language("roman_ur"), "ur")
        self.assertEqual(whisper_language("mixed"), "ur")
        self.assertEqual(whisper_language("en"), "en")
        self.assertIsNone(whisper_language("auto"))
        self.assertIsNone(whisper_language(None))

    def test_kwargs_roman_urdu_hint_prompt_beam_vad(self):
        kw = STTAdapter().transcribe_kwargs()
        self.assertEqual(kw["language"], "ur")  # "roman_ur" invalid tha
        self.assertEqual(kw["beam_size"], 5)
        self.assertEqual(kw["temperature"], 0)
        self.assertFalse(kw["condition_on_previous_text"])
        self.assertIn("Roman Urdu", kw["initial_prompt"])
        self.assertIn("ruko", kw["initial_prompt"])
        self.assertIn("band karo", kw["initial_prompt"])
        self.assertEqual(
            kw["vad_parameters"]["min_silence_duration_ms"], 700)
        self.assertEqual(STTAdapter().transcribe_kwargs("en")["language"],
                         "en")
        self.assertIsNone(
            STTAdapter().transcribe_kwargs("auto")["language"])

    def test_backend_receives_mapped_language(self):
        seen = []
        stt = STTAdapter(backend=lambda path, lang: seen.append(lang)
                         or "chrome kholo")
        self.assertEqual(stt.transcribe("a.wav", language="roman_ur"),
                         "chrome kholo")
        self.assertEqual(seen, ["ur"])

    def test_backend_with_kwargs_gets_full_config(self):
        seen = {}

        def backend(path, **kwargs):
            seen.update(kwargs)
            return "youtube par gana chalao"

        stt = STTAdapter(backend=backend)
        self.assertEqual(stt.transcribe("a.wav"),
                         "youtube par gana chalao")
        self.assertEqual(seen["beam_size"], 5)
        self.assertIn("initial_prompt", seen)

    def test_prompt_echo_and_hallucination_stripped(self):
        self.assertEqual(
            clean_transcript("Assalam o alaikum Malik, main ARONIC hoon. "
                             "chrome kholo"),
            "chrome kholo")
        self.assertEqual(clean_transcript("Thank you for watching!"), "")
        self.assertEqual(clean_transcript("shukriya"), "shukriya")


class WakeFalseTriggerTests(unittest.TestCase):
    def setUp(self):
        self.w = WakeWordDetector()

    def test_mid_sentence_mention_does_not_wake(self):
        text = "main aronic ke baare mein soch raha tha"
        self.assertTrue(self.w.detect(text))          # purana rawaiya
        self.assertFalse(self.w.detect_at_start(text))  # room mode
        self.assertIsNone(self.w.wake_command(text))
        self.assertEqual(self.w.strip_wake(text, require_start=True),
                         text)

    def test_start_wake_with_and_without_command(self):
        self.assertEqual(self.w.wake_command("Aronic"), "")
        self.assertEqual(self.w.wake_command("Hey Aronic, chrome kholo"),
                         "chrome kholo")
        self.assertEqual(self.w.wake_command("aronic ruko"), "ruko")

    def test_mishearings_and_no_substring_trigger(self):
        self.assertTrue(self.w.detect_at_start("aaronic suno"))
        self.assertTrue(self.w.detect_at_start("aronik suno"))
        self.assertFalse(self.w.detect("electronic music chalao"))
        self.assertFalse(self.w.detect_at_start("my aroni friend"))


class StopIntentTests(unittest.TestCase):
    def test_stop_words_are_emergency_stop(self):
        for cmd in ("stop", "stop karo", "please stop", "stop please",
                    "ruko", "ruk jao", "band karo", "awaz band karo",
                    "bolna band karo", "chup karo", "bas karo",
                    "aroni ruko", "aronic band karo", "hey aronic stop",
                    "zara ruko", "رکو", "بند کرو", "بس کرو", "چپ کرو"):
            self.assertEqual(parse_intent(cmd).name, "emergency_stop", cmd)
            self.assertTrue(is_stop_command(cmd), cmd)

    def test_object_band_karo_is_not_emergency(self):
        self.assertEqual(parse_intent("chrome band karo").name,
                         "close_app")
        self.assertEqual(parse_intent("youtube roko").name,
                         "youtube_control")
        self.assertFalse(is_stop_command("gana band karo"))

    def test_stop_inside_message_is_not_emergency(self):
        intent = parse_intent("Ali ko message bhejo ke ruko")
        self.assertEqual(intent.name, "whatsapp_send")
        self.assertEqual(intent.slots["message"], "ruko")

    def test_compound_stop_then_command(self):
        names = [i.name for i in parse_intents("ruko aur chrome kholo")]
        self.assertEqual(names, ["emergency_stop", "browser_open"])


class BargeInSessionTests(unittest.TestCase):
    def test_interrupt_while_thinking(self):
        session = VoiceSession()
        session.wake()
        session.heard("chrome kholo")
        self.assertEqual(session.state, "thinking")
        self.assertTrue(session.interrupt())  # pending jawab cancel
        self.assertEqual(session.state, "listening")


if __name__ == "__main__":
    unittest.main()
