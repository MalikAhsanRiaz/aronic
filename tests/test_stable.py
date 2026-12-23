import tempfile,time,unittest
from pathlib import Path
from aronic_core.beta import VisionService,ComputerOperator
from aronic_core.stable import readiness,windows_checklist,risk_level,dependency_report
PNG=b"\x89PNG\r\n\x1a\n"+b"0"*40
class Stable(unittest.TestCase):
 def test_windows_honest(self):
  d=windows_checklist(); self.assertFalse(d["verified_on_real_windows"]); self.assertTrue(d["items"])
 def test_risk(self):
  self.assertTrue(risk_level("high")["requires_approval"]); self.assertFalse(risk_level("safe")["requires_approval"])
 def test_vision_denial_invalid_model_fail(self):
  v=VisionService(http=lambda *a,**k: (_ for _ in ()).throw(OSError("down")))
  with self.assertRaises(PermissionError): v.camera_start(False)
  with self.assertRaises(PermissionError): v.capture_screen(False)
  with self.assertRaises(ValueError): v.analyze(b"not image")
  out=v.analyze(PNG); self.assertTrue(out["ok"]); self.assertIn("down",v.model_error)
 def test_operator_timeout_stop(self):
  with tempfile.TemporaryDirectory() as td:
   op=ComputerOperator(state_dir=td,roots=[td],executor=lambda a,args: time.sleep(1))
   with self.assertRaises(TimeoutError): op.execute("open_app",{"app":"x"},timeout=0.05)
   self.assertTrue(op.stopped)
 def test_readiness_deps(self):
  d=readiness(); self.assertTrue(d["local_ai_default"]); self.assertTrue(dependency_report())
 def test_templates_exist(self):
  root=Path(__file__).resolve().parents[1]
  for p in [".github/ISSUE_TEMPLATE/bug_report.md",".github/pull_request_template.md","docs/STABLE.md","docs/TROUBLESHOOTING.md"]:
   self.assertTrue((root/p).is_file(),p)
if __name__=="__main__": unittest.main()
