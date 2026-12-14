# Reviewer Request Persistence

RepoForge stores reviewer requests in a local SQLite database through `repoforge.reviewer_store.ReviewerRequestStore`.

## Quick start

```python
from repoforge.reviewer_intake import create_reviewer_request
from repoforge.reviewer_store import ReviewerRequestStore

store = ReviewerRequestStore(".repoforge/reviewer-requests.sqlite3")
request = create_reviewer_request(
    title="Fix parser regression",
    requested_by="maintainer",
    goal="Restore nested configuration parsing",
    expected_outcome="Nested blocks parse without regressions",
    acceptance_criteria=("Existing tests pass", "New regression test passes"),
)
version = store.create(request)

loaded, version = store.get(request.request_id)
loaded.record_response(
    "reviewer-handle",
    "Please add a fixture for deeply nested input.",
    requested_changes=("Add a deeply nested fixture",),
)
version = store.update(loaded, expected_version=version)
```

## Guarantees

- SQLite commits requests and reviewer responses to durable storage.
- WAL mode and a busy timeout support concurrent local readers/writers.
- Duplicate creates fail instead of silently replacing an existing request.
- Updates require the version returned by `create` or `get`; stale updates fail with `ReviewerRequestConflictError`.
- Missing records raise `ReviewerRequestNotFoundError`.
- Status filtering and bounded listing are supported.
- This store does not transmit reviewer data to a remote service.

## Boundaries

This is persistence, not yet GitHub synchronization, reviewer authentication, notifications, a web form, or a distributed multi-host database. Back up the SQLite file as part of the project's normal data-backup process. Do not commit a live database containing reviewer data. Reviewer approval remains advisory and never authorizes code writes, branch merges, or policy bypasses.
