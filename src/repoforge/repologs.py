"""RepoLogs — Local, privacy-first operational and error logging for RepoForge upgrades.

Logs command outcomes, repository classes, timings, and sanitized errors into a
local JSONL ledger (``~/.repoforge/logs/repoforge_events.jsonl`` by default, or
``REPOFORGE_LOG_DIR``). Zero hidden network telemetry: logs stay on the user's
machine and are scrubbed of credentials before writing so maintainers can turn
real failure logs into targeted RepoForge upgrades.
"""

from __future__ import annotations

import json
import math
import os
import re
import statistics
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import fcntl as _fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    _fcntl = None  # type: ignore[assignment]

REPOLOGS_SCHEMA_VERSION = 1

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{10,}\b"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{10,}\b"), "[REDACTED_GH_PAT]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "[REDACTED_SLACK_TOKEN]"),
    (re.compile(r"\b(?:sk|gsk|xai)-[A-Za-z0-9_-]{10,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]{8,}"), r"\1[REDACTED_TOKEN]"),
    (
        re.compile(
            r"""(?i)((?:api[_-]?key|token|secret|password)\s*[=:]\s*["']?)[^\s,;"']{8,}["']?"""
        ),
        r"\1[REDACTED]",
    ),
)


@contextmanager
def _append_file_lock(target: Path) -> Iterator[None]:
    """Acquire an exclusive cross-process lock around JSONL appends on POSIX hosts."""
    if _fcntl is None:
        yield
        return
    lock_path = target.with_name(target.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as lock_handle:
        _fcntl.flock(lock_handle.fileno(), _fcntl.LOCK_EX)
        try:
            yield
        finally:
            _fcntl.flock(lock_handle.fileno(), _fcntl.LOCK_UN)


def default_log_path() -> Path:
    env_dir = os.environ.get("REPOFORGE_LOG_DIR", "").strip()
    base = (
        Path(env_dir).expanduser().resolve() if env_dir else (Path.home() / ".repoforge" / "logs")
    )
    return base / "repoforge_events.jsonl"


def sanitize_log_text(text: str | None, *, limit: int = 500) -> str | None:
    """Scrub common API keys and bearer tokens before persisting any log field."""
    if text is None:
        return None
    cleaned = str(text).strip()
    for pattern, replacement in _SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:limit]


def record_event(
    command: str,
    *,
    status: str,
    repo_name: str | None = None,
    repo_class: str | None = None,
    duration_ms: float | None = None,
    error_type: str | None = None,
    error_message: str | None = None,
    metadata: dict[str, Any] | None = None,
    log_path: str | Path | None = None,
) -> dict[str, Any]:
    """Append one sanitized operational event to the local RepoLogs JSONL file."""
    if status not in {"ok", "error", "blocked"}:
        raise ValueError("status must be one of 'ok', 'error', 'blocked'")
    if duration_ms is not None and (
        isinstance(duration_ms, bool)
        or not isinstance(duration_ms, (int, float))
        or not math.isfinite(float(duration_ms))
    ):
        raise ValueError("duration_ms must be a finite number or None")
    target = Path(log_path).expanduser().resolve() if log_path is not None else default_log_path()
    target.parent.mkdir(parents=True, exist_ok=True)

    safe_meta: dict[str, Any] = {}
    if isinstance(metadata, dict):
        for k, v in metadata.items():
            key = str(k)[:64]
            if any(s in key.lower() for s in ("token", "secret", "password", "api_key")):
                safe_meta[key] = "[REDACTED]"
            elif isinstance(v, str):
                safe_meta[key] = sanitize_log_text(v, limit=200)
            elif isinstance(v, bool) or v is None:
                safe_meta[key] = v
            elif isinstance(v, (int, float)):
                if not math.isfinite(float(v)):
                    raise ValueError(f"metadata[{key!r}] must be finite")
                safe_meta[key] = v
            else:
                safe_meta[key] = sanitize_log_text(str(v), limit=200)

    event: dict[str, Any] = {
        "schema_version": REPOLOGS_SCHEMA_VERSION,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "command": command.strip()[:64],
        "status": status,
        "repo_name": sanitize_log_text(repo_name, limit=120),
        "repo_class": sanitize_log_text(repo_class, limit=64),
        "duration_ms": round(float(duration_ms), 2) if duration_ms is not None else None,
        "error_type": sanitize_log_text(error_type, limit=80),
        "error_message": sanitize_log_text(error_message, limit=500),
        "metadata": safe_meta,
    }
    serialized = json.dumps(event, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    with _append_file_lock(target):
        with target.open("a", encoding="utf-8") as handle:
            handle.write(serialized)
    return event


def load_events(
    log_path: str | Path | None = None,
    *,
    limit: int = 200,
    status_filter: str | None = None,
) -> dict[str, Any]:
    """Read recent operational events without failing on corrupt lines."""
    target = Path(log_path).expanduser().resolve() if log_path is not None else default_log_path()
    if not target.exists():
        return {"log_path": str(target), "malformed_lines": 0, "events": []}

    events: list[dict[str, Any]] = []
    malformed = 0
    for line in target.read_text(encoding="utf-8", errors="replace").splitlines():
        raw = line.strip()
        if not raw:
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError:
            malformed += 1
            continue
        if not isinstance(row, dict):
            malformed += 1
            continue
        if status_filter and row.get("status") != status_filter:
            continue
        events.append(row)

    return {
        "log_path": str(target),
        "malformed_lines": malformed,
        "events": events[-limit:] if limit > 0 else events,
    }


def summarize_logs_for_upgrades(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate RepoLogs into error clusters and concrete upgrade recommendations."""
    status_counts: Counter[str] = Counter()
    class_counts: Counter[str] = Counter()
    error_clusters: Counter[tuple[str, str, str]] = Counter()
    durations: list[float] = []

    for row in events:
        status = str(row.get("status") or "unknown")
        status_counts[status] += 1
        rc = str(row.get("repo_class") or "unknown")
        class_counts[rc] += 1
        dur = row.get("duration_ms")
        if isinstance(dur, (int, float)) and not isinstance(dur, bool) and dur >= 0:
            durations.append(float(dur))
        if status in {"error", "blocked"}:
            cmd = str(row.get("command") or "unknown")
            err = str(row.get("error_type") or status)
            error_clusters[(cmd, rc, err)] += 1

    upgrade_recommendations: list[dict[str, Any]] = []
    for (cmd, rc, err), count in error_clusters.most_common(10):
        upgrade_recommendations.append(
            {
                "command": cmd,
                "repo_class": rc,
                "error_type": err,
                "occurrences": count,
                "suggested_action": (
                    f"Investigate recurring '{err}' in `repoforge {cmd}` for RepoClass '{rc}' "
                    "and add a regression fixture in tests/."
                ),
            }
        )

    return {
        "total_events": len(events),
        "status_counts": dict(sorted(status_counts.items())),
        "repo_class_counts": dict(sorted(class_counts.items())),
        "median_duration_ms": round(statistics.median(durations), 2) if durations else None,
        "max_duration_ms": round(max(durations), 2) if durations else None,
        "upgrade_recommendations": upgrade_recommendations,
    }
