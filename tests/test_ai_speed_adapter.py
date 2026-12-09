from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest

from repoforge.ai_speed_adapter import AISpeedAdapter, SpeedRouteExhaustedError
from repoforge.base import BaseProvider
from repoforge.model_routing import ModelBenchmark, ModelProfile, NoQualifiedModelError, TaskSpec
from repoforge.providers.errors import ProviderAuthenticationError, ProviderTimeoutError


class FakeProvider(BaseProvider):
    def __init__(self, model: str, response: str = "ok", error: Exception | None = None):
        self._model = model
        self.response = response
        self.error = error
        super().__init__()

    def _initialize(self) -> None:
        self.client = object()

    def generate(self, prompt: str, system_prompt: str = "", **kwargs) -> str:
        if self.error:
            raise self.error
        return self.response

    async def stream(
        self, prompt: str, system_prompt: str = "", **kwargs
    ) -> AsyncGenerator[str, None]:
        yield self.generate(prompt, system_prompt, **kwargs)

    def get_capabilities(self) -> dict:
        return {}

    @property
    def name(self) -> str:
        return "fake"

    @property
    def models(self) -> list[str]:
        return [self._model]


def benchmark(p95: float, quality: float = 0.9, reliability: float = 0.99):
    return ModelBenchmark(
        quality=quality,
        reliability=reliability,
        p50_latency_ms=p95 / 2,
        p95_latency_ms=p95,
        sample_count=100,
        suite_version="test-1",
        measured_at="2026-12-09T00:00:00Z",
        safety_monitor_compatible=True,
    )


def adapter(providers, *, clock=None, circuit_breaker_failures=3):
    models = {
        "a": ModelProfile("fast", "provider-a", "model-a"),
        "b": ModelProfile("fast", "provider-b", "model-b"),
    }
    benchmarks = {
        ("provider-a", "model-a", "interactive"): benchmark(100),
        ("provider-b", "model-b", "interactive"): benchmark(150),
    }
    kwargs = {
        "models": models,
        "benchmarks": benchmarks,
        "providers": providers,
        "circuit_breaker_failures": circuit_breaker_failures,
    }
    if clock is not None:
        kwargs["clock"] = clock
    return AISpeedAdapter(**kwargs)


def test_runtime_latency_changes_next_model_selection():
    ticks = iter((0.0, 0.200, 1.0, 1.050))
    speed = adapter(
        {
            ("provider-a", "model-a"): FakeProvider("model-a"),
            ("provider-b", "model-b"): FakeProvider("model-b"),
        },
        clock=lambda: next(ticks),
    )
    first = speed.generate_with_report(TaskSpec("interactive", urgency="realtime"), "hello")
    second = speed.generate_with_report(TaskSpec("interactive", urgency="realtime"), "hello")

    assert first.model == "model-a"
    assert first.latency_ms == 200.0
    assert second.model == "model-b"
    assert second.latency_ms == 50.0
    telemetry = speed.telemetry()
    assert telemetry[0]["ewma_latency_ms"] == 200.0
    assert telemetry[1]["success_rate"] == 1.0


def test_batch_task_preserves_quality_priority_over_raw_speed():
    models = {
        "deep": ModelProfile("deep", "provider-a", "quality-model"),
        "mid": ModelProfile("mid", "provider-b", "fast-model"),
    }
    benchmarks = {
        ("provider-a", "quality-model", "architecture"): benchmark(
            p95=600, quality=0.97, reliability=0.99
        ),
        ("provider-b", "fast-model", "architecture"): benchmark(
            p95=120, quality=0.90, reliability=0.99
        ),
    }
    speed = AISpeedAdapter(
        models=models,
        benchmarks=benchmarks,
        providers={
            ("provider-a", "quality-model"): FakeProvider("quality-model"),
            ("provider-b", "fast-model"): FakeProvider("fast-model"),
        },
    )

    result = speed.generate_with_report(TaskSpec("architecture", urgency="batch"), "design")

    assert result.model == "quality-model"


def test_transient_timeout_uses_next_explicitly_configured_endpoint():
    speed = adapter(
        {
            ("provider-a", "model-a"): FakeProvider(
                "model-a", error=ProviderTimeoutError("timed out")
            ),
            ("provider-b", "model-b"): FakeProvider("model-b", response="standby"),
        }
    )
    result = speed.generate_with_report(TaskSpec("interactive", urgency="realtime"), "hello")

    assert result.text == "standby"
    assert result.model == "model-b"
    assert [attempt.status for attempt in result.attempts] == ["failed", "success"]


def test_authentication_errors_do_not_trigger_fallback():
    speed = adapter(
        {
            ("provider-a", "model-a"): FakeProvider(
                "model-a", error=ProviderAuthenticationError("bad credentials")
            ),
            ("provider-b", "model-b"): FakeProvider("model-b"),
        }
    )
    with pytest.raises(ProviderAuthenticationError):
        speed.generate(TaskSpec("interactive", urgency="realtime"), "hello")
    assert speed.telemetry()[0]["failures"] == 1
    assert len(speed.telemetry()) == 1


def test_circuit_breaker_opens_and_can_be_manually_reset():
    speed = adapter(
        {
            ("provider-a", "model-a"): FakeProvider(
                "model-a", error=ProviderTimeoutError("timed out")
            ),
            ("provider-b", "model-b"): FakeProvider("model-b"),
        },
        circuit_breaker_failures=1,
    )
    task = TaskSpec("interactive", urgency="realtime")
    result = speed.generate_with_report(task, "hello")
    assert result.model == "model-b"
    assert speed.telemetry()[0]["circuit_open"] is True

    speed.reset_circuit("provider-a", "model-a", "interactive")
    assert speed.telemetry()[0]["circuit_open"] is False


def test_no_qualified_benchmark_remains_a_hard_gate():
    speed = adapter(
        {
            ("provider-a", "model-a"): FakeProvider("model-a"),
            ("provider-b", "model-b"): FakeProvider("model-b"),
        }
    )
    speed.benchmarks = {}
    with pytest.raises(NoQualifiedModelError, match="No benchmark-qualified"):
        speed.generate(TaskSpec("interactive", urgency="realtime"), "hello")


def test_all_transient_candidates_exhaust_cleanly():
    speed = adapter(
        {
            ("provider-a", "model-a"): FakeProvider(
                "model-a", error=ProviderTimeoutError("timed out")
            ),
            ("provider-b", "model-b"): FakeProvider(
                "model-b", error=ProviderTimeoutError("timed out")
            ),
        }
    )
    with pytest.raises(SpeedRouteExhaustedError) as error:
        speed.generate(TaskSpec("interactive", urgency="realtime"), "hello")
    assert len(error.value.attempts) == 2
