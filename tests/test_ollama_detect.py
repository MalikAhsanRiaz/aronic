"""Model detection (build 2026-12-24-agent29).

Malik ke PC par qwen3:8b installed tha (ollama list confirm) lekin
Aronic "model not found" deta tha — purani saved setting installed
model ko override kar deti thi. Ye tests mock Ollama server se
asal /api/tags scenario chalate hain.
"""
import http.server
import json
import os
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


class _MockOllama(http.server.BaseHTTPRequestHandler):
    models = [{"name": "qwen3:8b"}]
    last_generate_model = None

    def log_message(self, *args):
        pass

    def do_GET(self):
        body = json.dumps({"models": self.models}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(length) or b"{}")
        type(self).last_generate_model = payload.get("model")
        body = json.dumps({"response": "salam", "done": True}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


class PickModelTests(unittest.TestCase):
    def test_qwen_wins_over_stale_saved(self):
        import aronic
        self.assertEqual(
            aronic.pick_ollama_model(["qwen3:8b"], "llama3.2:1b"),
            "qwen3:8b")

    def test_any_installed_fallback(self):
        import aronic
        self.assertEqual(
            aronic.pick_ollama_model(["mistral:7b"], "gone:1b"),
            "mistral:7b")
        self.assertEqual(aronic.pick_ollama_model([], "qwen3:8b"), "")

    def test_normalization_latest_and_case(self):
        import aronic
        self.assertEqual(
            aronic.pick_ollama_model(["Qwen3:8B"], ""), "Qwen3:8B")
        self.assertEqual(
            aronic.pick_ollama_model(["llama3.2:latest"], "llama3.2"),
            "llama3.2:latest")

    def test_providers_pick_same_rules(self):
        from aronic_core.providers import pick_ollama_model
        self.assertEqual(
            pick_ollama_model(["qwen3:8b"], "purana:model"), "qwen3:8b")


class MockOllamaServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), _MockOllama)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        import aronic
        self.aronic = aronic
        self.old_url = aronic.OLLAMA_URL
        aronic.OLLAMA_URL = "http://127.0.0.1:%d" % self.port
        aronic._ollama_cache.update(at=0.0, data=None)
        _MockOllama.models = [{"name": "qwen3:8b"}]

    def tearDown(self):
        self.aronic.OLLAMA_URL = self.old_url
        self.aronic._ollama_cache.update(at=0.0, data=None)

    def test_status_detects_qwen(self):
        st = self.aronic.ollama_status(force=True)
        self.assertTrue(st["ok"])
        self.assertEqual(st["models"], ["qwen3:8b"])
        self.assertEqual(st["selected"], "qwen3:8b")
        self.assertEqual(st["error"], "")

    def test_preload_uses_qwen(self):
        self.assertEqual(self.aronic.preload_ollama(), "qwen3:8b")
        self.assertEqual(_MockOllama.last_generate_model, "qwen3:8b")

    def test_no_models_clear_urdu_error(self):
        _MockOllama.models = []
        st = self.aronic.ollama_status(force=True)
        self.assertFalse(st["ok"])
        self.assertIn("ollama pull qwen3:8b", st["error"])

    def test_offline_clear_urdu_error(self):
        self.aronic.OLLAMA_URL = "http://127.0.0.1:9"
        st = self.aronic.ollama_status(force=True)
        self.assertFalse(st["ok"])
        self.assertIn("Ollama band hai", st["error"])

    def test_provider_ask_fixes_stale_model(self):
        from aronic_core.providers import ProviderRegistry
        reg = ProviderRegistry(
            {"model": "purana:model",
             "ollama_url": "http://127.0.0.1:%d" % self.port})
        out = reg.ask("salam")
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["model"], "qwen3:8b")
        self.assertEqual(_MockOllama.last_generate_model, "qwen3:8b")


class UiDetectionTests(unittest.TestCase):
    def test_stale_setting_corrected_in_ui(self):
        html = read("index.html")
        self.assertIn("pickOllamaModel(settings.ollamaModel)", html)
        self.assertIn("await refreshOllamaModels();", html)
        self.assertIn("tayyar hai", html)
        self.assertIn("2026-12-24-agent29", html)

    def test_backend_proxy_fixes_model(self):
        src = read("aronic.py")
        self.assertIn('payload["model"] = pick_ollama_model(', src)
        self.assertIn('"ollama": ollama_status()', src)


if __name__ == "__main__":
    unittest.main()
