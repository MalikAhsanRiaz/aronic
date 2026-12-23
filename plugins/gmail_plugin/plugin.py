import os,json,urllib.request
def _call(url,token=None,method="GET",data=None):
    if not token: return {"ok":False,"status":"auth_required","error":"token configured nahi (env/keyring)"}
    req=urllib.request.Request(url,data=json.dumps(data).encode() if data else None,method=method,
      headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=20) as r: return {"ok":True,"status":r.status,"data":json.loads(r.read().decode() or "{}")}
    except Exception as e: return {"ok":False,"error":str(e)}

class P:
 def __init__(self,c=None): pass
 def profile(self): return _call("https://gmail.googleapis.com/gmail/v1/users/me/profile",(os.environ.get("ARONIC_GMAIL_ACCESS_TOKEN") or os.environ.get("ARONIC_GMAIL_TOKEN")))
 def health(self): return {"ok":bool((os.environ.get("ARONIC_GMAIL_ACCESS_TOKEN") or os.environ.get("ARONIC_GMAIL_TOKEN"))),"status":"connected" if (os.environ.get("ARONIC_GMAIL_ACCESS_TOKEN") or os.environ.get("ARONIC_GMAIL_TOKEN")) else "auth_required"}
def create_plugin(c=None): return P(c)
