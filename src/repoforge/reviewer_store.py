"""SQLite persistence for reviewer requests.

The store is local, durable, and independent of GitHub. Reviewer feedback is
stored as evidence only; it never grants permission to modify or merge code.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from repoforge.reviewer_intake import (
    ReviewerRequest,
    ReviewerResponse,
    ReviewStatus,
    RiskLevel,
)


class ReviewerRequestNotFoundError(KeyError):
    """Raised when a requested review record does not exist."""


class ReviewerRequestConflictError(RuntimeError):
    """Raised when a record changed since the caller last loaded it."""


class ReviewerRequestStore:
    """Thread/process-safe SQLite store with optimistic concurrency control."""

    SCHEMA_VERSION = 1

    def __init__(self, database_path: str | Path) -> None:
        raw_path = str(database_path)
        self.database_path = (
            raw_path if raw_path == ":memory:" else str(Path(raw_path).expanduser())
        )
            raw_path if raw_path == ":memory:" else str(Path(raw_path).expanduser())
        )
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            timeout=10.0,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS reviewer_requests (
                    request_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK(version >= 1),
                    payload TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS reviewer_store_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            row = connection.execute(
                "SELECT value FROM reviewer_store_metadata WHERE key = 'schema_version'"
            ).fetchone()
            if row is None:
                connection.execute(
                    "INSERT INTO reviewer_store_metadata(key, value) VALUES (?, ?)",
                    ("schema_version", str(self.SCHEMA_VERSION)),
                )
            elif int(row["value"]) > self.SCHEMA_VERSION:
                raise RuntimeError(
                    "Reviewer database schema is newer than this RepoForge version"
                )

    @staticmethod
    def _serialize(request: ReviewerRequest) -> str:
        return json.dumps(request.to_dict(), sort_keys=True, separators=(",", ":"))

    @staticmethod
    def _deserialize(payload: str) -> ReviewerRequest:
        data = json.loads(payload)
        data.pop("actionable", None)
        data["acceptance_criteria"] = tuple(data["acceptance_criteria"])
        data["constraints"] = tuple(data["constraints"])
        data["reproduction_steps"] = tuple(data["reproduction_steps"])
        data["evidence_refs"] = tuple(data["evidence_refs"])
        data["risk_level"] = RiskLevel(data["risk_level"])
        data["status"] = ReviewStatus(data["status"])
        data["responses"] = [
            ReviewerResponse(
                reviewer=item["reviewer"],
                response=item["response"],
                created_at=item["created_at"],
                requested_changes=tuple(item.get("requested_changes", ())),
                evidence_refs=tuple(item.get("evidence_refs", ())),
            )
            for item in data.get("responses", [])
        ]
        return ReviewerRequest(**data)

    def create(self, request: ReviewerRequest) -> int:
        """Insert a new request. Duplicate IDs are rejected, never overwritten."""
        payload = self._serialize(request)
        with closing(self._connect()) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    """
                    INSERT INTO reviewer_requests
                        (request_id, created_at, updated_at, version, payload)
                    VALUES (?, ?, ?, 1, ?)
                    """,
                    (request.request_id, request.created_at, request.created_at, payload),
                )
                connection.commit()
            except sqlite3.IntegrityError as exc:
                connection.rollback()
                raise ReviewerRequestConflictError(
                    f"review request already exists: {request.request_id}"
                ) from exc
            except Exception:
                connection.rollback()
                raise
        return 1

    def get(self, request_id: str) -> tuple[ReviewerRequest, int]:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT payload, version FROM reviewer_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
        if row is None:
            raise ReviewerRequestNotFoundError(request_id)
        return self._deserialize(row["payload"]), int(row["version"])

    def update(self, request: ReviewerRequest, *, expected_version: int) -> int:
        """Replace a record only if its version still matches the caller's copy."""
        if expected_version < 1:
            raise ValueError("expected_version must be at least 1")
        payload = self._serialize(request)
        updated_at = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as connection:
            try:
                connection.execute("BEGIN IMMEDIATE")
                cursor = connection.execute(
                    """
                    UPDATE reviewer_requests
                    SET payload = ?, updated_at = ?, version = version + 1
                    WHERE request_id = ? AND version = ?
                    """,
                    (payload, updated_at, request.request_id, expected_version),
                )
                if cursor.rowcount != 1:
                    exists = connection.execute(
                        "SELECT 1 FROM reviewer_requests WHERE request_id = ?",
                        (request.request_id,),
                    ).fetchone()
                    connection.rollback()
                    if exists is None:
                        raise ReviewerRequestNotFoundError(request.request_id)
                    raise ReviewerRequestConflictError(
                        f"stale reviewer request version: {request.request_id}"
                    )
                connection.commit()
            except Exception:
                if connection.in_transaction:
                    connection.rollback()
                raise
        return expected_version + 1

    def list(
        self,
        *,
        status: ReviewStatus | str | None = None,
        limit: int = 100,
    ) -> list[tuple[ReviewerRequest, int]]:
        """List newest requests first; optional status filtering is supported."""
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer between 1 and 1000")
        query = "SELECT payload, version FROM reviewer_requests"
        parameters: list[object] = []
        if status is not None:
            parsed_status = status if isinstance(status, ReviewStatus) else ReviewStatus(status)
            query += " WHERE json_extract(payload, '$.status') = ?"
            parameters.append(parsed_status.value)
        query += " ORDER BY created_at DESC, request_id LIMIT ?"
        parameters.append(limit)
        with closing(self._connect()) as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [
            (self._deserialize(row["payload"]), int(row["version"]))
            for row in rows
        ]
