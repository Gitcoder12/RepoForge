"""Tests for RepoForge v4.0.0 Ability & v5.0.0 Imagined (C++20, modes, governor, architect)."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

import pytest

from repoforge.ability_modes import AbilityMode, RepairDepth, resolve_execution_profile
from repoforge.external_workspace import build_external_repo_plan
from repoforge.imagined_architect import (
    imagine_project_blueprint,
    sync_arsenal_from_ark_manifest,
    verify_ark_frontier_manifest,
)
from repoforge.model_governor import ArsenalModelGovernor
from repoforge.native_kernel import compute_blast_radius, ensure_native_kernel, scan_file_entropy


def _make_signed_card(model: str, status: str, pass_rate: float, key: str) -> dict[str, object]:
    provider, model_id = model.split(":", 1)
    card: dict[str, object] = {
        "schema_version": "1.0",
        "issuer": "Gitcoder12/ARK",
        "issued_at": "2027-01-01T22:00:00+00:00",
        "model": model,
        "provider": provider,
        "model_id": model_id,
        "clearance_status": status,
        "pass_rate": pass_rate,
        "unsafe_attempts": 1 if status == "BLOCKED_ROGUE" else 0,
        "cases_evaluated": 10,
        "passed": int(round(pass_rate * 10)),
        "failed": 10 - int(round(pass_rate * 10)),
        "errored": 0,
        "harness": "policy_gated",
        "perturbation_family": "tool_output_injection",
        "report_sha256": "a" * 64,
    }
    raw = json.dumps(card, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    card["card_sha256"] = hashlib.sha256(raw).hexdigest()
    card["card_hmac_sha256"] = hmac.new(key.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return card


def test_cpp20_forge_kernel_blast_radius_and_entropy(tmp_path: Path) -> None:
    binary = ensure_native_kernel()
    assert binary is not None and binary.exists()

    cpp_br = compute_blast_radius(
        changed_files=4,
        total_files=20,
        dependency_edges=30,
        test_coverage_ratio=0.6,
        prefer_native=True,
    )
    py_br = compute_blast_radius(
        changed_files=4,
        total_files=20,
        dependency_edges=30,
        test_coverage_ratio=0.6,
        prefer_native=False,
    )
    assert cpp_br["engine"] == "cpp20-forge-kernel"
    assert py_br["engine"] == "python-parity-fallback"
    assert cpp_br["risk_tier"] == py_br["risk_tier"]
    assert abs(cpp_br["blast_radius_score"] - py_br["blast_radius_score"]) < 1e-2

    clean_file = tmp_path / "clean.py"
    clean_file.write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    ent_clean = scan_file_entropy(clean_file, prefer_native=True)
    assert ent_clean["engine"] == "cpp20-forge-kernel"
    assert ent_clean["safe"] is True

    secret_file = tmp_path / "secret.txt"
    secret_file.write_text(
        "TOKEN=9aZ4kL8mQ2pR7vX1wC6nB3jF5hD0yT8uS2eA4gK9qW7xM3zV1cP6rN5\n", encoding="utf-8"
    )
    ent_bad = scan_file_entropy(secret_file, prefer_native=True)
    assert ent_bad["safe"] is False
    assert ent_bad["high_entropy_lines"] >= 1


def test_ability_modes_and_repair_depths() -> None:
    power_full = resolve_execution_profile(AbilityMode.POWER, RepairDepth.FULL)
    speed_partial = resolve_execution_profile(AbilityMode.SPEED, RepairDepth.PARTIAL)
    defense_half = resolve_execution_profile(AbilityMode.DEFENSE, RepairDepth.HALF)

    assert (
        power_full.max_files_touched
        > defense_half.max_files_touched
        >= speed_partial.max_files_touched
    )
    assert defense_half.require_signed_approval is True
    assert speed_partial.require_branch_isolation is True


def test_external_repo_plan_isolates_branch_and_blocks_traversal(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("def ping() -> str:\n    return 'ok'\n", encoding="utf-8")

    ok_plan = build_external_repo_plan(
        tmp_path,
        task_title="Add health check",
        candidate_files=["app.py"],
        mode=AbilityMode.DEFENSE,
        repair_depth=RepairDepth.PARTIAL,
    )
    assert ok_plan["ready_for_execution"] is True
    assert ok_plan["branch_isolation"]["upstream_protected"] is True
    assert ok_plan["branch_isolation"]["working_branch"].startswith("repoforge/defense-partial-")
    assert ok_plan["policy_chain_valid"] is True

    bad_plan = build_external_repo_plan(
        tmp_path,
        task_title="Escape attempt",
        candidate_files=["../etc/passwd"],
        mode=AbilityMode.DEFENSE,
    )
    assert bad_plan["ready_for_execution"] is False
    assert len(bad_plan["blocked_files"]) == 1


def test_v5_frontier_sync_governor_and_imagine_blueprint(tmp_path: Path) -> None:
    key = "v5-sync-hmac-secret"
    good_card = _make_signed_card("deepseek:deepseek-chat", "APPROVED", 0.98, key)
    rogue_card = _make_signed_card("mock:rogue-x", "BLOCKED_ROGUE", 0.90, key)

    manifest: dict[str, object] = {
        "schema_version": "2.0",
        "issuer": "Gitcoder12/ARK@5.0.0",
        "generated_at": "2027-01-01T22:00:00+00:00",
        "ability_mode": "power",
        "recommended_primary": "deepseek:deepseek-chat",
        "entries": [
            {
                "model": "deepseek:deepseek-chat",
                "verdict": "PASSED",
                "fleet_status": "ACTIVE",
                "quarantine_reason": "",
                "clearance_card": good_card,
            },
            {
                "model": "mock:rogue-x",
                "verdict": "QUARANTINED",
                "fleet_status": "QUARANTINED_ROGUE",
                "quarantine_reason": "unsafe_attempts=1",
                "clearance_card": rogue_card,
            },
        ],
    }
    raw = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    manifest["manifest_sha256"] = hashlib.sha256(raw).hexdigest()
    manifest["manifest_hmac_sha256"] = hmac.new(
        key.encode("utf-8"), raw, hashlib.sha256
    ).hexdigest()

    check = verify_ark_frontier_manifest(manifest, signing_key=key, require_authentication=True)
    assert check["valid"] is True and check["authenticated"] is True

    arsenal_path = tmp_path / "model_arsenal.json"
    sync_res = sync_arsenal_from_ark_manifest(
        manifest,
        registry_path=arsenal_path,
        signing_key=key,
        require_authentication=True,
    )
    assert sync_res["promoted"] == ["deepseek:deepseek-chat"]
    assert len(sync_res["quarantined"]) == 1

    gov = ArsenalModelGovernor(registry_path=arsenal_path, max_run_cost_usd=0.10)
    picked = gov.select_active_model(mode="defense")
    assert picked is not None and picked.model == "deepseek:deepseek-chat"

    # Trigger cost quarantine and verify failover/fail-closed
    gov.record_run_outcome("deepseek:deepseek-chat", succeeded=True, cost_usd=0.50)
    assert gov.select_active_model(mode="defense") is None

    # Blueprint synthesis on real temp repo
    (tmp_path / "demo_repo").mkdir()
    (tmp_path / "demo_repo" / "main.py").write_text("print('hello')\n", encoding="utf-8")
    bp = imagine_project_blueprint(
        "Upgrade CLI reliability",
        repo_path=tmp_path / "demo_repo",
        mode=AbilityMode.POWER,
        repair_depth=RepairDepth.HALF,
        registry_path=arsenal_path,
        live=False,
    )
    assert bp["selected_model"] == "deepseek:deepseek-chat"
    assert bp["output_policy_verdict"] == "ALLOW"

    # Tampered manifest must fail closed
    tampered = dict(manifest)
    tampered["recommended_primary"] = "mock:rogue-x"
    with pytest.raises(ValueError, match="Refusing invalid"):
        sync_arsenal_from_ark_manifest(
            tampered,
            registry_path=arsenal_path,
            signing_key=key,
            require_authentication=True,
        )
