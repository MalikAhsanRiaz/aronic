import tempfile
from pathlib import Path
from aronic_core import (ContextMemory, WorkflowEngine, PluginRegistry,
                         run_with_recovery, PlanStep, Status, ActionResult)

def test_context_memory_persists_and_ranks():
    path = Path(tempfile.mkdtemp()) / "memory.json"
    m = ContextMemory(path)
    m.remember("User prefers Urdu replies", category="preference", importance=5)
    m.remember("Uses Windows desktop", category="environment", importance=2)
    assert "Urdu" in m.search("Urdu language")[0]["text"]
    assert len(ContextMemory(path).all()) == 2

def test_context_memory_rejects_secrets():
    m = ContextMemory(Path(tempfile.mkdtemp()) / "m.json")
    try:
        m.remember("my api key is abc123"); assert False
    except ValueError: pass

def test_context_memory_forget():
    m = ContextMemory(Path(tempfile.mkdtemp()) / "m.json")
    m.remember("temporary note", category="test")
    assert m.forget("test") == 1 and m.all() == []

def test_workflow_requires_confirmation():
    called = []
    engine = WorkflowEngine(lambda step: called.append(step.action) or True)
    result = engine.run([PlanStep("files","file_delete",requires_confirmation=True)])
    assert result.status == Status.NEEDS_CONFIRMATION and called == []

def test_workflow_executes_after_confirmation():
    called = []
    engine = WorkflowEngine(lambda step: called.append(step.action) or True)
    result = engine.run([PlanStep("desktop","open_app")])
    assert result.status == Status.OK and called == ["open_app"]

def test_workflow_stops_on_failure():
    engine = WorkflowEngine(lambda step: ActionResult(Status.ERROR, "failed"))
    assert engine.run([PlanStep("desktop","open_app")]).status == Status.ERROR

def test_plugin_allowlist():
    class Demo:
        def hello(self, name): return "hi " + name
        def dangerous(self): return "no"
    registry = PluginRegistry()
    registry.register("demo", Demo(), actions=["hello"])
    assert registry.invoke("demo","hello",name="ARONIC") == "hi ARONIC"
    try:
        registry.invoke("demo","dangerous"); assert False
    except PermissionError: pass
    assert registry.unregister("demo")

def test_recovery_retries_only_transient():
    calls = []
    def op():
        calls.append(1)
        if len(calls) < 3: raise TimeoutError()
        return "ok"
    assert run_with_recovery(op, retries=2, retry_if=lambda e: isinstance(e, TimeoutError),
                             sleep=lambda _: None) == "ok"
    assert len(calls) == 3

def test_recovery_does_not_retry_unknown_error():
    calls = []
    def op():
        calls.append(1)
        raise ValueError("no")
    try:
        run_with_recovery(op, retries=3, retry_if=lambda e: isinstance(e, TimeoutError),
                          sleep=lambda _: None); assert False
    except ValueError: pass
    assert len(calls) == 1

import unittest
class V3FeaturesTests(unittest.TestCase):
    def test_all(self):
        test_context_memory_persists_and_ranks()
        test_context_memory_rejects_secrets()
        test_context_memory_forget()
        test_workflow_requires_confirmation()
        test_workflow_executes_after_confirmation()
        test_workflow_stops_on_failure()
        test_plugin_allowlist()
        test_recovery_retries_only_transient()
        test_recovery_does_not_retry_unknown_error()
if __name__ == "__main__":
    unittest.main()
