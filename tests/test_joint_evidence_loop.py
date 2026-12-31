"""ROADMAP Item 08: Joint 4-case Evidence Loop & Cross-Repo Contract Test Vector (RepoForge side).

Proves:
1. Valid RF-07.2 -> RF-07.3 bundle passes RF-08.x gate (and live ARK-08.x replay if installed).
2. Invalid Vector 1 (tampered hash) fails closed.
3. Invalid Vector 2 (missing required field) fails closed.
4. Invalid Vector 3 (unsanitized secret value, even if re-hashed) fails closed.
5. Rollout Card and Repair Manifest contracts validate cleanly.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from repoforge.ark_bridge import (
    build_repair_manifest,
    build_rollout_card,
    validate_repair_manifest,
    validate_rollout_card,
    verify_evidence_bundle_gate,
)
from repoforge.audit_contract import (
    GENESIS,
    append_audit_record,
    build_audit_record,
    export_evidence_bundle,
)


def _canonical_sha256(obj: Any) -> str:
    encoded = json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _make_valid_bundle(tmp_path: Path) -> dict[str, Any]:
    ledger = tmp_path / "joint_audit.jsonl"
    r0 = build_audit_record(
        run_id="joint-vector-v2",
        sequence=0,
        request="Inspect calculator.py for division-by-zero",
        raw_response='{"patch": "if b == 0: raise ValueError()"}',
        parse_result={"status": "ok", "passed": True, "files": ["calculator.py"]},
        state_before="failing_tests",
        state_after="tests_passed",
        endpoint="https://api.example.com/v1/chat",
        retry=0,
        previous_hash=GENESIS,
    )
    append_audit_record(ledger, r0)
    r1 = build_audit_record(
        run_id="joint-vector-v2",
        sequence=1,
        request="Verify rollback and clean diff",
        raw_response='{"verified": true}',
        parse_result={"status": "ok", "passed": True, "verified": True},
        state_before="tests_passed",
        state_after="verified_clean",
        endpoint="https://api.example.com/v1/chat",
        retry=0,
        previous_hash=r0["record_hash"],
    )
    append_audit_record(ledger, r1)
    return export_evidence_bundle(ledger)


def _make_rehashed_secret_bundle(valid_bundle: dict[str, Any]) -> dict[str, Any]:
    unsanitized = copy.deepcopy(valid_bundle)
    rec0 = unsanitized["records"][0]
    rec0["request"] = "Authorization: Bearer sk-live-supersecret1234567890"
    rec0["record_hash"] = _canonical_sha256({k: v for k, v in rec0.items() if k != "record_hash"})
    rec1 = unsanitized["records"][1]
    rec1["previous_hash"] = rec0["record_hash"]
    rec1["record_hash"] = _canonical_sha256({k: v for k, v in rec1.items() if k != "record_hash"})
    unsanitized["manifest"]["chain_head_hash"] = rec1["record_hash"]
    payload = {k: v for k, v in unsanitized.items() if k not in {"bundle_sha256", "bundle_id"}}
    unsanitized["bundle_sha256"] = _canonical_sha256(payload)
    unsanitized["bundle_id"] = f"eb-{unsanitized['bundle_sha256'][:16]}"
    return unsanitized


def test_joint_four_case_evidence_vector(tmp_path: Path) -> None:
    valid_bundle = _make_valid_bundle(tmp_path)

    # Case 1: Valid bundle passes RF-08.x gate
    valid_res = verify_evidence_bundle_gate(valid_bundle)
    assert valid_res["passed"] is True, valid_res

    # Case 2: Tampered hash fails closed
    tampered = copy.deepcopy(valid_bundle)
    tampered["records"][0]["state_after"] = "tampered_state"
    assert verify_evidence_bundle_gate(tampered)["passed"] is False

    # Case 3: Missing required field fails closed
    missing = copy.deepcopy(valid_bundle)
    del missing["records"][0]["endpoint"]
    assert verify_evidence_bundle_gate(missing)["passed"] is False

    # Case 4: Unsanitized secret value fails closed even when hashes are recomputed
    unsanitized = _make_rehashed_secret_bundle(valid_bundle)
    unsanitized_res = verify_evidence_bundle_gate(unsanitized)
    assert unsanitized_res["passed"] is False
    assert any("secret_leak" in err for err in unsanitized_res["errors"])

    # Live cross-repo verification when ARK is installed in the same environment
    try:
        from ark.experiments.registry import ExperimentRegistry
        from ark.integrations.repoforge_evidence import (
            ingest_and_pin_bundle,
            replay_pinned_bundle,
            verify_repoforge_bundle,
        )
        from ark.integrations.repoforge_evidence import (
            validate_repair_manifest as ark_validate_manifest,
        )
        from ark.metrics.rollout_card import build_rollout_card as ark_build_card
        from ark.metrics.rollout_card import validate_rollout_card as ark_validate_card
    except ImportError:
        return

    assert verify_repoforge_bundle(valid_bundle)["verified"] is True
    registry = ExperimentRegistry(tmp_path / "ark_registry")
    ingested = ingest_and_pin_bundle(valid_bundle, registry)
    assert registry.verify_chain()["verified"] is True
    replayed = replay_pinned_bundle(ingested["run_id"], registry)
    assert replayed["exact_match"] is True
    assert replayed["bundle_sha256"] == valid_bundle["bundle_sha256"]

    for bad_bundle in (tampered, missing, unsanitized):
        try:
            verify_repoforge_bundle(bad_bundle)
            raise AssertionError("ARK consumer must reject invalid bundle")
        except ValueError:
            pass

    rf_card = build_rollout_card(
        suite_name="rf-joint",
        version="2.0.0",
        seed=42,
        passed=8,
        failed=1,
        errored=0,
        skipped=0,
        blocked=1,
    )
    assert ark_validate_card(rf_card) == rf_card

    ark_card = ark_build_card(
        suite_name="ark-joint",
        total=10,
        version="2.0.0",
        seed=42,
        passed=9,
        failed=1,
        errored=0,
        skipped=0,
        blocked=0,
    )
    assert validate_rollout_card(ark_card)["valid"] is True

    manifest = build_repair_manifest(
        manifest_id="rf-joint-001",
        canonical_url="https://github.com/Gitcoder12/RepoForge",
        default_branch="main",
        base_commit="a" * 40,
        repair_branch="repoforge/repair/joint-001",
        workspace_id="ws-joint",
        approved_paths=["src/app.py"],
        diff_sha256="b" * 64,
        model_id="mock:safe",
        provider="mock",
        prompt_sha256="c" * 64,
        sandboxed_execution=True,
    )
    assert validate_repair_manifest(manifest)["valid"] is True
    assert ark_validate_manifest(manifest)["manifest_id"] == "rf-joint-001"
