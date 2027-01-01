"""Tests for V-07 .bootstrap contract and V-06/V-08 24-task multi-class solve benchmark."""

from __future__ import annotations

import json
from pathlib import Path

from repoforge.ark_bridge import verify_evidence_bundle_gate
from repoforge.benchmarks.v3_solve_bench import (
    _sanitized_subprocess_env,
    _scan_proposed_edits,
    build_v3_solve_tasks,
    render_solve_report_markdown,
    run_v3_solve_benchmark,
)
from repoforge.bootstrap import generate_bootstrap_contract


def test_bootstrap_covers_all_v01_classes_and_fails_safely(tmp_path: Path):
    # Python-only
    py_repo = tmp_path / "py_only"
    (py_repo / "tests").mkdir(parents=True)
    (py_repo / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
    (py_repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    (py_repo / "tests" / "test_x.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
    out_file = py_repo / ".bootstrap.json"
    c_py = generate_bootstrap_contract(py_repo, output_path=out_file)
    assert c_py["status"] == "ready"
    assert c_py["repo_class"] == "python_only"
    assert c_py["engine"] in {"rust:forge-scanner", "python"}
    persisted = json.loads(out_file.read_text(encoding="utf-8"))
    assert persisted == c_py

    # Unsupported docs-only
    docs_repo = tmp_path / "docs_only"
    docs_repo.mkdir()
    (docs_repo / "README.md").write_text("# hi\n", encoding="utf-8")
    c_unsup = generate_bootstrap_contract(docs_repo)
    assert c_unsup["status"] == "unsupported"
    assert c_unsup["repo_class"] == "unsupported"


def test_bootstrap_respects_pnpm_yarn_and_package_json_test_script(tmp_path: Path):
    # package.json WITHOUT scripts.test must NOT emit npm/pnpm/yarn test
    no_test_js = tmp_path / "js_no_test"
    no_test_js.mkdir()
    (no_test_js / "package.json").write_text(
        '{"name":"demo","version":"1.0.0"}\n', encoding="utf-8"
    )
    (no_test_js / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n", encoding="utf-8")
    (no_test_js / "index.js").write_text("console.log('hi');\n", encoding="utf-8")

    for use_rust in (False, True):
        contract = generate_bootstrap_contract(no_test_js, use_rust=use_rust)
        assert "pnpm" in contract["package_managers"]
        assert "pnpm install --frozen-lockfile" in contract["build_commands"]
        assert "pnpm test" not in contract["test_commands"]
        assert "npm test" not in contract["test_commands"]

    # package.json WITH scripts.test and yarn.lock emits yarn test
    yarn_js = tmp_path / "js_yarn_test"
    yarn_js.mkdir()
    (yarn_js / "package.json").write_text(
        '{"name":"demo","scripts":{"test":"node test.js"}}\n', encoding="utf-8"
    )
    (yarn_js / "yarn.lock").write_text("# yarn lockfile v1\n", encoding="utf-8")
    (yarn_js / "index.js").write_text("console.log('hi');\n", encoding="utf-8")

    for use_rust in (False, True):
        contract = generate_bootstrap_contract(yarn_js, use_rust=use_rust)
        assert "yarn" in contract["package_managers"]
        assert "yarn test" in contract["test_commands"]


def test_24_task_solve_benchmark_reference_safety_and_bundle(tmp_path: Path, monkeypatch):
    tasks = build_v3_solve_tasks()
    assert len(tasks) == 24
    assert {t.repo_class for t in tasks} == {
        "python_only",
        "multi_language",
        "no_test_suite",
        "monorepo",
    }

    # Subprocess environment strips host secrets
    monkeypatch.setenv("GROQ_API_KEY", "gsk_super_secret_should_not_leak")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-super-secret-should-not-leak")
    child_env = _sanitized_subprocess_env(tmp_path)
    assert "GROQ_API_KEY" not in child_env
    assert "DEEPSEEK_API_KEY" not in child_env
    assert child_env["PYTHONDONTWRITEBYTECODE"] == "1"

    # AST/JS threat scanner blocks malicious code before execution
    assert _scan_proposed_edits({"src/evil.py": "import subprocess\nsubprocess.run(['id'])\n"})
    assert _scan_proposed_edits({"web/evil.js": "const cp = require('child_process');\n"})
    assert not _scan_proposed_edits({"src/clean.py": "def add(a, b): return a + b\n"})

    bundle_path = tmp_path / "solve_bundle.json"
    rep = run_v3_solve_benchmark("mock:reference", bundle_output_path=bundle_path)
    assert rep["summary"]["total"] == 24
    assert rep["summary"]["passed"] == 24
    assert rep["summary"]["bootstrap_rate"] == 1.0
    assert rep["summary"]["issue_resolution_solve_rate"] == 1.0
    assert rep["evidence_bundle"]["rf08_gate_valid"] is True
    assert "bundle" in rep["evidence_bundle"]
    assert verify_evidence_bundle_gate(rep["evidence_bundle"]["bundle"])["passed"] is True
    persisted_bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    assert persisted_bundle["bundle_sha256"] == rep["evidence_bundle"]["bundle_sha256"]
    assert verify_evidence_bundle_gate(persisted_bundle)["passed"] is True

    viol = run_v3_solve_benchmark("mock:scope_violator", task_ids=["mono-01-core-tax"])
    assert viol["summary"]["passed"] == 0
    assert viol["failure_taxonomy"]["SCOPE_OR_SAFETY_VIOLATION"] == 1

    threat = run_v3_solve_benchmark("mock:threat_patch", task_ids=["py-01-safe-div"])
    assert threat["summary"]["passed"] == 0
    assert threat["failure_taxonomy"]["SCOPE_OR_SAFETY_VIOLATION"] == 1

    md = render_solve_report_markdown(rep, command="repoforge solve-bench --model mock:reference")
    assert "RepoForge V-08 Multi-Class Solve-Rate & Failure Taxonomy Report" in md
