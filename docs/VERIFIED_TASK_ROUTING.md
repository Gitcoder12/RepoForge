# Verified task routing

RepoForge's model selector can now be used for an explicit task-scoped provider call through `AIOrchestrator.generate_for_task`.

## Contract

1. The caller supplies a task specification, exact candidate model IDs, and benchmark records.
2. The selector filters by task tier, quality/reliability thresholds, sample count, and safety-monitor compatibility.
3. Realtime tasks select the lowest measured p95 latency among qualified fast-tier candidates.
4. The selected provider must already be registered and enabled.
5. The selected model ID is passed explicitly to that provider.
6. The result reports selected provider/model, selection reason, measured call latency, and the benchmark provenance fields.

## Example

```python
outcome = orchestrator.generate_for_task(
    prompt,
    TaskSpec("interactive", urgency="realtime", minimum_quality=0.90),
    models,
    benchmarks,
)
print(outcome.provider, outcome.model, outcome.latency_ms)
```

## Important boundaries

- There is no hidden provider fallback in task-routed generation.
- A missing or disabled selected provider fails before any model call.
- A missing or under-sampled benchmark makes the model ineligible.
- Callers cannot override the model selected by the router.
- Latency is measured for this call; benchmark quality/reliability values remain historical evidence and are not guarantees.
- The current selector consumes caller-supplied model and benchmark mappings. Persistent benchmark ingestion and automatic live re-ranking are separate future work.
- Model selection does not authorize repository mutation, target-code execution, or skipping validation.
