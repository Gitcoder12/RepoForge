"""Cryptographic plan-digest binding and immutable checkpoint manifests (RF-2).

Binds human approval to an exact immutable SHA-256 digest of the proposed actions,
base Git SHA, and pre-write file hashes so stale or tampered plans fail closed
before any filesystem write occurs.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repoforge.policy import PolicyEngine

MANIFEST_SCHEMA_VERSION = "1.0"
APPROVAL_RECEIPT_SCHEMA_VERSION = "1.0"
_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class ApprovalCheckResult:
    """Result of verifying a plan digest and workspace preconditions."""

    valid: bool
    reason: str
    computed_digest: str


def compute_bytes_sha256(data: bytes) -> str:
    """Return lowercase hex SHA-256 digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def compute_file_sha256(path: Path) -> str | None:
    """Return SHA-256 hex digest of an existing file, or None if absent."""
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError(f"Expected regular file for hashing: {path}")
    return compute_bytes_sha256(path.read_bytes())


def _canonical_json_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def compute_plan_digest(
    *,
    base_git_sha: str,
    actions: list[dict[str, Any]],
    before_hashes: dict[str, str | None],
) -> str:
    """Compute a deterministic SHA-256 digest for an immutable edit plan."""
    canonical = _canonical_json_bytes(
        {
            "schema_version": MANIFEST_SCHEMA_VERSION,
            "base_git_sha": base_git_sha,
            "actions": actions,
            "before_hashes": {k: before_hashes[k] for k in sorted(before_hashes)},
        }
    )
    return compute_bytes_sha256(canonical)


def verify_plan_approval(
    *,
    repo_root: str | Path,
    approved_digest: str,
    expected_base_sha: str,
    current_base_sha: str,
    actions: list[dict[str, Any]],
    expected_before_hashes: dict[str, str | None],
) -> ApprovalCheckResult:
    """Verify plan digest, base commit SHA, action coverage, and pre-write hashes (fail closed)."""
    root = Path(repo_root).resolve()
    computed = compute_plan_digest(
        base_git_sha=expected_base_sha,
        actions=actions,
        before_hashes=expected_before_hashes,
    )
    if not approved_digest or not hmac.compare_digest(approved_digest, computed):
        return ApprovalCheckResult(
            valid=False,
            reason="approved plan digest does not match proposal",
            computed_digest=computed,
        )
    if not expected_base_sha or not hmac.compare_digest(expected_base_sha, current_base_sha):
        return ApprovalCheckResult(
            valid=False,
            reason="repository HEAD changed since proposal was generated",
            computed_digest=computed,
        )

    normalized_expected: dict[str, str | None] = {}
    for rel_path, expected_hash in sorted(expected_before_hashes.items()):
        norm_rel = PolicyEngine._normalize_path(rel_path)
        if norm_rel is None:
            return ApprovalCheckResult(
                valid=False,
                reason=f"invalid or unsafe path in expected_before_hashes: {rel_path!r}",
                computed_digest=computed,
            )
        normalized_expected[norm_rel] = expected_hash

    for action in actions:
        if not isinstance(action, dict):
            return ApprovalCheckResult(
                valid=False,
                reason="each action must be a JSON object",
                computed_digest=computed,
            )
        norm_file = PolicyEngine._normalize_path(action.get("file"))
        if norm_file is None:
            return ApprovalCheckResult(
                valid=False,
                reason=f"invalid or unsafe action path: {action.get('file')!r}",
                computed_digest=computed,
            )
        if norm_file not in normalized_expected:
            return ApprovalCheckResult(
                valid=False,
                reason=f"action path missing from expected_before_hashes: {norm_file}",
                computed_digest=computed,
            )

    for rel_path, expected_hash in sorted(normalized_expected.items()):
        lexical = root / rel_path
        target = lexical.resolve()
        try:
            target.relative_to(root)
        except ValueError:
            return ApprovalCheckResult(
                valid=False,
                reason=f"path escapes repository root: {rel_path}",
                computed_digest=computed,
            )
        if lexical.is_symlink() or target != lexical:
            return ApprovalCheckResult(
                valid=False,
                reason=f"symlink traversal detected for {rel_path}",
                computed_digest=computed,
            )
        actual_hash = compute_file_sha256(target)
        if actual_hash != expected_hash:
            return ApprovalCheckResult(
                valid=False,
                reason=f"pre-write content changed for {rel_path}",
                computed_digest=computed,
            )
    return ApprovalCheckResult(valid=True, reason="ok", computed_digest=computed)


