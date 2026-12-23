# Aroni V3 core additions

V3 adds reusable, tested Python core APIs while preserving the existing desktop
UI, launchers and adapters.

## Added modules

- `aronic_core.context_memory.ContextMemory`: local JSON context memory with
  importance weighting, keyword relevance, categories, expiry, forgetting and
  secret-like text rejection. This is local lexical retrieval, not embeddings
  or autonomous LLM memory.
- `aronic_core.workflow.WorkflowEngine`: sequential declarative workflows
  over supplied `PlanStep` objects/dicts. It stops on failure, emergency stop
  and unconfirmed sensitive actions. The host application must provide the
  executor callback; it does not execute arbitrary shell/Python code.
- `aronic_core.plugins.PluginRegistry`: explicit in-process adapter registry
  with action allow-lists. Plugins must be registered by trusted application
  code; this is not a third-party marketplace or sandbox.
- `aronic_core.recovery.run_with_recovery`: bounded retry helper. Use only for
  idempotent operations and supply a transient-error predicate. Do not retry
  message sending, purchases, deletion or other side effects.

## Example

```python
from aronic_core import ContextMemory, WorkflowEngine, PluginRegistry
from aronic_core.models import PlanStep
from pathlib import Path

memory = ContextMemory(Path.home() / ".aronic" / "context.json")
memory.remember("Prefers Roman Urdu replies", category="preference", importance=5)
relevant = memory.search("reply language")

# Supply a trusted executor that dispatches to existing Aroni adapters.
engine = WorkflowEngine(executor=my_adapter_dispatch)
result = engine.run(
    [PlanStep(tool="desktop", action="open_app", args={"name": "notepad"})]
)
```

Sensitive steps require `confirm=lambda step: user_confirmed(step)`.

## Verification

The full Python test suite was run on the development environment:
**301 passed**. This verifies automated Python tests, not Windows desktop,
microphone, speaker, external accounts, or installer behaviour. The new APIs
are available to application code; they are not yet wired into every existing
UI control or background voice loop.
