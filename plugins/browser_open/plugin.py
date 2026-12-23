
import webbrowser
class P:
 def __init__(self,c=None): pass
 def open_url(self,url=""):
  from urllib.parse import urlparse
  u=urlparse(str(url))
  if u.scheme not in ("https","http") or not u.hostname: return {"ok":False,"error":"http/https URL chahiye"}
  if u.hostname in ("localhost","127.0.0.1","::1") or u.hostname.startswith(("192.168.","10.","172.")): return {"ok":False,"error":"local/LAN URL allowed nahi"}
  return {"ok":bool(webbrowser.open(str(url))),"url":str(url)}
 def health(self): return {"ok":True,"plugin":"browser_open"}
def create_plugin(c=None): return P(c)
