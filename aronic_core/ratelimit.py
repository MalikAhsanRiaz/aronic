"""Small in-memory rate limiter for local dashboard APIs."""
import threading, time
class RateLimiter:
    def __init__(self, limit=120, window=60):
        self.limit=max(1,int(limit)); self.window=max(1,int(window))
        self._hits={}; self._lock=threading.Lock()
    def allow(self,key,now=None):
        now=time.time() if now is None else now
        with self._lock:
            hits=[t for t in self._hits.get(key,[]) if now-t<self.window]
            if len(hits)>=self.limit:
                self._hits[key]=hits; return False
            hits.append(now); self._hits[key]=hits; return True
    def reset(self,key=None):
        with self._lock:
            self._hits.pop(key,None) if key else self._hits.clear()
