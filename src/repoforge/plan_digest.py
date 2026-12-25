"""Cryptographic plan-digest binding and immutable checkpoint manifests (RF-2).

Binds human approval to an exact immutable SHA-256 digest of the proposed actions,
base Git SHA, and pre-write file hashes so stale or tampered plans fail closed
before any filesystem write occurs.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MANIFEST_SCHEMA_VERSION = "1.0"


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


def compute_plan_digest(
    *,
    base_git_sha: str,
    actions: list[dict[str, Any]],
    before_hashes: dict[str, str | None],
) -> str:
    """Compute a deterministic SHA-256 digest for an immutable edit plan."""
    canonical = json.dumps(
        {
            "schema_version": MANIFEST_SCHEMA_VERSION,
            "base_git_sha": base_git_sha,
            "actions": actions,
            "before_hashes": {k: before_hashes[k] for k in sorted(before_hashes)},
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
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
    """Verify plan digest, base commit SHA, and pre-write file hashes (fail closed)."""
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
    for rel_path, expected_hash in sorted(expected_before_hashes.items()):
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
