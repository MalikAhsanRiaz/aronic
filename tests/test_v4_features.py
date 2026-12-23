import json, tempfile, unittest
from pathlib import Path
from aronic_core import (ContextMemory, PluginManager, ProviderChain,
                         TaskManager, ConversationContext, VoiceSettings,
                         pick_ollama_model, CheckpointStore, classify_error)
from aronic_core.models import PlanStep, Status, ActionResult
from aronic_core.workflow import WorkflowEngine
from aronic_core.recovery import run_with_timeout
from aronic_core.voice import WakeWordDetector
from aronic_core.intent import parse_intents

ROOT = Path(__file__).resolve().parent.parent

class MemoryV4Tests(unittest.TestCase):
    def test_export_import_update_stats(self):
        d = Path(tempfile.mkdtemp())
        m = ContextMemory(d/"m.json")
        m.remember("Prefers Roman Urdu", category="preference", importance=5)
        m.remember("Prefers Roman Urdu", category="preference", importance=5)
        self.assertEqual(m.stats()["count"], 1)  # dedupe
        data = m.export_data()
        m2 = ContextMemory(d/"m2.json")
        self.assertEqual(m2.import_data(data), 1)
        m.update("Prefers Roman Urdu", "Prefers Urdu script")
        self.assertIn("Urdu script", m.search("Urdu")[0]["text"])

class PluginV4Tests(unittest.TestCase):
    def test_sample_plugin_discovery_invoke_disable(self):
        mgr = PluginManager(ROOT/"plugins")
        mgr.load_all_enabled()
        names = [p["name"] for p in mgr.list()]
        self.assertIn("sample_echo", names)
        self.assertEqual(mgr.invoke("sample_echo", "echo", text="salaam")["text"], "salaam")
        with self.assertRaises(PermissionError):
            mgr.invoke("sample_echo", "dangerous")
        mgr.set_enabled("sample_echo", False)
        with self.assertRaises(PermissionError):
            mgr.invoke("sample_echo", "echo", text="x")
        mgr.set_enabled("sample_echo", True)  # restore state for user

class BrainV4Tests(unittest.TestCase):
    def test_provider_fallback_and_qwen_pick(self):
        chain = ProviderChain([("cloud", lambda p,c: (_ for _ in ()).throw(ConnectionError("down"))),
                               ("local", lambda p,c: "jawab")])
        r = chain.ask("salaam")
        self.assertTrue(r["ok"]); self.assertEqual(r["provider"], "local")
        self.assertEqual(pick_ollama_model(["llama3.2:1b","qwen3:8b"]), "qwen3:8b")
    def test_conversation_context_memory(self):
        d = Path(tempfile.mkdtemp()); m = ContextMemory(d/"m.json")
        m.remember("Malik ko Roman Urdu pasand hai", category="preference")
        ctx = ConversationContext(memory=m)
        ctx.add("user", "salaam")
        self.assertIn("Roman Urdu", ctx.prompt_context("Roman Urdu"))

class TaskV4Tests(unittest.TestCase):
    def test_task_progress_and_verify(self):
        seen = []
        tm = TaskManager(lambda step: ActionResult(Status.OK, "done"))
        tid = tm.start([PlanStep("desktop","open_app"), PlanStep("browser","open_url")])
        state = tm.wait(tid, 5)
        self.assertEqual(state["status"], "ok"); self.assertEqual(state["done"], 2)
    def test_workflow_verify_fail_stops(self):
        eng = WorkflowEngine(lambda step: True)
        r = eng.run([PlanStep("desktop","open_app")], verify=lambda s,res: False)
        self.assertEqual(r.status, Status.ERROR)
    def test_recovery_classify_timeout_checkpoint(self):
        self.assertEqual(classify_error(TimeoutError()), "timeout")
        self.assertEqual(run_with_timeout(lambda: 7, timeout=2), 7)
        d = Path(tempfile.mkdtemp()); cp = CheckpointStore(d/"cp.json")
        cp.save("t1", {"done": 1}); self.assertEqual(cp.load("t1")["done"], 1)
        self.assertTrue(cp.clear("t1"))

class VoiceV4Tests(unittest.TestCase):
    def test_voice_settings_mic(self):
        v = VoiceSettings(microphone_id="mic1", continuous_listening=False)
        self.assertEqual(v.mic_constraints()["audio"]["deviceId"], {"exact":"mic1"})
        self.assertTrue(v.noise_suppression)
        self.assertEqual(VoiceSettings.from_dict(v.to_dict()).microphone_id, "mic1")

class ServerV4Tests(unittest.TestCase):
    def test_v4_endpoints_and_dashboard(self):
        src = (ROOT/"aronic.py").read_text(encoding="utf-8")
        for ep in ("/api/v4/status","/api/v4/memory","/api/v4/plugins","/api/v4/task","/api/v4/stop"):
            self.assertIn(ep, src)
        self.assertIn('OLLAMA_PREFERRED_MODEL = "qwen3:8b"', src)
        html = (ROOT/"index.html").read_text(encoding="utf-8")
        for marker in ("v4Status","v4StopBtn","micSelect","PREFERRED_MODEL","Developed by"):
            self.assertIn(marker, html)

class BrandingTests(unittest.TestCase):
    def test_name_is_aronic_ai(self):
        html = (ROOT/"index.html").read_text(encoding="utf-8")
        readme = (ROOT/"README.md").read_text(encoding="utf-8")
        self.assertIn("<title>ARONIC AI", html)
        self.assertTrue(readme.startswith("# ARONIC AI"))
        # Simple naam: display mein version nahi, internal API raste
        # compatibility ke liye waisay hi rehte hain.
        docs = "\n".join((ROOT/"docs"/name).read_text(encoding="utf-8")
                         for name in ("WORKSTATION.md",))
        env = (ROOT/"connectors.example.env").read_text(encoding="utf-8")
        for shown in (html, readme, docs, env):
            self.assertNotIn("ARONIC AI V5", shown)
            self.assertNotIn(" V5 ", shown)
            self.assertNotIn(" V5\n", shown)
        self.assertIn("ARONIC AI — Communication Center", html)
        self.assertIn("/api/v5/status", html)
    def test_wake_aroni_and_aronic_both(self):
        w = WakeWordDetector()
        for text in ("Hey Aroni chrome kholo", "Hey Aronic chrome kholo"):
            self.assertTrue(w.detect(text), text)
            self.assertEqual(w.strip_wake(text), "chrome kholo")
        for text in ("Aroni Stop", "Aronic Stop"):
            self.assertEqual(parse_intents(text)[0].name, "emergency_stop")

if __name__ == "__main__":
    unittest.main()
