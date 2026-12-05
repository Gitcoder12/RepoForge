from __future__ import annotations

import pytest

from repoforge.model_routing import (
    BudgetExceededError,
    BudgetTracker,
    ModelProfile,
    ModelSelector,
    TaskSpec,
)


@pytest.fixture
def profiles():
    return {
        "fast": ModelProfile("fast", "provider-a", "model-fast", 0.2, 0.8, "fast", 1),
        "mid": ModelProfile("mid", "provider-a", "model-mid", 1.0, 3.0, "fast", 3),
        "deep": ModelProfile("deep", "provider-b", "model-deep", 4.0, 12.0, "slow", 5),
        "review": ModelProfile("review", "provider-c", "model-review", 5.0, 15.0, "slow", 5),
    }


def test_realtime_never_routes_to_slow_tier(profiles):
    selected = ModelSelector().pick(
        TaskSpec(urgency="realtime", complexity=5, task_type="debug"),
        profiles,
        BudgetTracker(50),
    )
    assert selected.profile.tier == "fast"
    assert selected.reason == "realtime latency"


def test_background_avoids_fast_even_when_deep_is_unaffordable(profiles):
    selected = ModelSelector().pick(
        TaskSpec(urgency="background", complexity=1),
        profiles,
        BudgetTracker(0.01),
    )
    assert selected.profile.tier == "mid"


def test_quality_gate_does_not_silently_downgrade(profiles):
    with pytest.raises(BudgetExceededError, match="quality-gated"):
        ModelSelector().pick(
            TaskSpec(is_final=True, quality_gate=True),
            profiles,
            BudgetTracker(0.001),
        )


def test_complex_task_prefers_deep(profiles):
    selected = ModelSelector().pick(
        TaskSpec(complexity=5, task_type="architect"),
        profiles,
        BudgetTracker(50),
    )
    assert selected.profile.tier == "deep"


def test_budget_reservation_and_actual_settlement(profiles):
    budget = BudgetTracker(1.0)
    profile = profiles["fast"]
    reservation = budget.reserve(profile, 100_000, 100_000)
    assert budget.remaining_usd == pytest.approx(0.9)
    actual = budget.settle(reservation, profile, 50_000, 25_000)
    assert actual == pytest.approx(0.03)
    assert budget.spent_usd == pytest.approx(actual)


def test_cancel_releases_budget_reservation(profiles):
    budget = BudgetTracker(1.0)
    reservation = budget.reserve(profiles["mid"], 100_000, 100_000)
    budget.cancel(reservation)
    assert budget.remaining_usd == pytest.approx(1.0)


def test_quality_gate_requires_final_task():
    with pytest.raises(ValueError, match="quality_gate"):
        TaskSpec(quality_gate=True)


def test_rejects_invalid_model_prices():
    with pytest.raises(ValueError, match="finite non-negative"):
        ModelProfile("fast", "provider", "model", float("nan"), 1.0)



def test_orchestrator_exposes_task_aware_selection(profiles):
    from repoforge.orchestrator import AIOrchestrator

    selected = AIOrchestrator().select_model_for_task(
        TaskSpec(complexity=5, task_type="debug"),
        profiles,
        BudgetTracker(50),
    )
    assert selected.profile.tier == "deep"
    assert selected.reservation.estimated_usd > 0


def test_settlement_must_match_reserved_profile(profiles):
    budget = BudgetTracker(1.0)
    reservation = budget.reserve(profiles["fast"], 10_000, 10_000)
    with pytest.raises(ValueError, match="does not match"):
        budget.settle(reservation, profiles["mid"], 10, 10)



def test_realtime_quality_gate_conflict_fails_closed():
    with pytest.raises(ValueError, match="routing conflict"):
        TaskSpec(urgency="realtime", is_final=True, quality_gate=True)
