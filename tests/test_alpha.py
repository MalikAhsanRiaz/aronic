import json, os, tempfile, unittest
from pathlib import Path
from aronic_core.alpha import WorkflowLibrary, MemorySettings, setup_status
from aronic_core.context_memory import ContextMemory
from aronic_core.providers import ProviderRegistry
from aronic_core.plugin_loader import PluginManager

ROOT=Path(__file__).resolve().parents[1]

class AlphaTests(unittest.TestCase):
 def test_local_models_detect(self):
  http=lambda m,u,**k:(200,{"models":[{"name":"qwen3:8b"},{"name":"llama3.2:1b"}]})
  r=ProviderRegistry(http=http); m=r.models()
  self.assertTrue(m["ok"]); self.assertEqual(m["selected"],"qwen3:8b")
 def test_local_fail_asks_cloud_consent(self):
  def http(m,u,**k): raise ConnectionError("down")
  r=ProviderRegistry(http=http); a=r.ask("salaam")
  self.assertFalse(a["ok"]); self.assertTrue(a["needs_cloud_consent"])
 def test_cloud_openai_compatible_retry_cost(self):
  calls=[]
  def http(m,u,**k):
   calls.append(u)
   if len(calls)==1: return 500,{}
   return 200,{"choices":[{"message":{"content":"jawab"}}],"usage":{"total_tokens":3}}
  r=ProviderRegistry({"mode":"cloud","model":"m1"},http=http,
    environ={"ARONIC_CLOUD_API_KEY":"test-only"})
  a=r.ask("hi"); self.assertTrue(a["ok"]); self.assertEqual(a["reply"],"jawab")
  self.assertIn("fees",a["cost_disclosure"]); self.assertEqual(len(calls),2)
 def test_cloud_url_https_only(self):
  r=ProviderRegistry()
  with self.assertRaises(ValueError): r.switch(cloud_url="http://evil.example")
 def test_workflow_conditional_import_export_schedule(self):
  with tempfile.TemporaryDirectory() as d:
   lib=WorkflowLibrary(Path(d)/"w.json")
   self.assertGreaterEqual(len(lib.list()),5)
   lib.save({"id":"x","name":"X","steps":[
     {"action":"a"},{"action":"b","condition":{"key":"go","equals":True}}]})
   self.assertEqual(len(lib.plan_steps("x",{})),1)
   self.assertEqual(len(lib.plan_steps("x",{"go":True})),2)
   data=lib.export_data()
   lib2=WorkflowLibrary(Path(d)/"w2.json"); self.assertGreater(lib2.import_data(data),5)
   lib.schedule("x","2999-01-01T00:00:00+00:00")
   self.assertEqual(lib.due(),[])
 def test_memory_disable_retention(self):
  with tempfile.TemporaryDirectory() as d:
   mem=ContextMemory(Path(d)/"m.json")
   ms=MemorySettings(Path(d)/"s.json",mem)
   ms.remember("Ali dost hai")
   ms.set_enabled(False)
   self.assertEqual(ms.search("Ali"),[])
   with self.assertRaises(PermissionError): ms.remember("x")
   ms.set_enabled(True); self.assertTrue(ms.search("Ali"))
 def test_setup_wizard(self):
  http=lambda m,u,**k:(200,{"models":[{"name":"qwen3:8b"}]})
  s=setup_status(ProviderRegistry(http=http),environ={})
  self.assertEqual(s["name"],"ARONIC AI"); self.assertTrue(s["ready"])
  self.assertTrue(any(x["id"]=="privacy" for x in s["steps"]))
 def test_example_plugins_discover_auth_honest(self):
  mgr=PluginManager(ROOT/"plugins"); mgr.discover()
  for n in ("file_ops","system_info","browser_open","gmail_plugin",
            "calendar_plugin","discord_plugin","slack_plugin"):
   self.assertIn(n,mgr.manifests,n)
   self.assertIn("config_schema",mgr.health(n))
  os.environ.pop("ARONIC_GMAIL_TOKEN",None)
  mgr.load("gmail_plugin")
  self.assertEqual(mgr.invoke("gmail_plugin","health")["status"],"auth_required")
 def test_dashboard_alpha_controls_no_v_display(self):
  html=(ROOT/"index.html").read_text(encoding="utf-8")
  for x in ("setBrain","setModel","/api/setup","/api/providers","/api/workflows"):
   self.assertIn(x,html)
  self.assertNotIn("ARONIC AI V5",html); self.assertNotIn("innerHTML",html)
 def test_docs_and_lock_exist(self):
  for f in ("docs/PROVIDERS.md","docs/API.md","docs/SDK.md","docs/SETUP.md",
            "requirements.lock",".env.example","LICENSE"):
   self.assertTrue((ROOT/f).is_file(),f)
if __name__=="__main__": unittest.main()
