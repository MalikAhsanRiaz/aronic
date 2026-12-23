"""ARONIC AI stable readiness: honest checklist, risk, timeouts, deps."""
from __future__ import annotations
import importlib.metadata as md, platform, sys, time
RISK={"safe":0,"normal":1,"sensitive":2,"high":3}
def risk_level(level): return {"level":level,"score":RISK.get(level,3),"requires_approval":RISK.get(level,3)>=2,"warning":"Sensitive action hai; preview parh kar approve karo." if RISK.get(level,3)>=2 else ""}
def windows_checklist():
    win=platform.system()=="Windows"
    items=["startup/shutdown","installer/uninstaller","setup wizard","Ollama detection","mic/camera permission","screenshot","desktop automation","file operations","browser automation","process management"]
    return {"platform":platform.system(),"windows":win,"verified_on_real_windows":False,
      "items":[{"name":i,"status":"NOT VERIFIED" if not win else "MANUAL CHECK REQUIRED"} for i in items],
      "note":"Real Windows 10/11 hardware test yahan nahi hua; Malik ke laptop par checklist se confirm hoga."}
def dependency_report(names=("edge-tts","pywebview","faster-whisper","Pillow","psutil","keyring")):
    out=[]
    for n in names:
        try:
            d=md.metadata(n); out.append({"name":n,"version":md.version(n),"license":d.get("License") or "unknown","installed":True})
        except Exception: out.append({"name":n,"installed":False,"license":"not installed"})
    return out
def readiness(started=None):
    return {"ok":True,"name":"ARONIC AI","python":sys.version.split()[0],"platform":platform.platform(),
      "uptime_s":round(time.time()-started,2) if started else None,
      "windows":windows_checklist(),"dependencies":dependency_report(),
      "local_ai_default":True,"cloud_requires_consent":True,
      "partial":["live external accounts","real Windows hardware","macOS hardware","hosted marketplace"]}
