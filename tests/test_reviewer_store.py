from pathlib import Path

import pytest

from repoforge.reviewer_intake import ReviewStatus, create_reviewer_request
from repoforge.reviewer_store import (
    ReviewerRequestConflictError,
    ReviewerRequestNotFoundError,
    ReviewerRequestStore,
)


def _request():
    return create_reviewer_request(
        title="Parser regression",
        requested_by="maintainer",
        goal="Fix nested parsing",
        expected_outcome="Nested blocks parse correctly",
        acceptance_criteria=("Existing fixtures pass", "Regression fixture passes"),
        constraints=("Keep the public API stable",),
        evidence_refs=("https://example.invalid/issue/7",),
    )


def test_request_survives_store_recreation(tmp_path: Path):
    database = tmp_path / "reviewer.sqlite3"
    request = _request()
    assert ReviewerRequestStore(database).create(request) == 1
    restored, version = ReviewerRequestStore(database).get(request.request_id)
    assert version == 1
    assert restored.to_dict() == request.to_dict()


def test_duplicate_create_never_overwrites_existing_request(tmp_path: Path):
    store = ReviewerRequestStore(tmp_path / "reviewer.sqlite3")
    request = _request()
    store.create(request)
    changed = _request()
    changed.request_id = request.request_id
    with pytest.raises(ReviewerRequestConflictError):
        store.create(changed)
    restored, version = store.get(request.request_id)
    assert version == 1
    assert restored.title == request.title


def test_updates_use_optimistic_concurrency(tmp_path: Path):
    store = ReviewerRequestStore(tmp_path / "reviewer.sqlite3")
    request = _request()
    store.create(request)
    first_copy, first_version = store.get(request.request_id)
    second_copy, second_version = store.get(request.request_id)
    first_copy.record_response("reviewer-a", "Add a regression test.")
    assert store.update(first_copy, expected_version=first_version) == 2
    second_copy.record_response("reviewer-b", "Also test empty input.")
    with pytest.raises(ReviewerRequestConflictError):
        store.update(second_copy, expected_version=second_version)
    restored, version = store.get(request.request_id)
    assert version == 2
    assert len(restored.responses) == 1


def test_status_filter_and_limit_validation(tmp_path: Path):
    store = ReviewerRequestStore(tmp_path / "reviewer.sqlite3")
    open_request = _request()
    accepted_request = _request()
    accepted_request.set_status(ReviewStatus.ACCEPTED)
    store.create(open_request)
    store.create(accepted_request)
    results = store.list(status=ReviewStatus.ACCEPTED)
    assert [item.request_id for item, _ in results] == [accepted_request.request_id]
    with pytest.raises(ValueError, match="limit"):
        store.list(limit=0)


def test_missing_request_is_explicit(tmp_path: Path):
    store = ReviewerRequestStore(tmp_path / "reviewer.sqlite3")
    with pytest.raises(ReviewerRequestNotFoundError):
        store.get("missing")
