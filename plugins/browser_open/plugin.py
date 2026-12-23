
import webbrowser
class P:
 def __init__(self,c=None): pass
 def open_url(self,url=""):
  if not str(url).startswith(("https://","http://")): return {"ok":False,"error":"http/https URL chahiye"}
  return {"ok":bool(webbrowser.open(str(url))),"url":str(url)}
 def health(self): return {"ok":True,"plugin":"browser_open"}
def create_plugin(c=None): return P(c)
