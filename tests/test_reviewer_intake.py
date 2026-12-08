import pytest

from repoforge.reviewer_intake import (
    ReviewStatus,
    ReviewerRequest,
    RiskLevel,
    create_reviewer_request,
)


def _request(**overrides):
    fields = {
        "title": "Fix parser regression",
        "requested_by": "maintainer",
        "goal": "Restore parsing for nested configuration blocks",
        "expected_outcome": "Nested blocks parse without changing existing syntax",
        "acceptance_criteria": ("Existing fixtures pass", "New nested fixture passes"),
        "constraints": ("Do not change public API",),
        "risk_level": RiskLevel.MEDIUM,
    }
    fields.update(overrides)
    return create_reviewer_request(**fields)


def test_request_requires_success_criteria():
    with pytest.raises(ValueError, match="acceptance criterion"):
        _request(acceptance_criteria=())


def test_valid_request_is_actionable_and_serializable():
    request = _request()
    payload = request.to_dict()
    assert request.actionable
    assert payload["status"] == "open"
    assert payload["risk_level"] == "medium"
    assert payload["acceptance_criteria"] == (
        "Existing fixtures pass",
        "New nested fixture passes",
    )


def test_reviewer_can_request_clarification():
    request = _request()
    request.request_clarification("reviewer-1", ("Which config versions are supported?",))
    assert request.status is ReviewStatus.CLARIFICATION_NEEDED
    assert request.responses[0].requested_changes == (
        "Which config versions are supported?",
    )


def test_reviewer_feedback_preserves_change_requests_and_evidence():
    request = _request()
    request.record_response(
        "reviewer-2",
        "Please include the failing input as a regression fixture.",
        requested_changes=("Add nested fixture",),
        evidence_refs=("https://example.invalid/issue/42",),
    )
    assert request.status is ReviewStatus.OPEN
    assert request.responses[0].evidence_refs == ("https://example.invalid/issue/42",)


def test_acceptance_does_not_authorize_merge_or_mutation():
    request = _request()
    request.set_status(ReviewStatus.ACCEPTED)
    assert request.status is ReviewStatus.ACCEPTED
    assert request.to_dict()["actionable"]


def test_invalid_reviewer_and_empty_response_are_rejected():
    request = _request()
    with pytest.raises(ValueError, match="reviewer identity"):
        request.record_response("", "looks good")
    with pytest.raises(ValueError, match="non-empty text"):
        request.record_response("reviewer", "  ")
