"""Persistent multi-repository module registry and append-only event store."""
from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from .taxonomy import ModuleDescriptor, normalize_category


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _json(value: object) -> str:
    try:
        return json.dumps(
            value if value is not None else {},
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("payload must contain finite JSON-compatible values") from exc


def normalize_repository_id(value: str) -> str:
    """Normalize owner/repo, provider URL, or an explicit local project identifier."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("repository identifier is required")

    raw = value.strip()
    if "://" in raw:
        parsed = urlsplit(raw)
        if parsed.scheme not in {"http", "https", "ssh"} or not parsed.netloc:
            raise ValueError("unsupported repository URL")
        path = parsed.path.strip("/")
        if path.endswith(".git"):
            path = path[:-4]
        if not path:
            raise ValueError("repository URL must include a project path")
        return f"{parsed.netloc.casefold()}/{path.casefold()}"

    slug = raw.strip("/")
    if slug.endswith(".git"):
        slug = slug[:-4]
    slug = re.sub(r"/+", "/", slug).casefold()
    if not slug or any(part in {".", ".."} for part in slug.split("/")):
        raise ValueError("invalid repository identifier")
    if slug.count("/") == 1:
        return f"github.com/{slug}"
    return slug


class RepositoryStore:
    """SQLite store shared by every repository tracked by this RepoForge installation."""

    def __init__(self, database: str | Path | None = None) -> None:
        raw_database = database or (Path.home() / ".repoforge" / "observability.sqlite3")
        self.database = (
            ":memory:"
            if str(raw_database) == ":memory:"
            else str(Path(raw_database).expanduser())
        )
        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.database, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS repositories (
                    repo_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    source_url TEXT,
                    default_branch TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS modules (
                    repo_id TEXT NOT NULL REFERENCES repositories(repo_id) ON DELETE CASCADE,
                    module_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    entrypoints_json TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (repo_id, module_id)
                );
                CREATE INDEX IF NOT EXISTS idx_modules_category ON modules(category);
                CREATE TABLE IF NOT EXISTS events (
                    event_id TEXT PRIMARY KEY,
                    repo_id TEXT NOT NULL REFERENCES repositories(repo_id) ON DELETE CASCADE,
                    occurred_at TEXT NOT NULL,
                    category TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    module_id TEXT,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL,
                    commit_sha TEXT,
                    target_commit_sha TEXT,
                    details_json TEXT NOT NULL,
                    evidence_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_repo_time
                    ON events(repo_id, occurred_at);
                CREATE INDEX IF NOT EXISTS idx_events_category
                    ON events(category, occurred_at);
                """
            )

    def register_repository(
        self,
        identifier: str,
        *,
        display_name: str | None = None,
        source_url: str | None = None,
        default_branch: str | None = None,
        metadata: dict | None = None,
    ) -> dict:
        repo_id = normalize_repository_id(identifier)
        name = (display_name or repo_id.rsplit("/", 1)[-1]).strip()
        if not name:
            raise ValueError("display_name cannot be empty")
        now = _now()
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO repositories
                    (repo_id, display_name, source_url, default_branch, metadata_json,
                     created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(repo_id) DO UPDATE SET
                    display_name=excluded.display_name,
                    source_url=COALESCE(excluded.source_url, repositories.source_url),
                    default_branch=COALESCE(excluded.default_branch, repositories.default_branch),
                    metadata_json=CASE WHEN ? THEN excluded.metadata_json
                                       ELSE repositories.metadata_json END,
                    updated_at=excluded.updated_at
                """,
                (
                    repo_id,
                    name,
                    source_url,
                    default_branch,
                    _json(metadata),
                    now,
                    now,
                    metadata is not None,
                ),
            )
        return self.get_repository(repo_id)

    def get_repository(self, identifier: str) -> dict:
        repo_id = normalize_repository_id(identifier)
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM repositories WHERE repo_id=?", (repo_id,)
            ).fetchone()
        if row is None:
            raise KeyError(repo_id)
        result = dict(row)
        result["metadata"] = json.loads(result.pop("metadata_json"))
        return result

    def list_repositories(self, *, limit: int = 1000) -> list[dict]:
        if limit < 1:
            raise ValueError("limit must be positive")
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM repositories ORDER BY repo_id LIMIT ?", (limit,)
            ).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["metadata"] = json.loads(item.pop("metadata_json"))
            results.append(item)
        return results

    def register_module(self, identifier: str, module: ModuleDescriptor) -> dict:
        repo_id = normalize_repository_id(identifier)
        if not isinstance(module, ModuleDescriptor):
            raise TypeError("module must be a ModuleDescriptor")
        now = _now()
        with self._connect() as db:
            exists = db.execute(
                "SELECT 1 FROM repositories WHERE repo_id=?", (repo_id,)
            ).fetchone()
            if exists is None:
                raise KeyError(f"repository is not registered: {repo_id}")
            db.execute(
                """
                INSERT INTO modules
                    (repo_id, module_id, name, category, description, status, tags_json,
                     entrypoints_json, evidence_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(repo_id, module_id) DO UPDATE SET
                    name=excluded.name, category=excluded.category,
                    description=excluded.description, status=excluded.status,
                    tags_json=excluded.tags_json, entrypoints_json=excluded.entrypoints_json,
                    evidence_json=excluded.evidence_json, updated_at=excluded.updated_at
                """,
                (
                    repo_id,
                    module.module_id,
                    module.name,
                    module.category,
                    module.description,
                    module.status,
                    _json(module.tags),
                    _json(module.entrypoints),
                    _json(module.evidence_refs),
                    now,
                ),
            )
        return {
            "repository_id": repo_id,
            "module_id": module.module_id,
            "category": module.category,
        }

    def list_modules(self, identifier: str, *, category: str | None = None) -> list[dict]:
        repo_id = normalize_repository_id(identifier)
        sql = "SELECT * FROM modules WHERE repo_id=?"
        args = [repo_id]
        if category is not None:
            sql += " AND category=?"
            args.append(normalize_category(category))
        sql += " ORDER BY category, name"
        with self._connect() as db:
            rows = db.execute(sql, args).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            for source, target in (
                ("tags_json", "tags"),
                ("entrypoints_json", "entrypoints"),
                ("evidence_json", "evidence_refs"),
            ):
                item[target] = json.loads(item.pop(source))
            results.append(item)
        return results

    def append_event(
        self,
        identifier: str,
        *,
        category: str,
        event_type: str,
        title: str,
        severity: str = "info",
        module_id: str | None = None,
        status: str = "recorded",
        commit_sha: str | None = None,
        target_commit_sha: str | None = None,
        details: dict | None = None,
        evidence: list[str] | None = None,
        occurred_at: str | None = None,
    ) -> dict:
        repo_id = normalize_repository_id(identifier)
        category = normalize_category(category)
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type is required")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("title is required")
        if severity not in {"debug", "info", "warning", "error", "critical"}:
            raise ValueError("unsupported severity")
        if details is not None and not isinstance(details, dict):
            raise ValueError("details must be an object")
        if evidence is not None and (
            not isinstance(evidence, list)
            or not all(isinstance(item, str) for item in evidence)
        ):
            raise ValueError("evidence must be a list of strings")

        event = {
            "event_id": str(uuid4()),
            "repository_id": repo_id,
            "occurred_at": occurred_at or _now(),
            "category": category,
            "event_type": event_type.strip(),
            "severity": severity,
            "module_id": module_id,
            "title": title.strip(),
            "status": status,
            "commit_sha": commit_sha,
            "target_commit_sha": target_commit_sha,
            "details": details or {},
            "evidence": evidence or [],
        }
        with self._connect() as db:
            exists = db.execute(
                "SELECT 1 FROM repositories WHERE repo_id=?", (repo_id,)
            ).fetchone()
            if exists is None:
                raise KeyError(f"repository is not registered: {repo_id}")
            db.execute(
                "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    event["event_id"],
                    repo_id,
                    event["occurred_at"],
                    category,
                    event["event_type"],
                    severity,
                    module_id,
                    event["title"],
                    status,
                    commit_sha,
                    target_commit_sha,
                    _json(event["details"]),
                    _json(event["evidence"]),
                ),
            )
        return event

    def list_events(
        self,
        identifier: str | None = None,
        *,
        category: str | None = None,
        event_type: str | None = None,
        severity: str | None = None,
        limit: int = 100,
    ) -> list[dict]:
        if limit < 1:
            raise ValueError("limit must be positive")
        clauses = []
        args = []
        if identifier is not None:
            clauses.append("repo_id=?")
            args.append(normalize_repository_id(identifier))
        if category is not None:
            clauses.append("category=?")
            args.append(normalize_category(category))
        if event_type is not None:
            clauses.append("event_type=?")
            args.append(event_type)
        if severity is not None:
            clauses.append("severity=?")
            args.append(severity)
        sql = "SELECT * FROM events"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY occurred_at DESC, event_id DESC LIMIT ?"
        args.append(limit)
        with self._connect() as db:
            rows = db.execute(sql, args).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            item["evidence"] = json.loads(item.pop("evidence_json"))
            item["repository_id"] = item.pop("repo_id")
            results.append(item)
        return results

    def export_jsonl(
        self, path: str | Path, *, identifier: str | None = None
    ) -> int:
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        events = self.list_events(identifier, limit=2_147_483_647)
        with destination.open("w", encoding="utf-8") as stream:
            for event in reversed(events):
                stream.write(_json(event) + os.linesep)
        return len(events)

    def ingest_jsonl(
        self, path: str | Path, *, register_missing: bool = False
    ) -> dict[str, int]:
        """Idempotently import events from JSONL exports across repositories."""
        imported = 0
        duplicates = 0
        with Path(path).open("r", encoding="utf-8") as stream, self._connect() as db:
            for line_number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        raise ValueError("each JSONL row must be an object")
                    repo_id = normalize_repository_id(
                        row.get("repository_id") or row.get("repo_id")
                    )
                    event_id = str(row.get("event_id") or uuid4())
                    category = normalize_category(row["category"])
                    event_type = row["event_type"].strip()
                    title = row["title"].strip()
                    severity = row.get("severity", "info")
                    if not event_type or not title:
                        raise ValueError("event_type and title are required")
                    if severity not in {"debug", "info", "warning", "error", "critical"}:
                        raise ValueError("unsupported severity")
                    details = row.get("details") or {}
                    evidence = row.get("evidence") or []
                    if not isinstance(details, dict) or not isinstance(evidence, list):
                        raise ValueError("details must be an object and evidence must be a list")
                    now = _now()
                    exists = db.execute(
                        "SELECT 1 FROM repositories WHERE repo_id=?", (repo_id,)
                    ).fetchone()
                    if exists is None:
                        if not register_missing:
                            raise KeyError(f"repository is not registered: {repo_id}")
                        db.execute(
                            "INSERT OR IGNORE INTO repositories VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (repo_id, repo_id.rsplit("/", 1)[-1], None, None, "{}", now, now),
                        )
                    before = db.total_changes
                    db.execute(
                        "INSERT OR IGNORE INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            event_id,
                            repo_id,
                            row.get("occurred_at") or now,
                            category,
                            event_type,
                            severity,
                            row.get("module_id"),
                            title,
                            row.get("status", "recorded"),
                            row.get("commit_sha"),
                            row.get("target_commit_sha"),
                            _json(details),
                            _json(evidence),
                        ),
                    )
                    if db.total_changes > before:
                        imported += 1
                    else:
                        duplicates += 1
                except (KeyError, TypeError, ValueError, AttributeError) as exc:
                    raise ValueError(
                        f"invalid event at JSONL line {line_number}: {exc}"
                    ) from exc
        return {"imported": imported, "duplicates": duplicates}

    def summary(self) -> dict[str, int]:
        with self._connect() as db:
            return {
                "repositories": db.execute(
                    "SELECT COUNT(*) FROM repositories"
                ).fetchone()[0],
                "modules": db.execute(
                    "SELECT COUNT(*) FROM modules"
                ).fetchone()[0],
                "events": db.execute("SELECT COUNT(*) FROM events").fetchone()[0],
            }
