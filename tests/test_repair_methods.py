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
    plan = RepairPlanner().plan(
        [
            Defect("D1", "bug", "Wrong result", ("src/a.py",)),
            Defect("D2", "version_conflict", "Conflicting pins", ("pyproject.toml",)),
        ]
    )
    assert plan.mode is RepairMode.HYBRID
    assert {item.method_id for item in plan.candidates} == {"precision", "dependency"}


def test_overlapping_or_unknown_scopes_are_sequential() -> None:
    plan = RepairPlanner().plan(
        [
            Defect("D1", "bug", "Wrong result", ("src/shared.py",)),
            Defect("D2", "regression", "Regression", ("src/shared.py",)),
        ]
    )
    assert plan.mode is RepairMode.SEQUENTIAL


def test_alternative_methods_are_independent() -> None:
    registry = RepairRegistry(
        [
            RepairMethod(
                "a", "A", frozenset({"bug"}), "low", "A strategy", ("test A",), priority=80
            ),
            RepairMethod(
                "b", "B", frozenset({"bug"}), "medium", "B strategy", ("test B",), priority=70
            ),
        ]
    )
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
        RepairPlanner().plan(
            [
                Defect("D1", "bug", "One"),
                Defect("D1", "regression", "Two"),
            ]
        )


def test_rejects_unsafe_paths() -> None:
    with pytest.raises(ValueError, match="repository-relative"):
        Defect("D1", "bug", "Bad path", ("../outside.py",))


def test_empty_plan_input_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least one"):
        RepairPlanner().plan([])


def test_plan_serialization_is_explicitly_non_mutating() -> None:
    result = RepairPlanner().plan([Defect("D1", "bug", "Bad condition")]).to_dict()
    assert result["execution"] == "planning_only_no_repository_mutations"


def test_category_and_windows_separator_paths_are_canonicalized() -> None:
    defect = Defect("D1", " BUG ", "Wrong result", ("src\\math.py",))
    plan = RepairPlanner().plan([defect])
    assert defect.category == "bug"
    assert defect.paths == ("src/math.py",)
    assert plan.candidates[0].affected_paths == ("src/math.py",)


def test_path_aliases_are_rejected_as_duplicate_scopes() -> None:
    with pytest.raises(ValueError, match="duplicate paths"):
        Defect("D1", "bug", "Alias paths", ("src\\module.py", "src/module.py"))


@pytest.mark.parametrize(
    "path",
    [
        "C:/outside.py",
        "//server/share/file.py",
        "src/file.py:secret",
        "src/CON.py",
        "src/trailing.py.",
        "src//file.py",
        "src/./file.py",
        "src/../file.py",
        "src/file.py\x00",
    ],
)
def test_rejects_platform_ambiguous_or_unsafe_paths(path: str) -> None:
    with pytest.raises(ValueError, match="repository-relative"):
        Defect("D1", "bug", "Unsafe path", (path,))


def test_rejects_mutable_or_non_string_path_collections() -> None:
    with pytest.raises(ValueError, match="paths must be an immutable tuple"):
        Defect("D1", "bug", "Mutable paths", ["src/a.py"])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="path must be a string"):
        Defect("D2", "bug", "Non-string path", (42,))  # type: ignore[arg-type]


def test_parent_child_scopes_are_not_hybridized() -> None:
    plan = RepairPlanner().plan(
        [
            Defect("D1", "bug", "Directory-wide repair", ("src",)),
            Defect("D2", "version_conflict", "Dependency repair", ("src/pyproject.toml",)),
        ]
    )
    assert plan.mode is RepairMode.SEQUENTIAL


def test_case_insensitive_scope_collision_is_not_hybridized() -> None:
    plan = RepairPlanner().plan(
        [
            Defect("D1", "bug", "Uppercase path", ("src/Config.py",)),
            Defect("D2", "version_conflict", "Lowercase path", ("src/config.py",)),
        ]
    )
    assert plan.mode is RepairMode.SEQUENTIAL


