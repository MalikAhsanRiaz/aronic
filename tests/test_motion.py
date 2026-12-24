"""Magical motion har cheez mein (build agent11)."""
import os, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()

class MotionTests(unittest.TestCase):
    def test_entrance_stagger_and_view_transition(self):
        self.assertIn("magic-rise", HTML)
        self.assertIn("calc(var(--i,0)*55ms)", HTML)
        self.assertIn("magic-view", HTML)
        self.assertIn("staggerSel", HTML)

    def test_robot_alive(self):
        for name in ("magic-blink", "magic-heart", "magic-ear",
                     "magic-base", "magic-sparkle"):
            self.assertIn(name, HTML)

    def test_ripple_press_hover_shimmer_counters(self):
        for name in ("magic-ripple", "motionMagic", "countUp",
                     "magic-shimmer", "magic-msg-l", "magic-msg-r",
                     "magic-status"):
            self.assertIn(name, HTML)
        self.assertIn("button:active:not(:disabled)", HTML)

    def test_no_nerve_connections(self):
        # Malik: nerves khatam — koi nerve line/pulse nahi bachi
        self.assertNotIn("nerve", HTML.lower())
        self.assertIn(".agent-tile::after{content:none", HTML)

    def test_smooth_no_glitch(self):
        self.assertIn("agent11: glitch khatam, smooth 60fps", HTML)
        self.assertIn("backdrop-filter:blur(8px)", HTML)
        self.assertIn("will-change:transform", HTML)
        self.assertIn("for(let k = 0; k < 6; k++)", HTML)

    def test_reduced_motion_and_marker(self):
        self.assertIn("prefers-reduced-motion:reduce", HTML)
        self.assertIn(".sparkle{display:none}", HTML)
        self.assertIn("2026-12-24-agent24", HTML)
        self.assertNotIn("2026-12-23-agent11", HTML)

if __name__ == "__main__":
    unittest.main()
