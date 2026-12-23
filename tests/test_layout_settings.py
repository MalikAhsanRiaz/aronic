"""UI arrangement/settings: persistence, presets, corrupt fallback."""
import json
import pathlib
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def node(expr):
    code = "const L=require(%s);%s" % (json.dumps(str(ROOT / "ui-settings.js")), expr)
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=20)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout)


class LayoutSettings(unittest.TestCase):
    def test_defaults_and_reset(self):
        got = node("console.log(JSON.stringify(L.applyPreset({preset:'focus',density:'compact'},'reset')))")
        self.assertEqual(got["preset"], "workstation")
        self.assertTrue(got["showLeft"])

    def test_presets(self):
        focus = node("console.log(JSON.stringify(L.applyPreset(null,'focus')))")
        self.assertFalse(focus["showLeft"])
        voice = node("console.log(JSON.stringify(L.applyPreset(null,'voice')))")
        self.assertEqual(voice["density"], "spacious")

    def test_corrupt_and_migration_fallback(self):
        got = node(
            "const s={getItem:()=>'{{bad'};"
            "console.log(JSON.stringify(L.load(s)))")
        self.assertEqual(got["version"], 1)
        old = node("console.log(JSON.stringify(L.sanitize({density:'compact',fontScale:9})))")
        self.assertEqual(old["density"], "compact")
        self.assertEqual(old["fontScale"], 1.3)

    def test_persistence_roundtrip(self):
        got = node(
            "let v=null;const s={getItem:()=>v,setItem:(k,x)=>{v=x}};"
            "L.save({accent:'ember',bargeIn:false},s);"
            "console.log(JSON.stringify(L.load(s)))")
        self.assertEqual(got["accent"], "ember")
        self.assertFalse(got["bargeIn"])

    def test_wiring(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("ui-settings.css", html)
        self.assertIn("ui-settings.js", html)
        src = (ROOT / "aronic.py").read_text(encoding="utf-8")
        self.assertIn('"/ui-settings.js"', src)
        bat = (ROOT / "BUILD-APP.bat").read_text(encoding="utf-8")
        self.assertIn("ui-settings.js", bat)


if __name__ == "__main__":
    unittest.main()
