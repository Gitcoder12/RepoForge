from __future__ import annotations

import pytest

from repoforge.execution_profiles import ExecutionProfilePlanner


def test_adaptive_defaults_to_fast_bounded_profile_for_routine_work():
    plan = ExecutionProfilePlanner().resolve()
    assert plan["requested_profile"] == "adaptive"
    assert plan["resolved_profile"] == "quick"
    assert plan["stages"] == ["inspect", "plan", "patch", "validate"]
    assert plan["budgets"] == {"max_minutes": 3, "max_iterations": 0}


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"complexity": 1}, "turbo"),
        ({"complexity": 2}, "turbo"),
        ({"complexity": 3}, "quick"),
        ({"complexity": 4}, "deep"),
        ({"complexity": 5}, "deep"),
        ({"urgency": "realtime", "complexity": 3}, "turbo"),
        ({"is_final": True, "complexity": 1}, "deep"),
    ],
)
def test_adaptive_selects_fastest_permitted_profile(kwargs, expected):
    plan = ExecutionProfilePlanner().resolve(**kwargs)
    assert plan["resolved_profile"] == expected


def test_standard_profile_remains_available_as_explicit_override():
    plan = ExecutionProfilePlanner().resolve(profile="standard")
    assert plan["resolved_profile"] == "standard"
    assert plan["budgets"] == {"max_minutes": 15, "max_iterations": 1}


def test_deep_profile_supports_review_stop_points():
    plan = ExecutionProfilePlanner().resolve(profile="deep", stop_after="plan", evolution="E3")
    assert plan["stages"] == ["inspect", "plan"]
    assert plan["evolution_level"] == "E3"
    assert ExecutionProfilePlanner.should_stop(plan, "plan")
    assert ExecutionProfilePlanner.remaining_stages(plan, "inspect") == ["plan"]


def test_speed_and_evolution_scope_are_independent():
    plan = ExecutionProfilePlanner().resolve(profile="turbo", complexity=1, evolution="E4")
    assert plan["resolved_profile"] == "turbo"
    assert plan["evolution_level"] == "E4"
    assert plan["evolution_scope"]["change_policy"] == "proposal_first_human_approval"


def test_user_budgets_can_be_reduced_but_not_increased():
    plan = ExecutionProfilePlanner().resolve(
        profile="quick",
        max_minutes=100,
        max_iterations=10,
    )
    assert plan["budgets"] == {"max_minutes": 3, "max_iterations": 0}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"profile": "unknown"},
        {"evolution": "E9"},
        {"profile": "quick", "stop_after": "release_ready"},
        {"max_minutes": 0},
        {"max_iterations": -1},
        {"complexity": 0},
        {"complexity": 6},
        {"urgency": "whenever"},
        {"profile": "turbo", "complexity": 3},
        {"profile": "turbo", "complexity": 1, "is_final": True},
    ],
)
def test_invalid_profile_configuration_is_rejected(kwargs):
    with pytest.raises(ValueError):
        ExecutionProfilePlanner().resolve(**kwargs)


def test_profile_does_not_authorize_execution_or_overwrites():
    plan = ExecutionProfilePlanner().resolve(profile="deep")
    assert plan["controls"]["target_code_execution"] == "not_authorized_by_profile"
    assert plan["controls"]["overwrite_delete_permission"] is False