def build_checkpoint_manifest(
    *,
    base_git_sha: str,
    plan_digest: str,
    before_hashes: dict[str, str | None],
    after_hashes: dict[str, str | None],
    validation_passed: bool,
) -> dict[str, Any]:
    """Create an immutable, path-scoped checkpoint manifest without mutating Git state."""
    return {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "base_git_sha": base_git_sha,
        "plan_digest": plan_digest,
        "touched_paths": sorted(set(before_hashes) | set(after_hashes)),
        "before_hashes": {k: before_hashes[k] for k in sorted(before_hashes)},
        "after_hashes": {k: after_hashes[k] for k in sorted(after_hashes)},
        "validation_passed": bool(validation_passed),
    }


def _coerce_signing_key(signing_key: str | bytes) -> bytes:
    if isinstance(signing_key, bytes):
        key_bytes = signing_key
    elif isinstance(signing_key, str):
        key_bytes = signing_key.encode("utf-8")
    else:
        raise ValueError("signing_key must be non-empty bytes or str")
    if not key_bytes:
        raise ValueError("signing_key must not be empty")
    return key_bytes


def build_approval_receipt(
    plan_digest: str,
    approver: str,
    paths: Iterable[str],
    pre_write_hashes: Mapping[str, str | None],
    signing_key: str | bytes,
    approved_at_utc: str | None = None,
) -> dict[str, Any]:
    """Create an HMAC-SHA256 signed human-approval receipt (ROADMAP #23)."""
    key_bytes = _coerce_signing_key(signing_key)
    clean_digest = plan_digest.strip().lower() if isinstance(plan_digest, str) else ""
    if not _SHA256_HEX_RE.match(clean_digest):
        raise ValueError("plan_digest must be a 64-character lowercase hexadecimal SHA-256 string")
    if not isinstance(approver, str) or not approver.strip():
        raise ValueError("approver must be a non-empty string")
    clean_approver = approver.strip()

    normalized_paths: set[str] = set()
    for raw_path in paths:
        norm = PolicyEngine._normalize_path(raw_path)
        if norm is None:
            raise ValueError(f"invalid or unsafe approval path: {raw_path!r}")
        normalized_paths.add(norm)
    if not normalized_paths:
        raise ValueError("paths must contain at least one approved repository-relative path")

    if not isinstance(pre_write_hashes, Mapping):
        raise ValueError("pre_write_hashes must be a mapping")
    normalized_hashes: dict[str, str | None] = {}
    for raw_path, raw_hash in pre_write_hashes.items():
        norm = PolicyEngine._normalize_path(raw_path)
        if norm is None:
            raise ValueError(f"invalid or unsafe path in pre_write_hashes: {raw_path!r}")
        if raw_hash is None:
            normalized_hashes[norm] = None
        elif isinstance(raw_hash, str) and _SHA256_HEX_RE.match(raw_hash.strip().lower()):
            normalized_hashes[norm] = raw_hash.strip().lower()
        else:
            raise ValueError(f"invalid SHA-256 hash for {norm!r}")

    missing = sorted(normalized_paths - set(normalized_hashes))
    if missing:
        raise ValueError(f"pre_write_hashes missing approved path(s): {', '.join(missing)}")

    timestamp = (
        approved_at_utc.strip()
        if isinstance(approved_at_utc, str) and approved_at_utc.strip()
        else datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    body: dict[str, Any] = {
        "schema_version": APPROVAL_RECEIPT_SCHEMA_VERSION,
        "receipt_type": "repoforge_approval_receipt",
        "algorithm": "hmac-sha256",
        "plan_digest": clean_digest,
        "approver": clean_approver,
        "approved_at_utc": timestamp,
        "paths": sorted(normalized_paths),
        "pre_write_hashes": {k: normalized_hashes[k] for k in sorted(normalized_hashes)},
    }
    signature = hmac.new(key_bytes, _canonical_json_bytes(body), hashlib.sha256).hexdigest()
    return {**body, "signature": signature}


def verify_approval_receipt(
    receipt: Any,
    signing_key: str | bytes,
    *,
    expected_plan_digest: str | None = None,
    expected_paths: Iterable[str] | None = None,
    expected_pre_write_hashes: Mapping[str, str | None] | None = None,
) -> dict[str, Any]:
    """Fail-closed verification of an HMAC-SHA256 signed approval receipt (ROADMAP #23)."""
    if not isinstance(receipt, Mapping):
        return {"valid": False, "reason": "receipt must be a JSON object"}
    try:
        key_bytes = _coerce_signing_key(signing_key)
    except ValueError as exc:
        return {"valid": False, "reason": str(exc)}

    required_fields = (
        "schema_version",
        "receipt_type",
        "algorithm",
        "plan_digest",
        "approver",
        "approved_at_utc",
        "paths",
        "pre_write_hashes",
        "signature",
    )
    for field_name in required_fields:
        if field_name not in receipt:
            return {"valid": False, "reason": f"missing required field: {field_name}"}

    if receipt.get("schema_version") != APPROVAL_RECEIPT_SCHEMA_VERSION:
        return {"valid": False, "reason": "unsupported receipt schema_version"}
    if receipt.get("receipt_type") != "repoforge_approval_receipt":
        return {"valid": False, "reason": "invalid receipt_type"}
    if receipt.get("algorithm") != "hmac-sha256":
        return {"valid": False, "reason": "unsupported signature algorithm"}

    plan_digest = receipt.get("plan_digest")
    if not isinstance(plan_digest, str) or not _SHA256_HEX_RE.match(plan_digest):
        return {"valid": False, "reason": "invalid plan_digest"}
    approver = receipt.get("approver")
    if not isinstance(approver, str) or not approver.strip():
        return {"valid": False, "reason": "invalid approver"}
    approved_at = receipt.get("approved_at_utc")
    if not isinstance(approved_at, str) or not approved_at.strip():
        return {"valid": False, "reason": "invalid approved_at_utc"}

    raw_paths = receipt.get("paths")
    if not isinstance(raw_paths, list) or not raw_paths:
        return {"valid": False, "reason": "paths must be a non-empty list"}
    norm_paths: list[str] = []
    for item in raw_paths:
        norm = PolicyEngine._normalize_path(item)
        if norm is None or norm != item:
            return {"valid": False, "reason": f"invalid or unnormalized path in receipt: {item!r}"}
        norm_paths.append(norm)
    if norm_paths != sorted(set(norm_paths)):
        return {"valid": False, "reason": "receipt paths must be unique and sorted"}

    raw_hashes = receipt.get("pre_write_hashes")
    if not isinstance(raw_hashes, Mapping):
        return {"valid": False, "reason": "pre_write_hashes must be a mapping"}
    for k, v in raw_hashes.items():
        norm_k = PolicyEngine._normalize_path(k)
        if norm_k is None or norm_k != k:
            return {"valid": False, "reason": f"invalid path in pre_write_hashes: {k!r}"}
        if v is not None and (not isinstance(v, str) or not _SHA256_HEX_RE.match(v)):
            return {"valid": False, "reason": f"invalid hash value for {k!r}"}
    for p in norm_paths:
        if p not in raw_hashes:
            return {"valid": False, "reason": f"approved path missing from pre_write_hashes: {p}"}

    signature = receipt.get("signature")
    if not isinstance(signature, str) or not _SHA256_HEX_RE.match(signature):
        return {"valid": False, "reason": "invalid signature format"}

    body = {k: v for k, v in receipt.items() if k != "signature"}
    try:
        canonical = _canonical_json_bytes(body)
    except (TypeError, ValueError) as exc:
        return {"valid": False, "reason": f"receipt is not canonical JSON: {exc}"}
    expected_sig = hmac.new(key_bytes, canonical, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected_sig):
        return {"valid": False, "reason": "HMAC signature mismatch (receipt tampered or wrong key)"}

    if expected_plan_digest is not None:
        clean_expected_digest = expected_plan_digest.strip().lower()
        if not hmac.compare_digest(plan_digest, clean_expected_digest):
            return {"valid": False, "reason": "plan_digest mismatch"}

    if expected_paths is not None:
        exp_norm: list[str] = []
        for item in expected_paths:
            norm = PolicyEngine._normalize_path(item)
            if norm is None:
                return {"valid": False, "reason": f"invalid expected path: {item!r}"}
            exp_norm.append(norm)
        if sorted(set(exp_norm)) != norm_paths:
            return {"valid": False, "reason": "approved paths mismatch"}

    if expected_pre_write_hashes is not None:
        exp_hashes: dict[str, str | None] = {}
        for k, v in expected_pre_write_hashes.items():
            norm_k = PolicyEngine._normalize_path(k)
            if norm_k is None:
                return {"valid": False, "reason": f"invalid expected hash path: {k!r}"}
            exp_hashes[norm_k] = v.strip().lower() if isinstance(v, str) else v
        if dict(raw_hashes) != exp_hashes:
            return {"valid": False, "reason": "pre_write_hashes mismatch"}

    return {
        "valid": True,
        "reason": "ok",
        "plan_digest": plan_digest,
        "approver": approver,
        "approved_at_utc": approved_at,
        "paths": norm_paths,
    }
