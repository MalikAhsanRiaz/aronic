
import os
class P:
 def __init__(self,c=None): self.c=c or {}
 def list_downloads(self):
  d=os.path.join(os.path.expanduser("~"),"Downloads")
  return {"ok":True,"files":sorted(os.listdir(d))[:100] if os.path.isdir(d) else []}
 def health(self): return {"ok":True,"plugin":"file_ops"}
def create_plugin(c=None): return P(c)
