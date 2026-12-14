from __future__ import annotations

import pytest

from repoforge.model_routing import (
    ModelBenchmark,
    ModelProfile,
    NoQualifiedModelError,
    TaskSpec,
)
from repoforge.orchestrator import AIOrchestrator
from repoforge.providers.mock import MockProvider


def benchmark(
    *,
    quality: float = 0.92,
    reliability: float = 0.99,
    p50: float = 40,
    p95: float = 90,
    samples: int = 100,
) -> ModelBenchmark:
    return ModelBenchmark(
        quality=quality,
        reliability=reliability,
        p50_latency_ms=p50,
        p95_latency_ms=p95,
        sample_count=samples,
        suite_version="route-test-v1",
        measured_at="2026-12-07T00:00:00Z",
        safety_monitor_compatible=True,
    )


def test_routed_generation_executes_exact_selected_model_and_reports_latency():
    orchestrator = AIOrchestrator()
    provider = MockProvider("routed response")
    orchestrator.register("provider-a", provider)
    orchestrator.pm.enable("provider-a")
    models = {"fast": ModelProfile("fast", "provider-a", "fast-v1")}
    results = {("provider-a", "fast-v1", "interactive"): benchmark()}

    outcome = orchestrator.generate_for_task(
        "summarize this bounded change",
        TaskSpec("interactive", urgency="realtime", minimum_quality=0.9),
        models,
        results,
    )

    assert outcome.text == "routed response"
    assert outcome.provider == "provider-a"
    assert outcome.model == "fast-v1"
    assert outcome.latency_ms >= 0
    assert outcome.benchmark_sample_count == 100
    assert outcome.benchmark_suite_version == "route-test-v1"
    assert provider.calls[0]["kwargs"]["model"] == "fast-v1"


def test_realtime_routing_chooses_fastest_qualified_model():
    orchestrator = AIOrchestrator()
    fast_provider = MockProvider("fast result")
    slower_provider = MockProvider("slower result")
    orchestrator.register("provider-a", fast_provider)
    orchestrator.register("provider-b", slower_provider)
    orchestrator.pm.enable("provider-a")
    orchestrator.pm.enable("provider-b")
    models = {
        "a": ModelProfile("fast", "provider-a", "model-a"),
        "b": ModelProfile("fast", "provider-b", "model-b"),
    }
    results = {
        ("provider-a", "model-a", "interactive"): benchmark(p95=120),
        ("provider-b", "model-b", "interactive"): benchmark(p95=65),
    }

    outcome = orchestrator.generate_for_task(
        "quick interactive task",
        TaskSpec("interactive", urgency="realtime"),
        models,
        results,
    )

    assert outcome.provider == "provider-b"
    assert outcome.model == "model-b"
    assert not fast_provider.calls
    assert slower_provider.calls[0]["kwargs"]["model"] == "model-b"


def test_selected_provider_must_already_be_enabled():
    orchestrator = AIOrchestrator()
    provider = MockProvider("must not run")
    orchestrator.register("provider-a", provider)
    models = {"fast": ModelProfile("fast", "provider-a", "fast-v1")}
    results = {("provider-a", "fast-v1", "interactive"): benchmark()}

    with pytest.raises(RuntimeError, match="not registered and enabled"):
        orchestrator.generate_for_task(
            "task",
            TaskSpec("interactive", urgency="realtime"),
            models,
            results,
        )
    assert not provider.calls


def test_missing_benchmark_fails_without_calling_any_provider():
    orchestrator = AIOrchestrator()
    provider = MockProvider("must not run")
    orchestrator.register("provider-a", provider)
    orchestrator.pm.enable("provider-a")
    models = {"fast": ModelProfile("fast", "provider-a", "fast-v1")}

    with pytest.raises(NoQualifiedModelError):
        orchestrator.generate_for_task(
            "task",
            TaskSpec("interactive", urgency="realtime"),
            models,
            {},
        )
    assert not provider.calls


def test_caller_cannot_override_router_selected_model():
    orchestrator = AIOrchestrator()
    provider = MockProvider("must not run")
    orchestrator.register("provider-a", provider)
    orchestrator.pm.enable("provider-a")
    models = {"fast": ModelProfile("fast", "provider-a", "fast-v1")}
    results = {("provider-a", "fast-v1", "interactive"): benchmark()}

    with pytest.raises(ValueError, match="cannot be overridden"):
        orchestrator.generate_for_task(
            "task",
            TaskSpec("interactive", urgency="realtime"),
            models,
            results,
            model="unapproved-model",
        )
    assert not provider.calls


def test_router_never_falls_back_when_selected_provider_is_unavailable():
    orchestrator = AIOrchestrator()
    other = MockProvider("wrong provider")
    orchestrator.register("provider-b", other)
    orchestrator.pm.enable("provider-b")
    models = {"fast": ModelProfile("fast", "provider-a", "fast-v1")}
    results = {("provider-a", "fast-v1", "interactive"): benchmark()}

    with pytest.raises(RuntimeError, match="provider-a"):
        orchestrator.generate_for_task(
            "task",
            TaskSpec("interactive", urgency="realtime"),
            models,
            results,
        )
    assert not other.calls


def test_routing_matches_provider_names_case_insensitively_without_renaming_them():
    orchestrator = AIOrchestrator()
    provider = MockProvider("case-insensitive route")
    orchestrator.register("Provider-A", provider)
    orchestrator.pm.enable("Provider-A")
    models = {"fast": ModelProfile("fast", "provider-a", "fast-v1")}
    results = {("provider-a", "fast-v1", "interactive"): benchmark()}

    outcome = orchestrator.generate_for_task(
        "task",
        TaskSpec("interactive", urgency="realtime"),
        models,
        results,
    )

    assert outcome.provider == "provider-a"
    assert outcome.model == "fast-v1"
    assert provider.calls[0]["kwargs"]["model"] == "fast-v1"
