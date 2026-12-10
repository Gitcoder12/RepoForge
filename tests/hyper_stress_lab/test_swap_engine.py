"""Hyper Stress Lab tests for the transactional swap engine."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from repoforge.swap import SwapEngine


def _engine():
    engine = SwapEngine()
    old = {"name": "primary", "version": 1}
    engine.register("model-router", old)
    return engine, old


def test_swap_commits_only_after_all_gates_pass():
    engine, old = _engine()
    replacement = {"name": "standby", "version": 2}
    calls = []
    result = engine.swap(
        "model-router",
        replacement,
        compatible=lambda source, target: source["version"] < target["version"],
        transfer_state=lambda source, target: {"cursor": 42},
        activate=lambda target, state: calls.append(("activate", state)) or True,
        healthy=lambda target: target["name"] == "standby",
        authorize=lambda request: request.source is old,
    )
    assert result.success is True
    assert result.status == "committed"
    assert engine.get_active("model-router") is replacement
    assert calls == [("activate", {"cursor": 42})]
    assert engine.audit_log()[-1]["status"] == "committed"


def test_incompatible_or_unauthorized_swap_keeps_current_resource():
    engine, old = _engine()
    denied = engine.swap(
        "model-router",
        object(),
        compatible=lambda source, target: True,
        authorize=lambda request: False,
    )
    incompatible = engine.swap(
        "model-router",
        object(),
        compatible=lambda source, target: False,
    )
    assert denied.success is False
    assert denied.status == "rejected"
    assert incompatible.success is False
    assert incompatible.status == "rejected"
    assert engine.get_active("model-router") is old


def test_health_failure_invokes_rollback_and_preserves_active_resource():
    engine, old = _engine()
    replacement = object()
    rolled_back = []
    result = engine.swap(
        "model-router",
        replacement,
        compatible=lambda source, target: True,
        transfer_state=lambda source, target: "checkpoint-7",
        activate=lambda target, token: True,
        healthy=lambda target: False,
        rollback=lambda source, target, token: rolled_back.append((source, target, token)),
    )
    assert result.success is False
    assert result.status == "rolled_back"
    assert engine.get_active("model-router") is old
    assert rolled_back == [(old, replacement, "checkpoint-7")]


def test_callback_exception_fails_closed_and_rolls_back():
    engine, old = _engine()
    replacement = object()
    rolled_back = []

    def fail_activation(target, token):
        raise RuntimeError("activation fault")

    result = engine.swap(
        "model-router",
        replacement,
        compatible=lambda source, target: True,
        activate=fail_activation,
        rollback=lambda source, target, token: rolled_back.append(True),
    )
    assert result.success is False
    assert result.status == "rolled_back"
    assert "RuntimeError" in result.reason
    assert rolled_back == [True]
    assert engine.get_active("model-router") is old


def test_failed_activation_without_rollback_is_not_reported_as_rolled_back():
    engine, old = _engine()
    replacement = object()
    external_effects = []

    result = engine.swap(
        "model-router",
        replacement,
        compatible=lambda source, target: True,
        activate=lambda target, token: external_effects.append("activation-started") or False,
    )

    assert result.success is False
    assert result.status == "rollback_unavailable"
    assert "no rollback callback" in result.reason
    assert external_effects == ["activation-started"]
    assert engine.get_active("model-router") is old
    assert engine.audit_log()[-1]["status"] == "rollback_unavailable"


def test_failed_rollback_is_not_reported_as_successful_rollback():
    engine, old = _engine()
    replacement = object()

    def fail_rollback(source, target, token):
        raise OSError("rollback unavailable")

    result = engine.swap(
        "model-router",
        replacement,
        compatible=lambda source, target: True,
        activate=lambda target, token: True,
        healthy=lambda target: False,
        rollback=fail_rollback,
    )

    assert result.success is False
    assert result.status == "rollback_failed"
    assert "rollback callback failed: OSError" in result.reason
    assert engine.get_active("model-router") is old
    assert engine.audit_log()[-1]["status"] == "rollback_failed"


def test_missing_resource_and_duplicate_registration_are_rejected():
    engine, old = _engine()
    with pytest.raises(ValueError):
        engine.register("model-router", object())
    result = engine.swap("missing", object(), compatible=lambda source, target: True)
    assert result.success is False
    assert result.status == "rejected"
    assert engine.get_active("model-router") is old


def test_audit_log_is_bounded_and_returns_copies():
    engine = SwapEngine(audit_limit=2)
    engine.register("worker", 0)
    for value in (1, 2, 3):
        engine.swap("worker", value, compatible=lambda source, target: True)
    events = engine.audit_log()
    assert len(events) == 2
    assert [event["audit_id"] for event in events] == [2, 3]
    events[0]["status"] = "tampered"
    assert engine.audit_log()[0]["status"] == "committed"


def test_concurrent_swaps_are_serialized_without_losing_a_committed_resource():
    engine, _ = _engine()
    replacements = [object() for _ in range(24)]

    def perform(item):
        return engine.swap("model-router", item, compatible=lambda source, target: True)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(perform, replacements))
    assert all(result.success for result in results)
    assert any(engine.get_active("model-router") is item for item in replacements)
    assert len(engine.audit_log()) == 24
    assert [event["audit_id"] for event in engine.audit_log()] == list(range(1, 25))


def test_same_object_cannot_be_swapped_in_again():
    engine, old = _engine()
    result = engine.swap("model-router", old, compatible=lambda source, target: True)
    assert result.success is False
    assert engine.get_active("model-router") is old



def test_activation_rejection_with_failing_rollback_reports_rollback_failure():
    engine, old = _engine()
    replacement = object()
    external_effects = []

    def reject_after_side_effect(target, token):
        external_effects.append("activation-started")
        return False

    def fail_rollback(source, target, token):
        raise OSError("cannot restore external state")

    result = engine.swap(
        "model-router",
        replacement,
        compatible=lambda source, target: True,
        activate=reject_after_side_effect,
        rollback=fail_rollback,
    )

    assert result.success is False
    assert result.status == "rollback_failed"
    assert "rollback callback failed: OSError" in result.reason
    assert external_effects == ["activation-started"]
    assert engine.get_active("model-router") is old
    assert engine.audit_log()[-1]["status"] == "rollback_failed"
