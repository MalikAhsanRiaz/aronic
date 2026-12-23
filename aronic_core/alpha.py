"""ARONIC AI open-source alpha: setup wizard, workflows, memory settings.

Stdlib only. No secrets are stored here; cloud keys stay in env/keyring.
"""
from __future__ import annotations
import importlib.util, json, os, platform, shutil, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from .platform_info import platform_info
from .providers import PREFERRED_OLLAMA_MODEL
from .scheduler import TaskScheduler

EXAMPLE_WORKFLOWS = [
 {"id":"email_summary","name":"Email summarization","steps":[
   {"tool":"connector","action":"messages","args":{"platform":"gmail"},"description":"Gmail parho"},
   {"tool":"connector","action":"summary","args":{},"description":"Summary banao"}]},
 {"id":"meeting_prep","name":"Meeting preparation","steps":[
   {"tool":"connector","action":"meetings","args":{},"description":"Meetings dekho"}]},
 {"id":"daily_summary","name":"Daily task summary","steps":[
   {"tool":"connector","action":"summary","args":{},"description":"Aaj ki summary"}]},
 {"id":"file_organize","name":"File organization","steps":[
   {"tool":"files","action":"organize_preview","args":{},"description":"Downloads preview",
    "requires_confirmation":True}]},
 {"id":"message_draft","name":"Message drafting","steps":[
   {"tool":"connector","action":"pending_replies","args":{},"description":"Drafts banao, bhejna approval se",
    "requires_confirmation":True}]},
]

class WorkflowLibrary:
    """Reusable workflows: conditional steps, schedule, import/export."""
    def __init__(self, path):
        self.path=Path(path); self.scheduler=TaskScheduler(
            str(self.path.with_name("workflow-schedule.json")))
        self._items={w["id"]:dict(w) for w in EXAMPLE_WORKFLOWS}
        try:
            data=json.loads(self.path.read_text(encoding="utf-8"))
            for w in data.get("workflows",[]):
                if isinstance(w,dict) and w.get("id"): self._items[w["id"]]=w
        except Exception: pass
    def _save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.path.write_text(json.dumps({"workflows":list(self._items.values())},
            ensure_ascii=False,indent=2),encoding="utf-8")
    @staticmethod
    def _validate(w):
        if not isinstance(w,dict) or not str(w.get("id","")).strip():
            raise ValueError("workflow id chahiye")
        steps=w.get("steps")
        if not isinstance(steps,list) or not steps: raise ValueError("steps chahiye")
        for s in steps:
            if not isinstance(s,dict) or not s.get("action"):
                raise ValueError("har step mein action chahiye")
            cond=s.get("condition")
            if cond is not None and not isinstance(cond,dict):
                raise ValueError("condition object ho")
        return {"id":str(w["id"])[:60],"name":str(w.get("name") or w["id"])[:100],
                "steps":steps,"retry":max(0,min(3,int(w.get("retry",0))))}
    def list(self): return [dict(w) for w in self._items.values()]
    def save(self,w):
        w=self._validate(w); self._items[w["id"]]=w; self._save(); return dict(w)
    def delete(self,wid):
        if wid not in self._items: raise KeyError("workflow nahi mila")
        del self._items[wid]; self._save(); return True
    def export_data(self): return {"version":1,"workflows":self.list()}
    def import_data(self,data):
        items=data.get("workflows") if isinstance(data,dict) else data
        if not isinstance(items,list): raise ValueError("workflows list chahiye")
        n=0
        for w in items: self.save(w); n+=1
        return n
    def schedule(self,wid,run_at):
        if wid not in self._items: raise KeyError("workflow nahi mila")
        return self.scheduler.add("workflow:"+wid,run_at,{"workflow_id":wid})
    def due(self): return self.scheduler.due()
    def plan_steps(self,wid,context=None):
        """Conditional steps: condition {key,equals} context se match ho tabhi."""
        if wid not in self._items: raise KeyError("workflow nahi mila")
        ctx=context or {}; out=[]
        for s in self._items[wid]["steps"]:
            cond=s.get("condition")
            if cond and ctx.get(cond.get("key"))!=cond.get("equals"): continue
            out.append(dict(s))
        return out

