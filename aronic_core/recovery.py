"""Small bounded retry helper for transient, explicitly idempotent operations."""
from __future__ import annotations
import time

def run_with_recovery(operation, *, retries=1, retry_if=None, delay=0.15,
                      sleep=time.sleep):
    """Run operation; retry only when caller marks it idempotent/transient.

    ``retry_if(exception)`` decides whether an exception is transient.
    Side-effecting operations should not use this helper.
    """
    if not callable(operation): raise TypeError("operation must be callable")
    attempts = max(0, min(int(retries), 5))
    for attempt in range(attempts + 1):
        try: return operation()
        except Exception as exc:
            if attempt >= attempts or retry_if is None or not retry_if(exc):
                raise
            sleep(max(0.0, float(delay)) * (2 ** attempt))


import concurrent.futures, json, os, tempfile
from pathlib import Path

def classify_error(exc):
    if isinstance(exc, TimeoutError): return "timeout"
    if isinstance(exc, (ConnectionError, OSError)): return "transient_io"
    if isinstance(exc, PermissionError): return "permission"
    if isinstance(exc, (ValueError, TypeError, KeyError)): return "invalid_input"
    return "unknown"

def is_transient(exc):
    return classify_error(exc) in ("timeout","transient_io")

def run_with_timeout(operation, timeout=10):
    """Run in a worker thread; timeout raises TimeoutError (thread may finish
    in background, so only use for idempotent/read operations)."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        return ex.submit(operation).result(timeout=max(0.01,float(timeout)))

class CheckpointStore:
    """Atomic JSON checkpoint for multi-step tasks (resume after failure)."""
    def __init__(self, path): self.path=Path(path)
    def save(self, task_id, state):
        data=self.load_all(); data[str(task_id)]=state
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=str(self.path.parent),suffix=".tmp")
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f: json.dump(data,f,ensure_ascii=False)
            os.replace(tmp,self.path)
        except BaseException:
            try: os.unlink(tmp)
            except OSError: pass
            raise
    def load_all(self):
        try:
            d=json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
            return d if isinstance(d,dict) else {}
        except (OSError,ValueError): return {}
    def load(self, task_id): return self.load_all().get(str(task_id))
    def clear(self, task_id):
        data=self.load_all(); existed=data.pop(str(task_id),None) is not None
        if existed:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            self.path.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")
        return existed
