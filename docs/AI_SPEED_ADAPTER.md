# AI Speed Adapter

RepoForge's `AISpeedAdapter` is the runtime execution layer for the evidence-based
model selector.

## Routing contract

1. The existing selector first filters candidates by task tier, benchmark sample count,
   minimum quality, minimum reliability, safety-monitor compatibility and independent
   final-review requirements.
2. Realtime tasks rank eligible endpoints by observed runtime EWMA latency. Endpoints
   without runtime observations use benchmark p95 latency. Batch and background tasks
   preserve quality-first, reliability-second ordering; runtime latency breaks ties.
3. The chosen endpoint is called. Connection, timeout and unusable-response failures
   may advance to the next explicitly configured, still-qualified endpoint.
4. Authentication, configuration and request errors stop immediately. Rate-limit
   fallback is disabled unless the caller explicitly enables it.
5. A consecutive-failure circuit breaker temporarily excludes an endpoint. Operators
   can explicitly reset it after investigating the cause.

## Example

```python
from repoforge.ai_speed_adapter import AISpeedAdapter
from repoforge.model_routing import ModelBenchmark, ModelProfile, TaskSpec
from repoforge.providers.factory import ProviderFactory

models = {
    "fast": ModelProfile("fast", "groq", "openai/gpt-oss-120b"),
    "local": ModelProfile("fast", "ollama", "llama3.2"),
}
benchmarks = {
    ("groq", "openai/gpt-oss-120b", "interactive"): ModelBenchmark(
        quality=0.93,
        reliability=0.99,
        p50_latency_ms=120,
        p95_latency_ms=260,
        sample_count=100,
        suite_version="1.0",
        measured_at="2026-12-09T00:00:00Z",
        safety_monitor_compatible=True,
    ),
    ("ollama", "llama3.2", "interactive"): ModelBenchmark(
        quality=0.91,
        reliability=0.98,
        p50_latency_ms=180,
        p95_latency_ms=420,
        sample_count=100,
        suite_version="1.0",
        measured_at="2026-12-09T00:00:00Z",
        safety_monitor_compatible=True,
    ),
}
factory = ProviderFactory()
providers = {
    ("groq", "openai/gpt-oss-120b"): factory.get(
        "groq", model="openai/gpt-oss-120b"
    ),
    ("ollama", "llama3.2"): factory.get("ollama", model="llama3.2"),
}
adapter = AISpeedAdapter(
    models=models,
    benchmarks=benchmarks,
    providers=providers,
)
result = adapter.generate_with_report(
    TaskSpec("interactive", urgency="realtime"),
    "Summarize the test failure.",
)
print(result.model, result.latency_ms, result.attempts)
print(adapter.telemetry())
```

## Performance and safety boundaries

- Runtime latency is an optimization signal, never a replacement for quality,
  reliability or safety evidence.
- Model endpoints are explicit; the adapter does not discover providers or silently
  add a paid route.
- Cost and token usage do not influence candidate ranking. Record them in a separate
  observer if needed.
- Telemetry is in-memory, bounded to 256 successful latency samples per
  provider/model/task tuple, and excludes prompts, output text and credentials.
- This is synchronous request routing. It does not claim parallel speculative
  generation or universal provider speedups.
- Benchmark data is still required before an endpoint is eligible.
