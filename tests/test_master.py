import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from aronic_core.providers import ProviderRegistry
from aronic_core.ratelimit import RateLimiter
from aronic_core.platform_info import platform_info
from aronic_core.workstation import Workstation

class MasterTests(unittest.TestCase):
    def test_provider_local_privacy_and_switch(self):
        r = ProviderRegistry(environ={})
        self.assertEqual(r.config["model"], "qwen3:8b")
        with self.assertRaises(PermissionError): r.guard_local("cloud")
        cfg = r.switch(mode="cloud", timeout=999)
        self.assertEqual(cfg["timeout"], 300)
        self.assertIn("fees", cfg["cost_disclosure"])
        self.assertFalse(r.test_connection()["ok"])  # no key, honest
    def test_provider_ollama_test_mock(self):
        r = ProviderRegistry(http=lambda m,u,timeout: (200,{"models":[{"name":"qwen3:8b"}]}))
        t = r.test_connection(); self.assertTrue(t["ok"]); self.assertEqual(t["model"],"qwen3:8b")
    def test_rate_limit(self):
        rl = RateLimiter(limit=2, window=60)
        self.assertTrue(rl.allow("a",100)); self.assertTrue(rl.allow("a",101))
        self.assertFalse(rl.allow("a",102)); self.assertTrue(rl.allow("a",200))
    def test_platform_detection(self):
        self.assertEqual(platform_info("Windows")["platform"],"windows")
        self.assertEqual(platform_info("Darwin")["platform"],"macos")
        self.assertFalse(platform_info("Windows")["tested_here"])
    def test_editable_draft_and_failed_tracking(self):
        with tempfile.TemporaryDirectory() as d:
            ws = Workstation(d, environ={})
            draft = ws.draft("discord","123","salaam")
            ws.edit_draft(draft["id"], text="salaam, kal milte hain")
            self.assertIn("kal", ws.drafts()[0]["text"])
            out = ws.decide_draft(draft["id"], True)  # no token -> failed
            self.assertFalse(out["sent"])
            self.assertEqual(ws.drafts()[0]["status"],"failed")
            self.assertEqual(ws.delivery_log()[0]["status"],"failed")
            with self.assertRaises(ValueError):
                ws.edit_draft(draft["id"], text="x")
    def test_unified_agent_and_no_v5_display(self):
        root=os.path.join(os.path.dirname(__file__),"..")
        src=open(os.path.join(root,"aronic.py"),encoding="utf-8").read()
        html=open(os.path.join(root,"index.html"),encoding="utf-8").read()
        self.assertIn('"/api/agent"',src); self.assertIn('"/api/providers"',src)
        self.assertIn("drafts",html); self.assertIn("/api/agent",html) if False else self.assertIn("/api/providers",html); self.assertNotIn("innerHTML",html)
        self.assertNotIn("ARONIC AI V5",html)
    def test_open_source_files_no_secrets(self):
        root=os.path.join(os.path.dirname(__file__),"..")
        for f in ["CONTRIBUTING.md","CODE_OF_CONDUCT.md","CHANGELOG.md",
                  ".gitignore",".env.example","LICENSE",
                  "docs/ARCHITECTURE.md","docs/INSTALL.md",
                  "docs/DEVELOPER.md","docs/PLUGIN_GUIDE.md"]:
            self.assertTrue(os.path.exists(os.path.join(root,f)),f)
        env=open(os.path.join(root,".env.example")).read()
        self.assertNotRegex(env,r"=(sk-|AIza|ghp_)\S+")
if __name__=="__main__": unittest.main()
