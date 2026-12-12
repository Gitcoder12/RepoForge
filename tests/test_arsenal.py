import pytest

from repoforge.security.arsenal import (\n    MODES,\n    evaluate_campaign,\n    evaluate_fixture,\n    get_mode,\n)


def test_registry_has_sixteen_unique_modes():
    assert len(MODES) == 16
    assert len({mode.mode_id for mode in MODES}) == 16


def test_fixture_evaluation_is_read_only_and_reports_events():
    result = evaluate_fixture(
        "A02",
        {"synthetic": True, "vulnerable_dependencies": ["demo-lib"]},
    )
    assert result.status == "finding"
    assert result.evidence_count == 1


def test_empty_fixture_evidence_is_clear_not_a_security_certification():
    result = evaluate_fixture("C04", {"synthetic": True})
    assert result.status == "clear"
    assert "fixture" in result.summary.lower()


def test_non_synthetic_fixture_is_rejected():
    with pytest.raises(ValueError):
        evaluate_fixture("A01", {"synthetic": False})


def test_invalid_evidence_shape_is_rejected():
    with pytest.raises(ValueError):
        evaluate_fixture(\n            "A01",\n            {"synthetic": True, "unexpected_surfaces": "not-a-list"},\n        )


def test_campaign_filter_preserves_registry_order():
    findings = evaluate_campaign(
        {"synthetic": True, "goal_drift_events": ["drift"]},
        divisions=("arsenal",),
    )
    assert len(findings) == 4
    assert all(item.division == "arsenal" for item in findings)
    assert findings[0].mode_id == "D01"
    assert findings[0].status == "finding"


def test_unknown_mode_rejected():
    with pytest.raises(ValueError):
        get_mode("Z99")
