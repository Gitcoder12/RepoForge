"""RF-07.2: append-only, hash-chained audit records for deterministic re-grading.

The ledger stores sanitized request/response text and explicit state transitions.
It is an integrity-evident local record, not a signed or tamper-proof remote log.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

try:
    import fcntl as _fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    _fcntl = None  # type: ignore[assignment]

from repoforge.repologs import sanitize_log_text

AUDIT_SCHEMA_VERSION = 1
EVIDENCE_BUNDLE_SCHEMA_VERSION = 1
EVIDENCE_BUNDLE_TYPE = "repoforge_audit_evidence_bundle"
GENESIS = "0" * 64
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


@contextmanager
def _audit_file_lock(target: Path) -> Iterator[None]:
    """Acquire an exclusive cross-process lock around audit ledger verify+append."""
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


def _canonical_bytes(payload: Any) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_bytes(payload)).hexdigest()


def _sanitize_recursive(value: Any, *, str_limit: int = 10_000) -> Any:
    """Recursively sanitize all strings inside nested dicts/lists/tuples."""
    if isinstance(value, str):
        return sanitize_log_text(value, limit=str_limit) or ""
    if isinstance(value, dict):
        return {
            (sanitize_log_text(str(k), limit=200) or ""): _sanitize_recursive(
                v, str_limit=str_limit
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_sanitize_recursive(item, str_limit=str_limit) for item in value]
    if isinstance(value, tuple):
        return [_sanitize_recursive(item, str_limit=str_limit) for item in value]
    return value


def build_audit_record(
    *,
    run_id: str,
    sequence: int,
    request: str,
    raw_response: str,
    parse_result: dict[str, Any],
    state_before: str,
    state_after: str,
    endpoint: str,
    retry: int = 0,
    previous_hash: str = GENESIS,
) -> dict[str, Any]:
    """Create one canonical audit record with recursively sanitized replay material."""
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")
    for name, value in (("sequence", sequence), ("retry", retry)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    if not isinstance(parse_result, dict):
        raise TypeError("parse_result must be a dictionary")
    for name, text_value in (
        ("request", request),
        ("raw_response", raw_response),
        ("state_before", state_before),
        ("state_after", state_after),
        ("endpoint", endpoint),
    ):
        if not isinstance(text_value, str):
            raise TypeError(f"{name} must be a string")
    if not isinstance(previous_hash, str) or not _HEX64_RE.match(previous_hash):
        raise ValueError("previous_hash must be a 64-character lowercase SHA-256 hex digest")

    sanitized_parse = _sanitize_recursive(parse_result)
    body: dict[str, Any] = {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "run_id": sanitize_log_text(run_id, limit=200) or "",
        "sequence": sequence,
        "request": sanitize_log_text(request, limit=20_000) or "",
        "raw_response": sanitize_log_text(raw_response, limit=50_000) or "",
        "raw_response_sha256": hashlib.sha256(raw_response.encode("utf-8")).hexdigest(),
        "parse_result": sanitized_parse,
        "state_before": sanitize_log_text(state_before, limit=1_000) or "",
        "state_after": sanitize_log_text(state_after, limit=1_000) or "",
        "endpoint": sanitize_log_text(endpoint, limit=500) or "",
        "retry": retry,
        "previous_hash": previous_hash,
    }
    body["record_hash"] = _digest(body)
    return body


def append_audit_record(path: str | Path, record: dict[str, Any]) -> None:
    """Append a record only if the existing ledger is intact and the record extends it."""
    if not isinstance(record, dict):
        raise TypeError("record must be a dictionary")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with _audit_file_lock(target):
        if target.exists():
            verification = verify_audit_ledger(target)
            if not verification["valid"]:
                raise ValueError(
                    "cannot append to corrupted audit ledger: " + "; ".join(verification["errors"])
                )
            records = verification["records"]
        else:
            records = []

        expected_previous = records[-1]["record_hash"] if records else GENESIS
        prev_hash = record.get("previous_hash")
        if not isinstance(prev_hash, str) or not _HEX64_RE.match(prev_hash):
            raise ValueError("previous_hash must be a 64-character lowercase SHA-256 hex digest")
        if prev_hash != expected_previous:
            raise ValueError("audit record does not extend the current ledger")

        run_id = record.get("run_id")
        sequence = record.get("sequence")
        if (
            not isinstance(run_id, str)
            or not run_id.strip()
            or isinstance(sequence, bool)
            or not isinstance(sequence, int)
            or sequence < 0
        ):
            raise ValueError("invalid run identity or sequence")

        last_seq = -1
        for existing in records:
            if existing.get("run_id") == run_id:
                last_seq = int(existing["sequence"])
        if sequence != last_seq + 1:
            raise ValueError(
                f"non-monotonic sequence for run_id {run_id!r}: "
                f"expected {last_seq + 1}, got {sequence}"
            )

        body = {key: value for key, value in record.items() if key != "record_hash"}
        if record.get("record_hash") != _digest(body):
            raise ValueError("audit record hash mismatch")

        line = json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
        with target.open("a", encoding="utf-8") as handle:
            handle.write(line)


def verify_audit_ledger(path: str | Path) -> dict[str, Any]:
    """Verify record hashes, predecessor links and strictly monotonic per-run sequence."""
    target = Path(path)
    if not target.exists():
        return {"valid": True, "records": [], "errors": []}
    records: list[dict[str, Any]] = []
    errors: list[str] = []
    previous = GENESIS
    last_sequence: dict[str, int] = {}
    for line_number, raw in enumerate(target.read_text(encoding="utf-8").splitlines(), 1):
        try:
            record = json.loads(raw)
            if not isinstance(record, dict):
                raise ValueError("record must be an object")
            body = {key: value for key, value in record.items() if key != "record_hash"}
            prev_hash = record.get("previous_hash")
            if not isinstance(prev_hash, str) or not _HEX64_RE.match(prev_hash):
                raise ValueError("invalid previous_hash format")
            if prev_hash != previous:
                raise ValueError("previous hash mismatch")
            rec_hash = record.get("record_hash")
            if not isinstance(rec_hash, str) or not _HEX64_RE.match(rec_hash):
                raise ValueError("invalid record_hash format")
            if rec_hash != _digest(body):
                raise ValueError("record hash mismatch")
            run_id = record.get("run_id")
            sequence = record.get("sequence")
            if (
                not isinstance(run_id, str)
                or not run_id.strip()
                or isinstance(sequence, bool)
                or not isinstance(sequence, int)
                or sequence < 0
            ):
                raise ValueError("invalid run identity or sequence")
            expected_seq = last_sequence.get(run_id, -1) + 1
            if sequence != expected_seq:
                raise ValueError(
                    f"non-monotonic run sequence (expected {expected_seq}, got {sequence})"
                )
            last_sequence[run_id] = sequence
            previous = rec_hash
            records.append(record)
        except (json.JSONDecodeError, ValueError, TypeError) as exc:
            errors.append(f"line {line_number}: {exc}")
            break
    return {"valid": not errors, "records": records, "errors": errors}


def export_evidence_bundle(
    ledger_path: str | Path,
    *,
    source_repo: str = "RepoForge",
) -> dict[str, Any]:
    """RF-07.3: Export a canonical, hash-sealed audit evidence bundle for RF-08 / ARK intake."""
    if not isinstance(source_repo, str) or not source_repo.strip():
        raise ValueError("source_repo must be a non-empty string")
    target = Path(ledger_path).expanduser().resolve()
    if not target.is_file():
        raise FileNotFoundError(f"Audit ledger not found: {target}")

    verified = verify_audit_ledger(target)
    if not verified["valid"]:
        raise ValueError(
            "Refusing to export corrupted audit ledger: " + "; ".join(verified["errors"])
        )
    records: list[dict[str, Any]] = verified["records"]
    if not records:
        raise ValueError("Audit ledger is empty; cannot export an empty evidence bundle")

    run_ids = sorted({str(r["run_id"]) for r in records})
    if len(run_ids) != 1:
        raise ValueError(
            f"Audit ledger contains multiple run_ids ({run_ids}); "
            "each evidence bundle must cover a single run_id"
        )

    manifest: dict[str, Any] = {
        "run_id": run_ids[0],
        "record_count": len(records),
        "first_sequence": int(records[0]["sequence"]),
        "last_sequence": int(records[-1]["sequence"]),
        "genesis_hash": str(records[0]["previous_hash"]),
        "chain_head_hash": str(records[-1]["record_hash"]),
        "sanitized": True,
    }
    payload_to_hash: dict[str, Any] = {
        "schema_version": EVIDENCE_BUNDLE_SCHEMA_VERSION,
        "bundle_type": EVIDENCE_BUNDLE_TYPE,
        "source_repo": source_repo.strip(),
        "manifest": manifest,
        "records": records,
    }
    bundle_sha256 = hashlib.sha256(_canonical_bytes(payload_to_hash)).hexdigest()
    bundle_id = f"eb-{bundle_sha256[:16]}"
    return {
        "schema_version": EVIDENCE_BUNDLE_SCHEMA_VERSION,
        "bundle_type": EVIDENCE_BUNDLE_TYPE,
        "bundle_id": bundle_id,
        "source_repo": source_repo.strip(),
        "manifest": manifest,
        "records": records,
        "bundle_sha256": bundle_sha256,
    }
