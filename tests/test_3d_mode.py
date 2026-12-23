"""Optional Ursina 3D mode (build 2026-12-24-agent20)."""
import ast
import importlib.util
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("aronic_3d", ROOT / "aronic_3d.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)  # ursina missing ho tab bhi import chalega


class Test3DMode(unittest.TestCase):
    def test_syntax_and_import_guard(self):
        ast.parse((ROOT / "aronic_3d.py").read_text(encoding="utf-8"))
        src = (ROOT / "aronic_3d.py").read_text(encoding="utf-8")
        self.assertIn("except ImportError", src)
        self.assertIn("pip install ursina", src)

    def test_cards_map_to_real_views(self):
        views = {v for _t, v, _i, _x, _y in mod.MODULES}
        self.assertEqual(views, {"chat", "voice", "vision", "operator",
                                 "research", "memory", "guardian", "system"})
        self.assertEqual(mod.view_url("chat"),
                         "http://127.0.0.1:8765/#chat")

    def test_status_no_fake_data(self):
        self.assertIn("offline", mod.status_lines(None)[0])
        lines = mod.status_lines({"build": "x", "whisper_available": True,
                                  "ollama": {"model": "qwen3:8b"}})
        self.assertIn("qwen3:8b", " ".join(lines))

    def test_optional_dependency_noted(self):
        req = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("# ursina", req)
        self.assertTrue((ROOT / "START-3D.bat").exists())


if __name__ == "__main__":
    unittest.main()