def test_hybrid_can_be_disabled_even_for_disjoint_scopes() -> None:
    plan = RepairPlanner().plan(
        [
            Defect("D1", "bug", "Source repair", ("src/a.py",)),
            Defect("D2", "version_conflict", "Manifest repair", ("pyproject.toml",)),
        ],
        allow_hybrid=False,
    )
    assert plan.mode is RepairMode.SEQUENTIAL


def test_repair_method_normalizes_categories_and_rejects_invalid_verification() -> None:
    method = RepairMethod(
        "custom", "Custom", frozenset({" BUG ", "Bug"}), "LOW", "Localized repair", ("Run tests",)
    )
    assert method.categories == frozenset({"bug"})
    assert method.risk == "low"
    with pytest.raises(ValueError, match="verification"):
        RepairMethod("bad", "Bad", frozenset({"bug"}), "low", "Bad", ())


def test_planner_rejects_non_defect_items_and_non_boolean_controls() -> None:
    planner = RepairPlanner()
    with pytest.raises(TypeError, match="Defect"):
        planner.plan(["not a defect"])  # type: ignore[list-item]
    with pytest.raises(TypeError, match="boolean"):
        planner.plan([Defect("D1", "bug", "Issue")], allow_hybrid=1)  # type: ignore[arg-type]


def test_registry_category_lookup_is_whitespace_and_case_insensitive() -> None:
    methods = RepairRegistry().for_category("  BUG ")
    assert [method.id for method in methods] == ["precision"]


def test_case_insensitive_duplicate_paths_are_rejected() -> None:
    with pytest.raises(ValueError, match="duplicate paths"):
        Defect("D1", "bug", "Case alias", ("src/Config.py", "src/config.py"))


def test_repair_method_rejects_invalid_description_and_priority_types() -> None:
    with pytest.raises(ValueError, match="description"):
        RepairMethod("bad", "Bad", frozenset({"bug"}), "low", "", ("Run tests",))
    with pytest.raises(ValueError, match="priority"):
        RepairMethod(
            "bad-priority",
            "Bad",
            frozenset({"bug"}),
            "low",
            "Repair",
            ("Run tests",),
            priority=True,
        )


def test_planner_rejects_invalid_registry_type() -> None:
    with pytest.raises(TypeError, match="RepairRegistry"):
        RepairPlanner([])  # type: ignore[arg-type]


def test_registry_rejects_non_method_registration() -> None:
    with pytest.raises(TypeError, match="RepairMethod"):
        RepairRegistry().register("not a method")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("category", "method_id"),
    [
        ("small_fix", "precision"),
        ("package_conflict", "dependency"),
        ("flaky_test", "test_guided"),
        ("secret_exposure", "security"),
        ("circular_dependency", "structural"),
        ("broken_subsystem", "reconstruction"),
    ],
)
def test_default_catalogue_covers_documented_categories(category: str, method_id: str) -> None:
    plan = RepairPlanner().plan(
        [Defect("D1", category, "Representative defect")],
        allow_high_risk=True,
    )
    assert [candidate.method_id for candidate in plan.candidates] == [method_id]


def test_multiple_defects_share_one_strategy_candidate() -> None:
    plan = RepairPlanner().plan(
        [
            Defect("D1", "bug", "First bug", ("src/first.py",)),
            Defect("D2", "small_fix", "Second bug", ("src/second.py",)),
        ]
    )
    assert len(plan.candidates) == 1
    assert plan.candidates[0].method_id == "precision"
    assert plan.candidates[0].defect_ids == ("D1", "D2")
    assert plan.candidates[0].affected_paths == ("src/first.py", "src/second.py")


def test_mixed_risk_batch_keeps_high_risk_approval_explicit() -> None:
    plan = RepairPlanner().plan(
        [
            Defect("D1", "bug", "Small logic issue", ("src/math.py",)),
            Defect("D2", "security", "Possible injection", ("src/api.py",)),
        ],
        allow_high_risk=True,
    )
    by_method = {candidate.method_id: candidate for candidate in plan.candidates}
    assert plan.mode is RepairMode.HYBRID
    assert by_method["precision"].requires_approval is True
    assert by_method["security"].requires_approval is True
    assert by_method["security"].risk == "high"
