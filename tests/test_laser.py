from __future__ import annotations

import pytest

from repoforge.laser import (
    LaserContextLimitError,
    LaserEngine,
    LaserExecutionError,
    LaserModel,
    LaserResponse,
)
from repoforge.model_routing import ModelBenchmark, ModelProfile, ModelSelection


def candidate(model="model-a", context=1000, output=100):
    profile = ModelProfile("deep", "provider", model)
    benchmark = ModelBenchmark(
        quality=0.95,
        reliability=0.99,
        p50_latency_ms=100,
        p95_latency_ms=200,
        sample_count=50,
        suite_version="test-v1",
        measured_at="2026-12-07T00:00:00Z",
        safety_monitor_compatible=True,
    )
    return LaserModel(ModelSelection(profile, benchmark, "qualified"), context, output)


def test_continues_truncated_output_and_checkpoints():
    calls, checkpoints = [], []

    def invoke(selection, messages, max_tokens):
        calls.append(selection.profile.model)
        return LaserResponse("part-1", "length") if len(calls) == 1 else LaserResponse("-part-2")

    result = LaserEngine(invoker=invoke, checkpoint_writer=checkpoints.append).execute(
        task_id="task-1",
        messages=[{"role": "user", "content": "Implement safely"}],
        ranked_models=[candidate()],
    )
    assert result.text == "part-1-part-2"
    assert result.continuations == 1
    assert checkpoints[-1].status == "completed"
    assert len(checkpoints) == 3


def test_context_limit_fails_over_only_to_next_qualified_candidate():
    seen = []

    def invoke(selection, messages, max_tokens):
        seen.append(selection.profile.model)
        if selection.profile.model == "model-a":
            raise LaserContextLimitError("context exceeded")
        return LaserResponse("done")

    result = LaserEngine(invoker=invoke).execute(
        task_id="task-2",
        messages=[{"role": "user", "content": "x"}],
        ranked_models=[candidate("model-a"), candidate("model-b")],
    )
    assert seen == ["model-a", "model-b"]
    assert result.model == "model-b"
    assert result.failovers == 1


def test_prompt_over_budget_fails_closed_without_compactor():
    engine = LaserEngine(invoker=lambda *_: LaserResponse("unused"))
    with pytest.raises(Exception, match="No supplied qualified model"):
        engine.execute(
            task_id="task-3",
            messages=[{"role": "user", "content": "x" * 3000}],
            ranked_models=[candidate(context=100, output=20)],
        )


def test_auth_or_unknown_failure_does_not_silently_fail_over():
    seen = []

    def invoke(selection, messages, max_tokens):
        seen.append(selection.profile.model)
        raise RuntimeError("authentication rejected")

    with pytest.raises(LaserExecutionError, match="authentication rejected"):
        LaserEngine(invoker=invoke).execute(
            task_id="task-4",
            messages=[{"role": "user", "content": "hello"}],
            ranked_models=[candidate("model-a"), candidate("model-b")],
        )
    assert seen == ["model-a"]


def test_model_limits_must_be_explicit_positive_integers():
    with pytest.raises(ValueError):
        candidate(context=0)
