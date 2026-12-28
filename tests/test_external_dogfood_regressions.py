"""Regression tests from external real-world repository dogfooding."""

from __future__ import annotations

import json
import time
from pathlib import Path

from repoforge.blacksmith import Blacksmith
from repoforge.dictionary import CodebaseIndexer
from repoforge.testing import TestForge


def test_testforge_discovers_nested_package_json_and_standalone_node_tests(tmp_path: Path):
    sub = tmp_path / "wxt-dev-wxt"
    (sub / "entrypoints" / "tests").mkdir(parents=True)
    (sub / "package.json").write_text(
        json.dumps({"name": "ext", "scripts": {"test": "vitest run"}}),
        encoding="utf-8",
    )
    (sub / "entrypoints" / "tests" / "bg.test.ts").write_text("export {};\n", encoding="utf-8")

    gh_scripts = tmp_path / ".github" / "scripts"
    gh_scripts.mkdir(parents=True)
    (gh_scripts / "guard.test.mjs").write_text("import test from 'node:test';\n", encoding="utf-8")

    report = TestForge(tmp_path).plan()
    js_cmds = [item["command"] for item in report["commands"] if item["ecosystem"] == "javascript"]
    assert ["npm", "--prefix", "wxt-dev-wxt", "test"] in js_cmds
    assert ["node", "--test", ".github/scripts/guard.test.mjs"] in js_cmds


def test_testforge_discovers_nested_cargo_manifest_in_monorepo(tmp_path: Path):
    rust_dir = tmp_path / "codex-rs"
    (rust_dir / "src").mkdir(parents=True)
    (rust_dir / "Cargo.toml").write_text("[workspace]\nmembers = []\n", encoding="utf-8")
    (rust_dir / "src" / "lib.rs").write_text("pub fn ok() -> bool { true }\n", encoding="utf-8")

    report = TestForge(tmp_path).plan()
    rust_cmds = [item["command"] for item in report["commands"] if item["ecosystem"] == "rust"]
    assert rust_cmds == [["cargo", "test", "--manifest-path", "codex-rs/Cargo.toml"]]


def test_testforge_discovers_nested_cmake_cpp_tests(tmp_path: Path):
    math_dir = tmp_path / "src" / "math_physics"
    math_dir.mkdir(parents=True)
    (math_dir / "CMakeLists.txt").write_text("add_library(math_physics STATIC)\n", encoding="utf-8")
    (math_dir / "test_matrix.cpp").write_text("int main() { return 0; }\n", encoding="utf-8")

    report = TestForge(tmp_path).plan()
    cpp_cmds = [item["command"] for item in report["commands"] if item["ecosystem"] == "cpp"]
    assert cpp_cmds == [["ctest", "--test-dir", "build", "--output-on-failure"]]


def test_blacksmith_detects_cmake_conda_gradle_kts_and_bazel_manifests(tmp_path: Path):
    (tmp_path / "CMakeLists.txt").write_text("project(demo)\n", encoding="utf-8")
    (tmp_path / "environment.yml").write_text("name: demo\n", encoding="utf-8")
    (tmp_path / "build.gradle.kts").write_text("plugins {}\n", encoding="utf-8")
    (tmp_path / "BUILD.bazel").write_text("# bazel\n", encoding="utf-8")

    inspected = Blacksmith(tmp_path).inspect()
    manifests = set(inspected["manifests"])
    assert {"CMakeLists.txt", "environment.yml", "build.gradle.kts", "BUILD.bazel"}.issubset(
        manifests
    )


def test_dictionary_prefix_index_scales_linearly_on_many_rust_files(tmp_path: Path):
    src_dir = tmp_path / "crates" / "core" / "src"
    src_dir.mkdir(parents=True)
    (src_dir / "util.rs").write_text("pub fn helper() -> usize { 1 }\n", encoding="utf-8")
    for idx in range(250):
        (src_dir / f"mod_{idx}.rs").write_text(
            f"use crate::util::helper;\npub fn fn_{idx}() -> usize {{ helper() }}\n",
            encoding="utf-8",
        )

    started = time.perf_counter()
    index = CodebaseIndexer(tmp_path).build()
    elapsed = time.perf_counter() - started

    assert index["summary"]["indexed_files"] == 251
    assert elapsed < 3.0, f"Expected fast O(N) indexing, took {elapsed:.2f}s"
