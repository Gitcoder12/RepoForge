"""Tests for multi-language RepoKnowledgeGraph, impact analyzer, and localization benchmark."""

from __future__ import annotations

import json
import time
from pathlib import Path

from typer.testing import CliRunner

from repoforge.benchmarks.localization import run_localization_benchmark
from repoforge.cli import app
from repoforge.graph import RepoKnowledgeGraph
from repoforge.repobox import RepoBox


def test_knowledge_graph_multilang_cycles_syntax_errors_and_impact(tmp_path: Path) -> None:
    repo = tmp_path / "polyglot"
    (repo / "src").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)

    # Python files with cyclic imports + syntax error file
    (repo / "src" / "alpha.py").write_text(
        "from beta import helper_beta\n\ndef compute_alpha():\n    return helper_beta()\n",
        encoding="utf-8",
    )
    (repo / "src" / "beta.py").write_text(
        "from alpha import compute_alpha\n\ndef helper_beta():\n    return compute_alpha()\n",
        encoding="utf-8",
    )
    (repo / "src" / "broken.py").write_text("def oops(:\n    pass\n", encoding="utf-8")
    (repo / "tests" / "test_alpha.py").write_text(
        "from alpha import compute_alpha\n\ndef test_a():\n    assert compute_alpha is not None\n",
        encoding="utf-8",
    )

    # TypeScript + JS files
    (repo / "src" / "math.ts").write_text(
        "export function addNums(a: number, b: number) { return a + b; }\n",
        encoding="utf-8",
    )
    (repo / "src" / "client.ts").write_text(
        "import { addNums } from './math';\n"
        "export function runClient() { return addNums(1, 2); }\n",
        encoding="utf-8",
    )
    (repo / "tests" / "math.test.ts").write_text(
        "import { addNums } from '../src/math';\naddNums(2, 3);\n",
        encoding="utf-8",
    )

    # Rust files
    (repo / "src" / "engine.rs").write_text(
        "pub fn run_engine() -> i32 { 42 }\n",
        encoding="utf-8",
    )
    (repo / "src" / "main.rs").write_text(
        "mod engine;\nfn main() { engine::run_engine(); }\n",
        encoding="utf-8",
    )

    cache = tmp_path / "graph_cache.json"
    kg = RepoKnowledgeGraph(repo, cache_path=cache)
    graph = kg.build()

    summary = graph["summary"]
    assert summary["total_files"] == 9
    assert summary["parse_errors"] == 1
    assert summary["languages"]["python"] == 4
    assert summary["languages"]["typescript"] == 3
    assert summary["languages"]["rust"] == 2
    assert graph["nodes"]["src/broken.py"]["parse_error"] is not None

    # Cyclic import impact terminates deterministically
    py_impact = kg.analyze_impact("src/alpha.py", graph=graph)
    mod_paths = [m["path"] for m in py_impact["impacted_modules"]]
    test_paths = [t["path"] for t in py_impact["impacted_tests"]]
    assert "src/beta.py" in mod_paths
    assert "tests/test_alpha.py" in test_paths

    ts_impact = kg.analyze_impact("src/math.ts", graph=graph)
    assert [m["path"] for m in ts_impact["impacted_modules"]] == ["src/client.ts"]
    assert "tests/math.test.ts" in [t["path"] for t in ts_impact["impacted_tests"]]

    rs_impact = kg.analyze_impact("src/engine.rs", graph=graph)
    assert [m["path"] for m in rs_impact["impacted_modules"]] == ["src/main.rs"]

    # Incremental cache hit on second run
    graph2 = kg.build()
    assert graph2["summary"]["cache_hits"] == 9
    assert graph2["summary"]["parsed_files"] == 0


def test_knowledge_graph_incremental_reindex_500_files_under_2s(tmp_path: Path) -> None:
    repo = tmp_path / "large_repo"
    (repo / "pkg").mkdir(parents=True)
    for idx in range(500):
        dep = f"from pkg.mod_{idx - 1} import fn_{idx - 1}\n" if idx > 0 else ""
        (repo / "pkg" / f"mod_{idx}.py").write_text(
            f"{dep}def fn_{idx}():\n    return {idx}\n",
            encoding="utf-8",
        )

    cache = tmp_path / "large_cache.json"
    kg = RepoKnowledgeGraph(repo, cache_path=cache)
    first = kg.build()
    assert first["summary"]["total_files"] == 500
    assert first["summary"]["parsed_files"] == 500

    # Mutate 1 file and measure incremental re-index speed
    (repo / "pkg" / "mod_250.py").write_text(
        "from pkg.mod_249 import fn_249\ndef fn_250():\n    return 999\n",
        encoding="utf-8",
    )
    started = time.perf_counter()
    second = kg.build()
    elapsed = time.perf_counter() - started

    assert second["summary"]["cache_hits"] == 499
    assert second["summary"]["parsed_files"] == 1
    assert elapsed < 2.0, f"Incremental re-index took {elapsed:.3f}s (expected <2.0s)"


def test_repobox_cli_graph_command(tmp_path: Path) -> None:
    runner = CliRunner()
    box_dir = tmp_path / "box"
    RepoBox(box_dir).create_project("graph-app", template="python-lib")

    res = runner.invoke(
        app,
        [
            "box",
            "graph",
            "graph-app",
            "--impact",
            "src/graph_app/core.py",
            "--box-dir",
            str(box_dir),
        ],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.stdout)
    assert payload["summary"]["total_files"] >= 2
    assert "impact" in payload
    assert payload["impact"]["changed_file"] == "src/graph_app/core.py"


def test_defect_localization_benchmark_produces_valid_metrics() -> None:
    report = run_localization_benchmark()
    assert report["total_cases"] == 10
    assert 0.0 <= report["recall_at_1"] <= report["recall_at_3"] <= report["recall_at_5"] <= 1.0
    assert 0.0 <= report["mrr"] <= 1.0
    assert report["recall_at_1"] >= 0.7
    # Honest negative/hard cases must remain represented in report
    categories = {c["category"] for c in report["cases"]}
    assert "hard_implicit" in categories
