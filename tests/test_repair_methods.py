from __future__ import annotations

import pytest

from repoforge.repair_methods import (
    Defect,
    RepairMethod,
    RepairMode,
    RepairPlanner,
    RepairRegistry,
)


def test_selects_precision_for_small_bug() -> None:
    plan = RepairPlanner().plan(
        [Defect("D1", "bug", "Incorrect boundary condition", ("src/math.py",))]
    )
    assert plan.ready
    assert [item.method_id for item in plan.candidates] == ["precision"]
    assert plan.mode is RepairMode.SEQUENTIAL


def test_selects_dependency_repair() -> None:
    plan = RepairPlanner().plan([Defect("D1", "version_conflict", "Conflicting dependency pins")])
    assert plan.candidates[0].method_id == "dependency"


def test_selects_test_guided_repair() -> None:
    plan = RepairPlanner().plan([Defect("D1", "regression", "Previously passing test now fails")])
    assert plan.candidates[0].method_id == "test_guided"


def test_high_risk_security_is_blocked_by_default() -> None:
    plan = RepairPlanner().plan([Defect("D1", "security", "Possible command injection")])
    assert not plan.ready
    assert plan.candidates == ()
    assert plan.unresolved_defects == ("D1",)
    assert plan.blocked_methods == ("security",)


def test_high_risk_security_requires_explicit_opt_in() -> None:
    plan = RepairPlanner().plan(
        [Defect("D1", "security", "Possible command injection")],
        allow_high_risk=True,
    )
    assert plan.ready
    assert plan.candidates[0].requires_approval


def test_multiple_disjoint_methods_can_be_hybrid() -> None:
    plan = RepairPlanner().plan([
        Defect("D1", "bug", "Wrong result", ("src/a.py",)),
        Defect("D2", "version_conflict", "Conflicting pins", ("pyproject.toml",)),
    ])
    assert plan.mode is RepairMode.HYBRID
    assert {item.method_id for item in plan.candidates} == {"precision", "dependency"}


def test_overlapping_or_unknown_scopes_are_sequential() -> None:
    plan = RepairPlanner().plan([
        Defect("D1", "bug", "Wrong result", ("src/shared.py",)),
        Defect("D2", "regression", "Regression", ("src/shared.py",)),
    ])
    assert plan.mode is RepairMode.SEQUENTIAL


def test_alternative_methods_are_independent() -> None:
    registry = RepairRegistry([
        RepairMethod("a", "A", frozenset({"bug"}), "low", "A strategy", ("test A",), priority=80),
        RepairMethod(
            "b", "B", frozenset({"bug"}), "medium", "B strategy", ("test B",), priority=70
        ),
    ])
    plan = RepairPlanner(registry).plan(
        [Defect("D1", "bug", "Wrong result")],
        compare_alternatives=True,
    )
    assert plan.mode is RepairMode.INDEPENDENT
    assert [item.method_id for item in plan.candidates] == ["a", "b"]


def test_unknown_defect_is_preserved_as_unresolved() -> None:
    plan = RepairPlanner().plan([Defect("D1", "mystery", "Unknown issue")])
    assert plan.unresolved_defects == ("D1",)
    assert not plan.ready


def test_registry_rejects_duplicate_method_ids() -> None:
    method = RepairMethod("custom", "Custom", frozenset({"bug"}), "low", "x", ("y",))
    registry = RepairRegistry([method])
    with pytest.raises(ValueError, match="already registered"):
        registry.register(method)


def test_registry_can_replace_method_explicitly() -> None:
    first = RepairMethod("custom", "Old", frozenset({"bug"}), "low", "x", ("y",))
    second = RepairMethod("custom", "New", frozenset({"bug"}), "low", "x", ("y",))
    registry = RepairRegistry([first])
    registry.register(second, replace=True)
    assert registry.get("custom").title == "New"


def test_rejects_duplicate_defect_ids() -> None:
    with pytest.raises(ValueError, match="unique"):
        RepairPlanner().plan([
            Defect("D1", "bug", "One"),
            Defect("D1", "regression", "Two"),
        ])


def test_rejects_unsafe_paths() -> None:
    with pytest.raises(ValueError, match="repository-relative"):
        Defect("D1", "bug", "Bad path", ("../outside.py",))


def test_empty_plan_input_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least one"):
        RepairPlanner().plan([])


def test_plan_serialization_is_explicitly_non_mutating() -> None:
    result = RepairPlanner().plan([Defect("D1", "bug", "Bad condition")]).to_dict()
    assert result["execution"] == "planning_only_no_repository_mutations"