class MemorySettings:
    """Enable/disable + retention. Disabled ho to remember/search band."""
    def __init__(self,path,memory):
        self.path=Path(path); self.memory=memory
        self.data={"enabled":True,"retention_days":0}
        try: self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        except Exception: pass
    def _save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.path.write_text(json.dumps(self.data,indent=2),encoding="utf-8")
    def status(self): return {**self.data,"stats":self.memory.stats(),
        "note":"Memory local hai; password/API key yaad mein save nahi hota."}
    def set_enabled(self,enabled):
        self.data["enabled"]=bool(enabled); self._save(); return self.status()
    def set_retention(self,days):
        self.data["retention_days"]=max(0,min(3650,int(days))); self._save()
        return self.apply_retention()
    def apply_retention(self):
        days=int(self.data.get("retention_days") or 0); removed=0
        if days:
            cutoff=datetime.now(timezone.utc)-timedelta(days=days)
            for item in list(self.memory.all()):
                try:
                    if datetime.fromisoformat(item["created_at"])<cutoff:
                        removed+=self.memory.forget(item["text"])
                except Exception: pass
        return {**self.status(),"retention_removed":removed}
    def remember(self,*a,**k):
        if not self.data["enabled"]: raise PermissionError("Memory band hai; pehle ON karo")
        return self.memory.remember(*a,**k)
    def search(self,*a,**k):
        if not self.data["enabled"]: return []
        return self.memory.search(*a,**k)

def setup_status(provider_registry=None, environ=None):
    env=environ if environ is not None else os.environ
    info=platform_info()
    deps={m: bool(importlib.util.find_spec(m)) for m in
          ("keyring","psutil","PIL","qrcode")}
    ollama_bin=bool(shutil.which("ollama"))
    models=[]; ollama_ok=False; err=""
    if provider_registry is not None:
        try:
            m=provider_registry.models(); models=m.get("models",[])
            ollama_ok=bool(m.get("ok")); err=m.get("error","")
        except Exception as exc: err=str(exc)
    steps=[
      {"id":"os","label":"Operating system","ok":True,"detail":info["platform"]},
      {"id":"python","label":"Python 3.10+","ok":sys.version_info>=(3,10),
       "detail":sys.version.split()[0]},
      {"id":"ollama","label":"Ollama local AI","ok":ollama_ok or ollama_bin,
       "detail":("models: "+", ".join(models[:8])) if models else
       ("Ollama install karo, phir: ollama pull "+PREFERRED_OLLAMA_MODEL)},
      {"id":"model","label":"Default model "+PREFERRED_OLLAMA_MODEL,
       "ok":PREFERRED_OLLAMA_MODEL in models,
       "detail":"ollama pull "+PREFERRED_OLLAMA_MODEL},
      {"id":"cloud","label":"Cloud AI (optional)",
       "ok":bool(env.get("ARONIC_CLOUD_API_KEY")),
       "detail":"Optional hai; key env/keyring mein rakho, fees provider ki hongi."},
      {"id":"privacy","label":"Privacy","ok":True,
       "detail":"Local default hai. Cloud par data sirf tumhari ijazat se jayega."},
    ]
    return {"name":"ARONIC AI","platform":info,"python":sys.version.split()[0],
      "dependencies":deps,"ollama_installed":ollama_bin,"ollama_ok":ollama_ok,
      "models":models,"error":err,"steps":steps,
      "ready":steps[1]["ok"],
      "install":{"windows":"BUILD-APP.bat phir INSTALL-APP.bat (Y)",
        "linux":"pip install -r requirements.txt && python aronic.py",
        "macos":"pip install -r requirements.txt && python aronic.py (desktop automation limited, untested)"}}
