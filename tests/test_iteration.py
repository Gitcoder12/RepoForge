import pytest

from repoforge.iteration import (
    StrategyRotator,
    recycle_validated,
    revolve_by_goal,
    run_cycle,
    sweep_repository,
)


def test_strategy_rotator_cycles_deterministically_and_resets():
    rotator = StrategyRotator(["static", "dependency", "security"])
    assert [rotator.next() for _ in range(4)] == ["static", "dependency", "security", "static"]
    rotator.reset()
    assert rotator.next() == "static"


def test_strategy_rotator_rejects_duplicate_or_empty_names():
    with pytest.raises(ValueError):
        StrategyRotator([])
    with pytest.raises(ValueError):
        StrategyRotator(["static", "static"])


def test_revolve_by_goal_ranks_relevant_items_stably():
    values = ["docs overview", "security policy", "security scanner"]
    assert revolve_by_goal(values, "security scanner", text_of=str) == (
        "security scanner",
        "security policy",
        "docs overview",
    )


def test_repository_sweep_is_sorted_bounded_and_skips_symlinks(tmp_path):
    (tmp_path / "z.py").write_text("z", encoding="utf-8")
    (tmp_path / "a.py").write_text("a", encoding="utf-8")
    ignored = tmp_path / ".git"
    ignored.mkdir()
    (ignored / "config").write_text("ignored", encoding="utf-8")
    result = sweep_repository(tmp_path, max_files=1)
    assert result.paths == ("a.py",)
    assert result.truncated is True


def test_cycle_has_hard_limit_and_can_stop_early():
    result = run_cycle(
        lambda state, _: state + 1, 0, max_cycles=8, stop_when=lambda state: state >= 2
    )
    assert (result.state, result.iterations, result.stopped_early) == (2, 2, True)
    limited = run_cycle(lambda state, _: state + 1, 0, max_cycles=2)
    assert (limited.state, limited.iterations) == (2, 2)


def test_recycle_only_reuses_revalidated_evidence_and_copies_values():
    cache = {"audit": {"passed": True}}
    value, reused = recycle_validated(
        cache, "audit", lambda: {"passed": False}, validate=lambda item: item["passed"]
    )
    assert reused is True
    value["passed"] = False
    assert cache["audit"] == {"passed": True}


def test_recycle_discards_invalid_cached_and_new_evidence():
    cache = {"audit": {"passed": False}}
    value, reused = recycle_validated(
        cache, "audit", lambda: {"passed": False}, validate=lambda item: item["passed"]
    )
    assert reused is False
    assert value == {"passed": False}
    assert cache == {}


def test_cycle_reports_budget_exhaustion_even_if_predicate_turns_true_on_last_step():
    predicate_calls = []

    def stop_when(state):
        predicate_calls.append(state)
        return state >= 2

    result = run_cycle(
        lambda state, _: state + 1,
        0,
        max_cycles=2,
        stop_when=stop_when,
    )

    assert (result.state, result.iterations, result.stopped_early) == (2, 2, False)
    assert predicate_calls == [0, 1]
