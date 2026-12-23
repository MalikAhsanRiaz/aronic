"""Aronic mind strong (build 2026-12-24-agent20): mixed language
samajh, context, planning, tool selection, clarification, self-check,
correction se seekhna, deterministic pehle LLM fallback."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aronic_core.mind import (AronicMind, CorrectionLearner,  # noqa: E402
                              llm_prompt, normalize_mixed, plan_task,
                              self_check)
from aronic_core.brain import AronicBrain  # noqa: E402


class NormalizeTests(unittest.TestCase):
    def test_urdu_script_and_misheard(self):
        self.assertIn("youtube", normalize_mixed("یوٹیوب کھولو"))
        self.assertIn("whatsapp", normalize_mixed("watsap kholo"))
        self.assertIn("chrome", normalize_mixed("krom kholo"))


class UnderstandTests(unittest.TestCase):
    def setUp(self):
        self.mind = AronicMind()

    def test_deterministic_first(self):
        r = self.mind.understand("facebook kholo aur awaz kam karo")
        self.assertEqual(r["route"], "deterministic")
        self.assertEqual(len(r["intents"]), 2)
        self.assertIsNone(r["llm_prompt"])

    def test_llm_fallback_qwen_prompt_roman_urdu(self):
        r = self.mind.understand("koi acha sa mashwara do")
        self.assertEqual(r["route"], "llm")
        self.assertEqual(r["model"], "qwen3:8b")
        self.assertIn("Roman Urdu", r["llm_prompt"])

    def test_context_pronoun_resolution(self):
        self.mind.understand("Ali ko message bhejo ke salam")
        r = self.mind.understand("us ko message bhejo ke aa raha hoon")
        self.assertEqual(r["intents"][0]["slots"]["contact"], "ali")

    def test_clarification_on_missing_message(self):
        r = self.mind.understand("Ali ko message bhejo")
        self.assertEqual(r["route"], "clarify")
        self.assertIn("kya likhun", r["clarification"])

    def test_tool_selection(self):
        r = self.mind.understand("vs code kholo")
        self.assertEqual(r["intents"][0]["tool"], "app_launcher")


class LearnTests(unittest.TestCase):
    def test_correction_applies_next_time(self):
        mind = AronicMind()
        r = mind.understand("nahi chrome nahi edge kholo")
        self.assertEqual(r["route"], "learned")
        r2 = mind.understand("chrome kholo")
        self.assertEqual(r2["intents"][0]["slots"].get("app"), "edge")

    def test_preference_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "learn.json")
            learner = CorrectionLearner(path)
            out = learner.learn("mujhe hamesha dark mode pasand hai")
            self.assertEqual(out["kind"], "preference")
            again = CorrectionLearner(path)
            self.assertTrue(again.preferences)


class PlanCheckTests(unittest.TestCase):
    def test_plan_decomposition_with_confirm(self):
        steps = plan_task("files organize karo")
        self.assertGreaterEqual(len(steps), 3)
        self.assertTrue(any(s["needs_confirm"] for s in steps))

    def test_self_check_destructive(self):
        check = self_check("file_delete", {"path": "x.txt"})
        self.assertTrue(check["needs_confirm"])
        self.assertEqual(check["risk"], "high")

    def test_llm_prompt_includes_memory(self):
        prompt = llm_prompt("salam", memory_lines=["Malik CEH hai"])
        self.assertIn("CEH", prompt)


class BrainWireTests(unittest.TestCase):
    def test_brain_clarifies_before_action(self):
        brain = AronicBrain(planner_fn=lambda c: [])
        r = brain.handle("Ali ko message bhejo")
        self.assertEqual(r["status"], "needs_confirmation")
        self.assertIn("clarification", r)


if __name__ == "__main__":
    unittest.main()
