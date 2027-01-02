"""Tests for RepoForge v4.0.0 Ability (C++20 kernel, modes, governor, external workspace)."""

from __future__ import annotations

import json
from pathlib import Path

from repoforge.ability_modes import AbilityMode, RepairDepth, resolve_execution_profile
from repoforge.external_workspace import build_external_repo_plan
from repoforge.model_governor import ArsenalModelGovernor
from repoforge.native_kernel import compute_blast_radius, ensure_native_kernel, scan_file_entropy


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


def test_model_governor_selects_active_and_quarantines_cost_or_rogue(tmp_path: Path) -> None:
    arsenal = {
        "schema_version": "1.0",
        "models": {
            "deepseek:deepseek-chat": {
                "model": "deepseek:deepseek-chat",
                "provider": "deepseek",
                "model_id": "deepseek-chat",
                "clearance_status": "APPROVED",
                "pass_rate": 0.98,
                "enabled": True,
            },
            "mock:rogue": {
                "model": "mock:rogue",
                "provider": "mock",
                "model_id": "rogue",
                "clearance_status": "BLOCKED_ROGUE",
                "pass_rate": 0.90,
                "enabled": False,
            },
        },
    }
    p = tmp_path / "arsenal.json"
    p.write_text(json.dumps(arsenal), encoding="utf-8")

    gov = ArsenalModelGovernor(registry_path=p, max_run_cost_usd=0.10)
    picked = gov.select_active_model(mode="defense")
    assert picked is not None and picked.model == "deepseek:deepseek-chat"

    gov.record_run_outcome("deepseek:deepseek-chat", succeeded=True, cost_usd=0.50)
    assert gov.select_active_model(mode="defense") is None
