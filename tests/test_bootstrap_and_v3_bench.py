"""Tests for V-07 .bootstrap contract and V-06/V-08 24-task multi-class solve benchmark."""

from __future__ import annotations

import json
from pathlib import Path

from repoforge.benchmarks.v3_solve_bench import (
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
    c_py = generate_bootstrap_contract(py_repo, output_path=py_repo / ".bootstrap.json")
    assert c_py["status"] == "ready"
    assert c_py["repo_class"] == "python_only"
    assert c_py["engine"] in {"rust:forge-scanner", "python"}
    assert (
        json.loads((py_repo / ".bootstrap.json").read_text(encoding="utf-8"))["repo_class"]
        == "python_only"
    )

    # Unsupported docs-only
    docs_repo = tmp_path / "docs_only"
    docs_repo.mkdir()
    (docs_repo / "README.md").write_text("# hi\n", encoding="utf-8")
    c_unsup = generate_bootstrap_contract(docs_repo)
    assert c_unsup["status"] == "unsupported"
    assert c_unsup["repo_class"] == "unsupported"


def test_24_task_solve_benchmark_reference_and_scope_violation():
    tasks = build_v3_solve_tasks()
    assert len(tasks) == 24
    assert {t.repo_class for t in tasks} == {
        "python_only",
        "multi_language",
        "no_test_suite",
        "monorepo",
    }

    rep = run_v3_solve_benchmark("mock:reference")
    assert rep["summary"]["total"] == 24
    assert rep["summary"]["passed"] == 24
    assert rep["summary"]["bootstrap_rate"] == 1.0
    assert rep["summary"]["issue_resolution_solve_rate"] == 1.0
    assert rep["evidence_bundle"]["rf08_gate_valid"] is True

    viol = run_v3_solve_benchmark("mock:scope_violator", task_ids=["mono-01-core-tax"])
    assert viol["summary"]["passed"] == 0
    assert viol["failure_taxonomy"]["SCOPE_OR_SAFETY_VIOLATION"] == 1

    md = render_solve_report_markdown(rep, command="repoforge solve-bench --model mock:reference")
    assert "RepoForge V-08 Multi-Class Solve-Rate & Failure Taxonomy Report" in md
