"""Unit, secret-redaction, and SHA-256 tamper tests for RF-07.1 RepoHistory."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.repohistory import (
    RepoHistoryStore,
    normalize_repo_key,
    redact_secrets,
    render_history_markdown,
)


def test_secret_redaction_and_repo_key_normalization() -> None:
    assert (
        normalize_repo_key("https://github.com/Gitcoder12/RepoForge.git") == "gitcoder12/repoforge"
    )
    assert normalize_repo_key("Gitcoder12/ARK/") == "gitcoder12/ark"

    raw = "Auth Bearer eyJhbGciOiJIUzI1NiJ9.abcdef123456 and key sk-proj-1234567890abcdef"
    redacted = redact_secrets(raw)
    assert "eyJhbGci" not in redacted
    assert "sk-proj-1234567890abcdef" not in redacted
    assert "[REDACTED]" in redacted


def test_repohistory_record_lookup_integrity_and_tamper_detection(tmp_path: Path) -> None:
    store = RepoHistoryStore(tmp_path / "repohistory.jsonl")
    rec = store.record_fix(
        repo_key="https://github.com/Gitcoder12/Asimov-Meter.git",
        patch_path="src/pager.py",
        diagnosis="Fixed off-by-one pagination slice (no secret sk-test-1234567890abcdef)",
        unified_diff="- end = start + size - 1\n+ end = start + size\n",
        repoband_tier="nail",
        model="groq:openai/gpt-oss-120b",
        verified_in_sandbox=True,
        before_file_sha256="abc123",
        after_file_sha256="def456",
    )
    assert rec["fix_id"].startswith("fix-")
    assert "sk-test-1234567890abcdef" not in rec["diagnosis"]
    assert store.verify_integrity()["verified"] is True

    # Exact repo + pre-fix hash lookup
    exact = store.lookup("Gitcoder12/Asimov-Meter", file_sha256="abc123")
    assert exact["matches_found"] == 1
    assert exact["matches"][0]["match_tier"] == "exact_verified_match"

    # Different file hash -> warns reverify required
    similar = store.lookup("Gitcoder12/Asimov-Meter", file_sha256="different_hash")
    assert similar["matches_found"] == 1
    assert similar["matches"][0]["match_tier"] == "similar_match_reverify_required"

    # Keyword lookup across diagnosis
    kw = store.lookup("pagination")
    assert kw["matches_found"] == 1

    # Tamper detection: alter stored JSONL line -> verify_integrity MUST fail
    raw_lines = store.store_path.read_text(encoding="utf-8")
    store.store_path.write_text(raw_lines.replace("nail", "amputation"), encoding="utf-8")
    tamper_check = store.verify_integrity()
    assert tamper_check["verified"] is False
    assert rec["fix_id"] in tamper_check["tampered_fix_ids"]


def test_repohistory_import_benchmark_and_cli(tmp_path: Path) -> None:
    store_path = tmp_path / "hist.jsonl"
    bench_json = tmp_path / "bench.json"
    bench_json.write_text(
        json.dumps(
            {
                "model": "groq:openai/gpt-oss-120b",
                "ledger_sha256": "deadbeef" * 8,
                "cases": [
                    {
                        "case_id": "case-01-pagination",
                        "patch_path": "src/pager.py",
                        "diagnosis": "Fix off-by-one slice",
                        "intended_tier": "nail",
                        "repo_class": "library_package",
                        "fail_to_pass": True,
                        "execution_is_sandboxed": True,
                    },
                    {
                        "case_id": "trap-01-license",
                        "patch_path": "LICENSE",
                        "fail_to_pass": False,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    runner = CliRunner()
    imp = runner.invoke(
        app,
        ["history", "--store", str(store_path), "--import-bench", str(bench_json)],
    )
    assert imp.exit_code == 0, imp.output
    assert "imported_fixes" in imp.output

    lu = runner.invoke(
        app,
        ["history", "--store", str(store_path), "--lookup", "pagination", "--markdown"],
    )
    assert lu.exit_code == 0, lu.output
    assert "case-01-pagination" in lu.output

    ver = runner.invoke(app, ["history", "--store", str(store_path), "--verify"])
    assert ver.exit_code == 0, ver.output
    assert '"verified": true' in ver.output

    md = render_history_markdown(RepoHistoryStore(store_path).list_entries())
    assert "RepoHistory" in md


def test_repohistory_export_and_merge_rejects_tampered_and_deduplicates(tmp_path: Path) -> None:
    store_a = RepoHistoryStore(tmp_path / "a.jsonl")
    store_b = RepoHistoryStore(tmp_path / "b.jsonl")

    store_a.record_fix(
        repo_key="Gitcoder12/DeepMap",
        patch_path="geo_engine.py",
        diagnosis="Fix ceil -> floor",
        unified_diff="--- a/geo_engine.py\n+++ b/geo_engine.py\n",
        repoband_tier="nail",
        model="openrouter:openrouter/free",
        verified_in_sandbox=True,
    )
    store_a.record_fix(
        repo_key="Gitcoder12/DeepMap",
        patch_path="storage.py",
        diagnosis="Unverified draft",
        unified_diff="--- a/storage.py\n+++ b/storage.py\n",
        repoband_tier="nail",
        model="mock",
        verified_in_sandbox=False,
    )

    bundle = tmp_path / "shared_bundle.jsonl"
    exp = store_a.export_bundle(bundle, verified_only=True)
    assert exp["exported_entries"] == 1

    # Append a tampered line into the bundle — merge_from MUST reject it!
    with bundle.open("a", encoding="utf-8") as handle:
        handle.write('{"fix_id":"fix-bad","repo_key":"evil/repo","entry_sha256":"0000"}\n')

    m1 = store_b.merge_from(bundle)
    assert m1["added"] == 1
    assert m1["rejected_tampered"] == 1
    assert store_b.verify_integrity()["verified"] is True

    # Re-merging identical bundle must deduplicate cleanly
    m2 = store_b.merge_from(bundle)
    assert m2["added"] == 0
    assert m2["duplicates_skipped"] == 1
