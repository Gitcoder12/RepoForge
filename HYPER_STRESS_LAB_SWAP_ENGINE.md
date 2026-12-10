# Universal Swap Engine

The RepoForge swap engine is a backend-agnostic transaction coordinator for
replacing a runtime resource (for example, a model provider, worker, indexer,
or service implementation).

## Guarantees

- Authorization and compatibility are checked before activation.
- Optional state transfer runs before activation.
- The replacement is published as active only after activation and health checks pass.
- Callback exceptions fail closed.
- Failed activation/health checks invoke the optional rollback hook.
- Active-resource mapping remains unchanged on every failed attempt.
- Operations are serialized per engine instance with a re-entrant lock.
- Audit history is bounded and returned as defensive copies.

## Deliberate boundaries

The engine does not start/stop processes, unload models, move RAM, alter GPUs,
or change network routes. Those are backend-specific actions supplied through
callbacks. If activation has external side effects, callers MUST provide a
rollback callback. The engine's in-memory pointer rollback alone cannot undo
external side effects. The audit log is in-memory, not durable storage.

## Example

```python
from repoforge.swap import SwapEngine

engine = SwapEngine()
engine.register("model-provider", primary_provider)

result = engine.swap(
    "model-provider",
    standby_provider,
    compatible=lambda old, new: old.protocol == new.protocol,
    transfer_state=lambda old, new: old.export_session_state(),
    activate=lambda new, state: new.restore_and_start(state),
    healthy=lambda new: new.health_check(),
    authorize=lambda request: policy.allow(request),
    rollback=lambda old, new, state: new.stop_and_restore(old, state),
)
if not result.success:
    print(result.status, result.reason)
```

## Validation

Run `pytest tests/hyper_stress_lab/test_swap_engine.py -q`.
