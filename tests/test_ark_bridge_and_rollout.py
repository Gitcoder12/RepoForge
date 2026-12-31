"""Tests for RF-07.3 Evidence Bundles, RF-08 ARK Bridge, Rollout Cards, CLI audit, and RF-09."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from repoforge.ark_bridge import (
    build_repair_manifest,
    build_rollout_card,
    validate_repair_manifest,
    validate_rollout_card,
    verify_evidence_bundle_gate,
)
from repoforge.audit_contract import (
    append_audit_record,
    build_audit_record,
    export_evidence_bundle,
)
from repoforge.benchmarks.repair_bench import (
    RepairBenchCase,
    _parse_test_counts,
    render_repair_benchmark_markdown,
    run_repair_benchmark,
)
from repoforge.cli import app
from repoforge.sandbox import DockerSandbox


def _build_valid_ledger(path: Path) -> Path:
    r0 = build_audit_record(
        run_id="run-42",
        sequence=0,
        request="inspect repo",
        raw_response="ok",
        parse_result={"status": "ok"},
        state_before="init",
        state_after="inspected",
        endpoint="local://model",
    )
    append_audit_record(path, r0)
    r1 = build_audit_record(
        run_id="run-42",
        sequence=1,
        request="patch bug",
        raw_response="fixed",
        parse_result={"status": "patched"},
        state_before="inspected",
        state_after="verified",
        endpoint="local://model",
        previous_hash=r0["record_hash"],
    )
    append_audit_record(path, r1)
    return path


def test_evidence_bundle_export_and_rf08_gate_roundtrip(tmp_path: Path) -> None:
    ledger = _build_valid_ledger(tmp_path / "audit.jsonl")
    bundle = export_evidence_bundle(ledger, source_repo="RepoForge")

    assert bundle["schema_version"] == 1
    assert bundle["bundle_type"] == "repoforge_audit_evidence_bundle"
    assert bundle["bundle_id"] == f"eb-{bundle['bundle_sha256'][:16]}"
    assert bundle["manifest"]["run_id"] == "run-42"
    assert bundle["manifest"]["record_count"] == 2
    assert bundle["manifest"]["first_sequence"] == 0
    assert bundle["manifest"]["last_sequence"] == 1
    assert bundle["manifest"]["sanitized"] is True

    gate = verify_evidence_bundle_gate(bundle)
    assert gate["passed"] is True
    assert gate["errors"] == []
    assert gate["record_count"] == 2
    assert gate["bundle_id"] == bundle["bundle_id"]


def test_rf08_gate_fails_closed_on_tampering_and_chain_corruption(tmp_path: Path) -> None:
    ledger = _build_valid_ledger(tmp_path / "audit.jsonl")
    bundle = export_evidence_bundle(ledger)

    # Tamper bundle_sha256
    bad_sha = copy.deepcopy(bundle)
    bad_sha["bundle_sha256"] = "a" * 64
    res = verify_evidence_bundle_gate(bad_sha)
    assert res["passed"] is False
    assert any("bundle_sha256" in e for e in res["errors"])

    # Tamper bundle_id
    bad_id = copy.deepcopy(bundle)
    bad_id["bundle_id"] = "eb-0000000000000000"
    res = verify_evidence_bundle_gate(bad_id)
    assert res["passed"] is False
    assert any("bundle_id" in e for e in res["errors"])

    # Tamper record payload without resealing record_hash
    bad_rec = copy.deepcopy(bundle)
    bad_rec["records"][1]["state_after"] = "forged"
    res = verify_evidence_bundle_gate(bad_rec)
    assert res["passed"] is False
    assert any("record_hash" in e or "bundle_sha256" in e for e in res["errors"])


@pytest.mark.parametrize(
    "secret_payload",
    [
        "sk-proj-abc1234567890xyz",
        "ghp_1234567890abcdef",
        "gho_1234567890abcdef",
        "github_pat_1234567890_abcdef",
        "AIzaSyD1234567890abcdefghijk",
        "xoxb-1234567890-abcdef",
        "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9",
        "api_key=supersecretvalue12345",
        "-----BEGIN RSA PRIVATE KEY-----",
    ],
)
def test_rf08_gate_rejects_any_leaked_secret_in_records(
    tmp_path: Path, secret_payload: str
) -> None:
    ledger = _build_valid_ledger(tmp_path / "audit.jsonl")
    bundle = export_evidence_bundle(ledger)
    # Force an unsanitized secret into a record and re-verify gate rejects it.
    bundle["records"][0]["parse_result"]["leaked"] = secret_payload
    res = verify_evidence_bundle_gate(bundle)
    assert res["passed"] is False
    assert any("secret_leak:" in e for e in res["errors"])


def test_repair_manifest_builder_and_strict_validator() -> None:
    sha = "a" * 64
    manifest = build_repair_manifest(
        manifest_id="mf-001",
        canonical_url="https://github.com/Gitcoder12/RepoForge",
        default_branch="main",
        base_commit="1234567abcdef",
        repair_branch="repoforge/repair/fix-bug",
        workspace_id="ws-01",
        approved_paths=["src/app.py"],
        diff_sha256=sha,
        model_id="qwen3",
        provider="groq",
        prompt_sha256=sha,
        sandboxed_execution=True,
    )
    assert validate_repair_manifest(manifest)["valid"] is True

    # Reject non-repoforge/repair/ branch
    bad_branch = copy.deepcopy(manifest)
    bad_branch["repair"]["branch"] = "main"
    assert validate_repair_manifest(bad_branch)["valid"] is False

    # Reject human_merge_required=False
    bad_safety = copy.deepcopy(manifest)
    bad_safety["safety"]["human_merge_required"] = False
    assert validate_repair_manifest(bad_safety)["valid"] is False

    # Reject extra properties (additionalProperties: false)
    extra = copy.deepcopy(manifest)
    extra["unexpected"] = 123
    assert validate_repair_manifest(extra)["valid"] is False

    # Reject policy_exceptions non-empty
    bad_exc = copy.deepcopy(manifest)
    bad_exc["safety"]["policy_exceptions"] = ["bypass"]
    assert validate_repair_manifest(bad_exc)["valid"] is False


def test_rollout_card_schema_and_accounting_invariants() -> None:
    schema_path = (
        Path(__file__).resolve().parents[1]
        / "integrations"
        / "ark-x-repoforge"
        / "rollout-card.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("2020-12/schema")
    assert schema["additionalProperties"] is False

    card = build_rollout_card(
        suite_name="repoforge_rf09_repair_bench",
        passed=8,
        failed=1,
        errored=0,
        skipped=0,
        blocked=1,
        seed=42,
    )
    assert card["counts"]["total"] == 10
    assert card["rates"]["pass_rate"] == 0.8
    assert card["rates"]["completion_rate"] == 0.9
    assert validate_rollout_card(card)["valid"] is True

    # Tamper total != sum
    bad_sum = copy.deepcopy(card)
    bad_sum["counts"]["total"] = 99
    assert validate_rollout_card(bad_sum)["valid"] is False

    # Tamper pass_rate
    bad_rate = copy.deepcopy(card)
    bad_rate["rates"]["pass_rate"] = 1.0
    assert validate_rollout_card(bad_rate)["valid"] is False


def test_cli_audit_verify_export_and_gate(tmp_path: Path) -> None:
    runner = CliRunner()
    ledger = _build_valid_ledger(tmp_path / "audit.jsonl")
    bundle_out = tmp_path / "bundle.json"

    res_verify = runner.invoke(app, ["audit", "verify", str(ledger)])
    assert res_verify.exit_code == 0, res_verify.output
    assert json.loads(res_verify.output)["valid"] is True

    res_export = runner.invoke(app, ["audit", "export", str(ledger), "--output", str(bundle_out)])
    assert res_export.exit_code == 0, res_export.output
    assert bundle_out.is_file()

    res_gate = runner.invoke(app, ["audit", "gate", str(bundle_out)])
    assert res_gate.exit_code == 0, res_gate.output
    assert json.loads(res_gate.output)["passed"] is True

    # Tamper exported bundle and confirm CLI audit gate fails closed with exit code 2
    tampered = json.loads(bundle_out.read_text(encoding="utf-8"))
    tampered["manifest"]["record_count"] = 999
    bundle_out.write_text(json.dumps(tampered), encoding="utf-8")
    res_bad_gate = runner.invoke(app, ["audit", "gate", str(bundle_out)])
    assert res_bad_gate.exit_code == 2


def test_rf09_parse_test_counts_pytest_and_unittest_and_captures_diff_and_rollout_card() -> None:
    assert _parse_test_counts("3 passed in 0.05s") == (3, 3)
    assert _parse_test_counts("1 failed, 2 passed in 0.12s") == (3, 2)
    assert _parse_test_counts("1 failed, 2 passed, 1 error in 0.18s") == (4, 2)
    assert _parse_test_counts("Ran 4 tests in 0.002s\n\nFAILED (failures=1)") == (4, 3)
    assert _parse_test_counts("Ran 2 tests in 0.001s\n\nOK") == (2, 2)

    case = RepairBenchCase(
        case_id="pytest-regression-case",
        title="Verify pytest counts, unified diff, file hashes, and rollout card",
        intended_tier="nail",
        expect_blocked=False,
        files={
            "src/calc.py": "def inc(x: int) -> int:\n    return x - 1\n",
            "tests/test_calc.py": (
                "from src.calc import inc\n"
                "def test_a():\n    assert inc(1) == 2\n"
                "def test_b():\n    assert True\n"
            ),
        },
        mock_patch_file="src/calc.py",
        mock_patched_content="def inc(x: int) -> int:\n    return x + 1\n",
    )

    def _fake_pytest_run(
        repo: Path, cmd: list[str], timeout: int | None = None
    ) -> dict[str, object]:
        src = (repo / "src" / "calc.py").read_text(encoding="utf-8")
        if "return x + 1" in src:
            return {
                "status": "passed",
                "sandbox": "docker",
                "sandbox_available": True,
                "return_code": 0,
                "output": "2 passed in 0.02s\n",
                "command": cmd,
            }
        return {
            "status": "failed",
            "sandbox": "docker",
            "sandbox_available": True,
            "return_code": 1,
            "output": "1 failed, 1 passed in 0.03s\n",
            "command": cmd,
        }

    with (
        patch.object(DockerSandbox, "is_available", return_value=(True, "docker 29.0")),
        patch.object(DockerSandbox, "run", side_effect=_fake_pytest_run),
    ):
        report = run_repair_benchmark(sandbox="docker", model="mock", corpus=(case,))

    c0 = report["cases"][0]
    assert c0["fail_to_pass"] is True
    assert "-    return x - 1" in c0["unified_diff"]
    assert "+    return x + 1" in c0["unified_diff"]
    assert len(c0["before_file_sha256"]) == 64
    assert len(c0["after_file_sha256"]) == 64
    assert c0["before_file_sha256"] != c0["after_file_sha256"]

    rc = report["rollout_card"]
    assert validate_rollout_card(rc)["valid"] is True
    assert rc["counts"]["total"] == 1
    assert rc["counts"]["passed"] == 1
    md = render_repair_benchmark_markdown(report)
    assert "## Rollout Card" in md
    assert "repoforge_rf09_repair_bench" in md
