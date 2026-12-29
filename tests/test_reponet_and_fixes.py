"""Regression tests for RepoNet (RF-03.1), RepoClass precedence, and C/C++/CUDA graph parsing."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.graph import RepoKnowledgeGraph
from repoforge.rea import infer_repo_class
from repoforge.reponet import (
    RepoNetEngine,
    check_license_compatibility,
    detect_repo_license,
    render_reponet_markdown,
)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_infer_repo_class_does_not_misclassify_ml_research_or_cli_with_optional_app() -> None:
    ark_like = {
        "manifests": ["pyproject.toml", "Cargo.toml"],
        "languages": {"Python": 200, "Rust": 1},
        "capabilities": ["ai_ml", "evaluation", "frontend", "research", "testing"],
        "files_scanned": 220,
    }
    assert infer_repo_class(ark_like, ["app.py", "src/ark/cli.py"]) == "ml_research"

    repoforge_like = {
        "manifests": ["pyproject.toml", "Cargo.toml"],
        "languages": {"Python": 210, "Rust": 1},
        "capabilities": ["automation", "backend", "evaluation", "testing"],
        "files_scanned": 240,
    }
    assert (
        infer_repo_class(
            repoforge_like,
            ["app.py", "src/repoforge/cli.py", "src/repoforge/__main__.py"],
        )
        == "cli_tool"
    )

    pure_web = {
        "manifests": ["requirements.txt"],
        "languages": {"Python": 4},
        "capabilities": ["frontend"],
        "files_scanned": 6,
    }
    assert infer_repo_class(pure_web, ["app.py"]) == "web_app"


def test_graph_parses_cpp_and_cuda_symbols_and_include_edges(tmp_path: Path) -> None:
    _write(
        tmp_path / "include" / "vocab.cuh",
        """
        #pragma once
        struct VocabTable {
            int size;
        };
        __global__ void vocab_lookup_kernel(const int* ids, int n);
        """,
    )
    _write(
        tmp_path / "src" / "kernel.cu",
        """
        #include "vocab.cuh"
        __global__ void vocab_lookup_kernel(const int* ids, int n) {
            int idx = threadIdx.x;
        }
        extern "C" int vocab_lookup(const int* ids, int n) {
            vocab_lookup_kernel<<<1, 32>>>(ids, n);
            return 0;
        }
        """,
    )
    _write(
        tmp_path / "tests" / "vocab_test.cpp",
        """
        #include "vocab.cuh"
        int main() {
            return 0;
        }
        """,
    )

    graph = RepoKnowledgeGraph(tmp_path).build()
    assert graph["summary"]["total_files"] == 3
    assert "vocab_lookup_kernel" in graph["nodes"]["src/kernel.cu"]["symbols"]
    assert "vocab_lookup" in graph["nodes"]["src/kernel.cu"]["symbols"]
    assert "VocabTable" in graph["nodes"]["include/vocab.cuh"]["symbols"]
    assert graph["nodes"]["tests/vocab_test.cpp"]["is_test"] is True

    edge_tuples = {(e["source"], e["target"], e["kind"]) for e in graph["edges"]}
    assert ("src/kernel.cu", "include/vocab.cuh", "imports") in edge_tuples
    assert ("tests/vocab_test.cpp", "include/vocab.cuh", "test_covers") in edge_tuples


def test_license_compatibility_gate_is_fail_closed() -> None:
    assert check_license_compatibility("MIT", "Apache-2.0")["compatible"] is True
    assert check_license_compatibility("MIT", "GPL")["compatible"] is False
    assert check_license_compatibility("MIT", "GPL")["status"] == "blocked_copyleft_into_permissive"
    assert check_license_compatibility("MIT", "NONE")["compatible"] is False
    assert check_license_compatibility("MIT", "NONE")["status"] == "blocked_unknown_license"
    assert check_license_compatibility("GPL", "GPL")["compatible"] is True


def test_reponet_clusters_similar_repos_and_blocks_copyleft_donor(tmp_path: Path) -> None:
    # Sibling A (stronger MIT security log scanner -> should be canonical base)
    repo_a = tmp_path / "sec-scanner-alpha"
    _write(repo_a / "LICENSE", "MIT License\nPermission is hereby granted, free of charge...")
    _write(
        repo_a / "README.md",
        "# Sec Scanner Alpha\nSecurity log detection rules for cloud alerts.\n",
    )
    _write(repo_a / "pyproject.toml", '[project]\nname = "alpha"\nlicense = {text = "MIT"}\n')
    _write(repo_a / ".github" / "workflows" / "ci.yml", "name: ci\n")
    _write(
        repo_a / "src" / "detector.py",
        "def detect(line: str) -> bool:\n    return 'alert' in line\n",
    )
    _write(repo_a / "tests" / "test_detector.py", "def test_ok():\n    assert True\n")
    _write(repo_a / "tests" / "test_rules.py", "def test_rules():\n    assert True\n")

    # Sibling B (similar MIT scanner with unique sanitizer module -> compatible donor)
    repo_b = tmp_path / "sec-scanner-beta"
    _write(repo_b / "LICENSE", "Apache License\nVersion 2.0")
    _write(
        repo_b / "README.md",
        "# Sec Scanner Beta\nSecurity log detection rules and sanitizer.\n",
    )
    _write(repo_b / "pyproject.toml", '[project]\nname = "beta"\n')
    _write(
        repo_b / "src" / "detector.py",
        "def detect(line: str) -> bool:\n    return 'warn' in line\n",
    )
    _write(
        repo_b / "src" / "log_sanitizer.py",
        "def sanitize(line: str) -> str:\n    return line.strip()\n",
    )

    # Sibling C (similar GPL scanner -> license gate must fail closed!)
    repo_c = tmp_path / "sec-scanner-gpl"
    _write(repo_c / "LICENSE", "GNU GENERAL PUBLIC LICENSE\nVersion 3")
    _write(repo_c / "README.md", "# Sec Scanner GPL\nSecurity log detection rules.\n")
    _write(repo_c / "pyproject.toml", '[project]\nname = "gamma"\n')
    _write(repo_c / "src" / "detector.py", "def detect(line: str) -> bool:\n    return False\n")

    # Unrelated Rust emulator -> should remain a singleton
    repo_d = tmp_path / "chip8-emu"
    _write(repo_d / "LICENSE", "MIT License\nPermission is hereby granted, free of charge...")
    _write(repo_d / "Cargo.toml", '[package]\nname = "chip8"\nversion = "0.1.0"\n')
    _write(repo_d / "src" / "main.rs", "fn main() {}\n")
    _write(repo_d / "src" / "cpu.rs", "pub struct Cpu {}\n")
    _write(repo_d / "src" / "ppu.rs", "pub struct Ppu {}\n")

    assert detect_repo_license(repo_a)["spdx"] == "MIT"
    assert detect_repo_license(repo_b)["spdx"] == "Apache-2.0"
    assert detect_repo_license(repo_c)["spdx"] == "GPL"

    report = RepoNetEngine().analyze([repo_a, repo_b, repo_c, repo_d], min_similarity=0.45)
    assert report["mode"] == "dry_run_plan_only"
    assert report["clusters_found"] == 1
    assert report["singleton_repositories"] == 1
    assert report["singletons"][0]["name"] == "chip8-emu"

    cluster = report["clusters"][0]
    assert cluster["canonical_base"]["name"] == "sec-scanner-alpha"
    assert cluster["license_blocked_donors"] == 1

    plans_by_donor = {p["donor"]: p for p in cluster["strengthening_plans"]}
    assert plans_by_donor["sec-scanner-beta"]["status"] == "plan_ready_for_review"
    assert "log_sanitizer" in plans_by_donor["sec-scanner-beta"]["donor_only_module_stems"]
    assert plans_by_donor["sec-scanner-gpl"]["status"] == "blocked_by_license"

    md = render_reponet_markdown(report)
    assert "RepoNet" in md
    assert "sec-scanner-alpha" in md
    assert "blocked_copyleft_into_permissive" in md


def test_reponet_cli_json_and_validation(tmp_path: Path) -> None:
    r1 = tmp_path / "r1"
    r2 = tmp_path / "r2"
    _write(r1 / "a.py", "x = 1\n")
    _write(r2 / "b.py", "y = 2\n")

    runner = CliRunner()
    res = runner.invoke(app, ["reponet", str(r1), str(r2), "--min-similarity", "0.3"])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.output)
    assert payload["repositories_analyzed"] == 2
    assert payload["mode"] == "dry_run_plan_only"

    with pytest.raises(ValueError):
        RepoNetEngine().analyze([r1])
