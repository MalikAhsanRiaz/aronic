"""Agent27: voice app hukm LLM refusal tak na jaye.

Root cause: browser ur-PK aur Whisper 'ur' Urdu script transcript
dete hain, frontend parser sirf Roman samajhta tha — hukm miss
hokar LLM tak jata tha aur jawab ata tha "main open nahi kar
sakta". Ab Urdu script -> Roman, Roman variants, backend
deterministic safety net, diagnostic screen + log file.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import aronic  # noqa: E402

HTML = (ROOT / "index.html").read_text(encoding="utf-8")
APPS = [
    {"name": "WhatsApp", "kind": "lnk", "path": "C:/WA.lnk"},
    {"name": "CapCut", "kind": "exe", "path": "C:/CapCut.exe"},
    {"name": "Visual Studio Code", "kind": "lnk", "path": "C:/Code.lnk"},
]


@unittest.skipUnless(shutil.which("node"), "node nahi hai")
class UrduScriptParserTests(unittest.TestCase):
    def parse(self, phrases):
        script = r"""
const fs=require('fs');const html=fs.readFileSync('index.html','utf8');
function grab(name){const i=html.indexOf('function '+name);
 let d=0;const j=html.indexOf('{',i);
 for(let k=j;k<html.length;k++){if(html[k]=='{')d++;
  if(html[k]=='}'&&--d==0)return html.slice(i,k+1);}}
eval(grab('isStopCommand'));eval(grab('urduToRoman'));
eval(grab('fuzzyNormalizeCommand'));eval(grab('parsePcCommand'));
const phrases=JSON.parse(process.argv[1]);
console.log(JSON.stringify(phrases.map(p=>parsePcCommand(p))));
"""
        out = subprocess.run(
            ["node", "-e", script, json.dumps(phrases)],
            cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_urdu_script_app_commands(self):
        cases = {
            "واٹس ایپ کھولو": "whatsapp_open",
            "یوٹیوب کھولو": "youtube_home",
            "یوٹیوب چلاؤ": "youtube_home",
            "فیس بک کھولو": "open_site",
            "انسٹاگرام کھولو": "open_site",
            "ٹک ٹاک کھولو": "open_site",
            "کروم کھولو": "open_app",
            "وی ایس کوڈ کھولو": "open_app",
            "کیلکولیٹر کھولو": "open_app",
            "نوٹ پیڈ کھولو": "open_app",
            "اسپوٹیفائی کھولو": "open_app",
            "کیمرہ کھولو": "open_app",
            "کیپ کٹ کھولو": "open_app",
            "واٹس ایپ اوپن کرو": "whatsapp_open",
            "واٹس ایپ بند کرو": "close_app",
        }
        results = self.parse(list(cases))
        for phrase, want in zip(cases, results):
            self.assertIsNotNone(want, phrase)
            self.assertEqual(want["action"], cases[phrase], phrase)

    def test_roman_variants(self):
        cases = {
            "whatsapp khol do": "whatsapp_open",
            "zara whatsapp khol do": "whatsapp_open",
            "chrome open kar do": "open_app",
            "mujhe whatsapp kholo": "whatsapp_open",
            "whatsapp ko kholo": "whatsapp_open",
            "whatsapp band kar do": "close_app",
        }
        results = self.parse(list(cases))
        for phrase, want in zip(cases, results):
            self.assertIsNotNone(want, phrase)
            self.assertEqual(want["action"], cases[phrase], phrase)


class BackendFallbackTests(unittest.TestCase):
    def test_urdu_unknown_app_launches_existing_launcher(self):
        ran = []
        result = aronic.voice_command_fallback(
            "کیپ کٹ کھولو", apps=APPS,
            runner=lambda cmd: ran.append(cmd),
            opener=lambda url: None, gui=None,
            sleeper=lambda s: None)
        self.assertTrue(result["handled"])
        self.assertEqual(result["action"], "open_app")
        self.assertEqual(ran, [["C:/CapCut.exe"]])

    def test_close_needs_confirm_first(self):
        result = aronic.voice_command_fallback("واٹس ایپ بند کرو")
        self.assertTrue(result["handled"])
        self.assertTrue(result["needs_confirm"])

    def test_plain_chat_not_handled(self):
        result = aronic.voice_command_fallback("aaj mausam kaisa hai")
        self.assertFalse(result["handled"])

    def test_diag_log_written(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "diag.log")
            with mock.patch.dict(os.environ,
                                 {"ARONIC_DIAG_LOG": path}):
                aronic.write_diag_log(
                    {"event": "voice", "heard": "واٹس ایپ کھولو",
                     "action": "whatsapp_open", "error": ""})
            text = Path(path).read_text(encoding="utf-8")
            self.assertIn("whatsapp_open", text)
            self.assertIn("agent29", text)


class FrontendWiringTests(unittest.TestCase):
    def test_diag_and_fallback_wired(self):
        self.assertIn('id = "voiceDiag"', HTML)
        self.assertIn("/api/voice-command", HTML)
        self.assertIn("/api/diag", HTML)
        # Whisper fallback cached status par nahi rukta
        self.assertNotIn("if(serverStatus.whisper_available) "
                         "return await whisperOnce();", HTML)
        # error bol kar bhi bataya jata hai, sirf toast nahi
        self.assertIn('speak("Nahi ho saka Malik: " + e.message)',
                      HTML)
        # interim transcript phenka nahi jata
        self.assertIn("(finalText || interimText)", HTML)

    def test_http_diag_and_voice_command(self):
        server = aronic.make_server(0, lan=False)
        thread = threading.Thread(target=server.serve_forever,
                                  daemon=True)
        thread.start()
        try:
            base = "http://127.0.0.1:%d" % server.server_address[1]
            with urllib.request.urlopen(base + "/api/status",
                                        timeout=5) as res:
                status = json.loads(res.read())
            self.assertEqual(status["build"], "2026-12-24-agent29")
            for path, body in (
                    ("/api/diag", {"event": "voice",
                                   "diag": {"heard": "test"}}),
                    ("/api/voice-command",
                     {"command": "aaj mausam kaisa hai"})):
                req = urllib.request.Request(
                    base + path,
                    data=json.dumps(body).encode(),
                    headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=5) as res:
                    data = json.loads(res.read())
                self.assertTrue(data["ok"], path)
            self.assertFalse(data["handled"])
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
