"""Background multi-step tasks with progress, cancel and checkpoints."""
from __future__ import annotations
import threading, time, uuid
from .workflow import WorkflowEngine
from .models import Status

class TaskManager:
    def __init__(self, executor, permissions=None, checkpoints=None, audit=None):
        self.executor = executor
        self.permissions = permissions
        self.checkpoints = checkpoints
        self.audit = audit
        self._tasks = {}
        self._lock = threading.Lock()

    def _record(self, event, **fields):
        if self.audit:
            try: self.audit.record(event, **fields)
            except Exception: pass

    def start(self, steps, *, confirm=None, verify=None, name="task"):
        task_id = uuid.uuid4().hex[:12]
        engine = WorkflowEngine(self.executor, permissions=self.permissions)
        state = {"id": task_id, "name": name, "status": "running",
                 "total": len(steps), "done": 0, "current": "",
                 "completed": [], "message": "", "started_at": time.time()}
        with self._lock:
            self._tasks[task_id] = {"state": state, "engine": engine}
        def progress(index, step, phase):
            state["current"] = getattr(step, "action", str(step))
            if phase == "done":
                state["done"] = index + 1
            if self.checkpoints:
                self.checkpoints.save(task_id, {k: state[k] for k in
                    ("id","name","status","total","done","current")})
        def run():
            result = engine.run(steps, confirm=confirm, progress=progress, verify=verify)
            state["status"] = result.status.value if hasattr(result.status, "value") else str(result.status)
            state["completed"] = result.completed
            state["done"] = len(result.completed)
            state["message"] = result.message
            state["finished_at"] = time.time()
            if self.checkpoints and state["status"] == Status.OK.value:
                self.checkpoints.clear(task_id)
            self._record("task_finished", task=task_id, status=state["status"])
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        state["thread"] = thread
        return task_id

    def get(self, task_id):
        item = self._tasks.get(str(task_id))
        if not item:
            return None
        return {k: v for k, v in item["state"].items() if k != "thread"}

    def cancel(self, task_id):
        item = self._tasks.get(str(task_id))
        if not item:
            return False
        item["engine"].cancel()
        item["state"]["message"] = "cancel manga gaya"
        return True

    def stop_all(self):
        for item in self._tasks.values():
            item["engine"].cancel()
        if self.permissions and hasattr(self.permissions, "emergency_stop"):
            self.permissions.emergency_stop()
        self._record("emergency_stop")
        return len(self._tasks)

    def list(self):
        return [self.get(tid) for tid in self._tasks]

    def wait(self, task_id, timeout=10):
        item = self._tasks.get(str(task_id))
        if item and "thread" in item["state"]:
            item["state"]["thread"].join(timeout)
        return self.get(task_id)
