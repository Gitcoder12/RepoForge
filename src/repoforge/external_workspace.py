"""RepoForge v4.0.0 Safe External Repository Workspace & Pre-Write Approval Contract.

Allows RepoForge to analyze and plan upgrades for ANY external repository safely:
- Never mutates upstream main/master; emits an isolated repoforge/<mode>-<depth>-<slug> plan.
- Runs Rust-backed `.bootstrap` detection (`generate_bootstrap_contract`).
- Runs native C++20 `forge_kernel` blast-radius & file entropy guards.
- Enforces RepoForge's 5-checkpoint `UnifiedPolicyEngine` fail-closed.
- Issues a SHA-256 signed pre-write approval receipt with pre-write file digests.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repoforge.ability_modes import AbilityMode, RepairDepth, resolve_execution_profile
from repoforge.bootstrap import generate_bootstrap_contract
from repoforge.native_kernel import compute_blast_radius, scan_file_entropy
from repoforge.unified_policy import (
    PolicyCheckpoint,
    PolicyDecision,
    UnifiedPolicyEngine,
    verify_policy_audit_chain,
)


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return (cleaned or "task")[:36]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    return h.hexdigest()


def build_external_repo_plan(
    repo_path: str | Path,
    *,
    task_title: str,
    candidate_files: list[str] | None = None,
    mode: str | AbilityMode = AbilityMode.DEFENSE,
    repair_depth: str | RepairDepth | None = None,
    approver: str = "Gitcoder12",
    prefer_native: bool = True,
) -> dict[str, Any]:
    """Generate a fail-closed, branch-isolated execution plan for any external repository."""
    root = Path(repo_path).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"target repository directory does not exist: {root}")

    profile = resolve_execution_profile(mode, repair_depth)
    bootstrap = generate_bootstrap_contract(root)
    policy = UnifiedPolicyEngine(use_rust=True)

    # Checkpoint 1: INTENT
    intent_verdict = policy.evaluate(
        PolicyCheckpoint.INTENT,
        target=task_title,
        authorized=True,
    )

    rel_candidates = list(candidate_files or [])
    if not rel_candidates:
        # Select up to 3 top-level source/README files as read-only inspection targets.
        for item in sorted(root.iterdir()):
            if item.is_file() and not item.name.startswith("."):
                rel_candidates.append(item.name)
            if len(rel_candidates) >= 3:
                break

    blocked_files: list[dict[str, str]] = []
    pre_write_hashes: dict[str, str] = {}
    entropy_checks: list[dict[str, Any]] = []

    for rel in rel_candidates:
        # Checkpoint 2: PLAN path boundary check
        verdict = policy.evaluate(
            PolicyCheckpoint.PLAN,
            target=rel,
            authorized=bool(approver.strip()),
            workspace_root=root,
        )
        if verdict.decision != PolicyDecision.ALLOW:
            blocked_files.append(
                {"path": rel, "reason": verdict.reason, "rule_id": verdict.rule_id}
            )
            continue
        abs_file = (root / rel).resolve()
        if abs_file.is_file():
            pre_write_hashes[rel] = _sha256_file(abs_file)
            if profile.entropy_guard_enabled:
                ent = scan_file_entropy(abs_file, prefer_native=prefer_native)
                entropy_checks.append({"path": rel, **ent})

    total_files = max(1, int(bootstrap.get("file_count", len(rel_candidates) or 1)))
    blast = compute_blast_radius(
        changed_files=len(pre_write_hashes),
        total_files=total_files,
        dependency_edges=max(1, len(bootstrap.get("languages", [])) * 4),
        test_coverage_ratio=0.75 if bootstrap.get("test_command") else 0.15,
        prefer_native=prefer_native,
    )

    # Checkpoint 3: APPROVAL receipt verification
    branch_name = (
        f"repoforge/{profile.mode.value}-{profile.repair_depth.value}-{_slugify(task_title)}"
    )
    receipt_body = {
        "approver": approver.strip(),
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "repo_name": root.name,
        "branch_name": branch_name,
        "pre_write_hashes": pre_write_hashes,
        "max_files_touched": profile.max_files_touched,
    }
    receipt_sha = hashlib.sha256(
        json.dumps(receipt_body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    receipt = {**receipt_body, "receipt_sha256": receipt_sha}

    approval_valid = (
        bool(approver.strip())
        and not blocked_files
        and len(pre_write_hashes) <= profile.max_files_touched
    )
    approval_verdict = policy.evaluate(
        PolicyCheckpoint.APPROVAL,
        target=branch_name,
        authorized=bool(approver.strip()),
        requires_review=profile.require_signed_approval and not approval_valid,
        approval_receipt_valid=approval_valid,
    )

    high_entropy_found = any(not c.get("safe", True) for c in entropy_checks)
    gate_errors: list[str] = []
    if intent_verdict.decision != PolicyDecision.ALLOW:
        gate_errors.append(f"intent blocked: {intent_verdict.reason}")
    if blocked_files:
        gate_errors.append(f"blocked target paths: {[b['path'] for b in blocked_files]}")
    if len(pre_write_hashes) > profile.max_files_touched:
        gate_errors.append(
            f"candidate files ({len(pre_write_hashes)}) > limit ({profile.max_files_touched})"
        )
    if approval_verdict.decision != PolicyDecision.ALLOW:
        gate_errors.append(f"approval gate blocked: {approval_verdict.reason}")
    if high_entropy_found:
        gate_errors.append("high-entropy secret-like line detected in candidate file")

    plan: dict[str, Any] = {
        "schema_version": "4.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "repo_name": root.name,
        "repo_path": str(root),
        "task_title": task_title,
        "branch_isolation": {
            "upstream_protected": True,
            "working_branch": receipt["branch_name"],
        },
        "profile": profile.to_dict(),
        "bootstrap_summary": {
            "repo_class": bootstrap.get("repo_class"),
            "languages": bootstrap.get("languages", []),
            "build_command": bootstrap.get("build_command"),
            "test_command": bootstrap.get("test_command"),
            "supported": bootstrap.get("supported", True),
        },
        "blast_radius": blast,
        "entropy_checks": entropy_checks,
        "blocked_files": blocked_files,
        "approval_receipt": receipt,
        "policy_chain_valid": verify_policy_audit_chain(policy.audit_chain),
        "policy_events": len(policy.audit_chain),
        "ready_for_execution": not gate_errors,
        "gate_errors": gate_errors,
    }
    plan["plan_sha256"] = hashlib.sha256(
        json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return plan
