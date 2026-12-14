from __future__ import annotations

import pytest

from repoforge.model_routing import (
    ModelBenchmark,
    ModelProfile,
    ModelSelector,
    NoQualifiedModelError,
    TaskSpec,
)


@pytest.fixture
def models():
    return {
        "fast": ModelProfile("fast", "provider-a", "fast-v1"),
        "mid": ModelProfile("mid", "provider-a", "mid-v1"),
        "deep": ModelProfile("deep", "provider-b", "deep-v1"),
        "review": ModelProfile("review", "provider-c", "review-v1"),
        "review-independent": ModelProfile("review", "provider-d", "review-v2"),
    }


def result(
    quality=0.9,
    reliability=0.99,
    p50=100,
    p95=250,
    samples=100,
    safety_monitor_compatible=True,
    **kwargs,
):
    return ModelBenchmark(
        quality=quality,
        reliability=reliability,
        p50_latency_ms=p50,
        p95_latency_ms=p95,
        sample_count=samples,
        suite_version="1.0",
        measured_at="2026-12-05T00:00:00Z",
        safety_monitor_compatible=safety_monitor_compatible,
        **kwargs,
    )


def test_realtime_chooses_lowest_tail_latency_after_thresholds(models):
    benchmarks = {
        ("provider-a", "fast-v1", "interactive"): result(0.90, 0.98, 80, 140),
    }
    selected = ModelSelector().pick(
        TaskSpec("interactive", urgency="realtime", minimum_quality=0.85),
        models,
        benchmarks,
    )
    assert selected.profile.model == "fast-v1"
    assert selected.benchmark.p95_latency_ms == 140


def test_coding_uses_empirical_quality_not_tier_marketing(models):
    benchmarks = {
        ("provider-a", "mid-v1", "coding"): result(0.88, 0.98, 120, 300),
        ("provider-b", "deep-v1", "coding"): result(0.96, 0.99, 240, 500),
    }
    selected = ModelSelector().pick(TaskSpec("coding", complexity=4), models, benchmarks)
    assert selected.profile.tier == "deep"


def test_missing_or_insufficient_benchmarks_are_ineligible(models):
    with pytest.raises(NoQualifiedModelError):
        ModelSelector(minimum_samples=20).pick(
            TaskSpec("debugging"),
            models,
            {("provider-b", "deep-v1", "debugging"): result(samples=5)},
        )


def test_quality_gate_requires_review_and_independent_model(models):
    benchmarks = {
        ("provider-a", "fast-v1", "review"): result(),
        ("provider-c", "review-v1", "review"): result(0.97),
        ("provider-d", "review-v2", "review"): result(0.96),
    }
    task = TaskSpec(
        "review",
        is_final=True,
        quality_gate=True,
        producer_provider="provider-c",
        producer_model="review-v1",
    )
    selected = ModelSelector().pick(task, models, benchmarks)
    assert selected.profile.tier == "review"
    assert selected.profile.provider == "provider-d"
    assert selected.profile.model != task.producer_model


def test_safety_incompatible_candidate_is_excluded(models):
    benchmarks = {
        ("provider-b", "deep-v1", "debugging"): result(safety_monitor_compatible=False),
    }
    with pytest.raises(NoQualifiedModelError):
        ModelSelector().pick(TaskSpec("debugging"), models, benchmarks)


def test_invalid_latency_distribution_rejected():
    with pytest.raises(ValueError, match="p95"):
        result(p50=300, p95=100)


def test_quality_gate_requires_final():
    with pytest.raises(ValueError, match="quality_gate"):
        TaskSpec("review", quality_gate=True)
