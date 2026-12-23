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
 def me(self):
  t=(os.environ.get("ARONIC_DISCORD_BOT_TOKEN") or os.environ.get("ARONIC_DISCORD_TOKEN"))
  if not t: return {"ok":False,"status":"auth_required"}
  req=urllib.request.Request("https://discord.com/api/v10/users/@me",headers={"Authorization":"Bot "+t})
  try:
   with urllib.request.urlopen(req,timeout=20) as r: return {"ok":True,"data":json.loads(r.read().decode() or "{}")}
  except Exception as e: return {"ok":False,"error":str(e)}
 def health(self): return {"ok":bool((os.environ.get("ARONIC_DISCORD_BOT_TOKEN") or os.environ.get("ARONIC_DISCORD_TOKEN"))),"status":"connected" if (os.environ.get("ARONIC_DISCORD_BOT_TOKEN") or os.environ.get("ARONIC_DISCORD_TOKEN")) else "auth_required"}
def create_plugin(c=None): return P(c)
