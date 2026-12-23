
import platform,sys
class P:
 def __init__(self,c=None): pass
 def info(self): return {"ok":True,"platform":platform.system(),"python":sys.version.split()[0]}
 def health(self): return {"ok":True,"plugin":"system_info"}
def create_plugin(c=None): return P(c)
