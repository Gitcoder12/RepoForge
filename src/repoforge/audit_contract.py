"""RF-07.2: append-only, hash-chained audit records for deterministic re-grading.

The ledger stores sanitized request/response text and explicit state transitions.
It is an integrity-evident local record, not a signed or tamper-proof remote log.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from repoforge.repologs import sanitize_log_text

AUDIT_SCHEMA_VERSION = 1
GENESIS = "0" * 64


def _digest(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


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
    """Create one canonical audit record with sanitized replay material."""
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id must be a non-empty string")
    for name, value in (("sequence", sequence), ("retry", retry)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    if not isinstance(parse_result, dict):
        raise TypeError("parse_result must be a dictionary")
    for name, value in (
        ("request", request),
        ("raw_response", raw_response),
        ("state_before", state_before),
        ("state_after", state_after),
        ("endpoint", endpoint),
    ):
        if not isinstance(value, str):
            raise TypeError(f"{name} must be a string")
    if not isinstance(previous_hash, str) or len(previous_hash) != 64:
        raise ValueError("previous_hash must be a SHA-256 hex digest")

    body = {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "run_id": run_id,
        "sequence": sequence,
        "request": sanitize_log_text(request, limit=20_000),
        "raw_response": sanitize_log_text(raw_response, limit=50_000),
        "raw_response_sha256": hashlib.sha256(raw_response.encode("utf-8")).hexdigest(),
        "parse_result": parse_result,
        "state_before": state_before,
        "state_after": state_after,
        "endpoint": sanitize_log_text(endpoint, limit=500),
        "retry": retry,
        "previous_hash": previous_hash,
    }
    body["record_hash"] = _digest(body)
    return body


def append_audit_record(path: str | Path, record: dict[str, Any]) -> None:
    """Append a record only if its hash and chain predecessor are valid."""
    target = Path(path)
    records = verify_audit_ledger(target)["records"] if target.exists() else []
    expected_previous = records[-1]["record_hash"] if records else GENESIS
    if record.get("previous_hash") != expected_previous:
        raise ValueError("audit record does not extend the current ledger")
    body = {key: value for key, value in record.items() if key != "record_hash"}
    if record.get("record_hash") != _digest(body):
        raise ValueError("audit record hash mismatch")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n")


def verify_audit_ledger(path: str | Path) -> dict[str, Any]:
    """Verify record hashes, predecessor links and monotonic per-run sequence."""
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
            if record.get("previous_hash") != previous:
                raise ValueError("previous hash mismatch")
            if record.get("record_hash") != _digest(body):
                raise ValueError("record hash mismatch")
            run_id = record.get("run_id")
            sequence = record.get("sequence")
            if (
                not isinstance(run_id, str)
                or isinstance(sequence, bool)
                or not isinstance(sequence, int)
            ):
                raise ValueError("invalid run identity or sequence")
            if sequence <= last_sequence.get(run_id, -1):
                raise ValueError("non-monotonic run sequence")
            last_sequence[run_id] = sequence
            previous = record["record_hash"]
            records.append(record)
        except (json.JSONDecodeError, ValueError, TypeError) as exc:
            errors.append(f"line {line_number}: {exc}")
            break
    return {"valid": not errors, "records": records, "errors": errors}
