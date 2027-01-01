"""Tests verifying the compiled `forge-scanner` Rust binary bridge."""

from __future__ import annotations

from pathlib import Path

import pytest

from repoforge.rust_bridge import (
    rust_available,
    rust_check_path,
    rust_generate_bootstrap,
    rust_hash_tree,
    rust_scan_repository,
)


@pytest.mark.skipif(not rust_available(), reason="forge-scanner Rust binary not compiled")
def test_forge_scanner_binary_scans_and_hashes(tmp_path: Path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "pyproject.toml").write_text("[project]\nname='sample'\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    (tmp_path / "tests" / "test_app.py").write_text(
        "def test_ok():\n    assert True\n", encoding="utf-8"
    )

    scan = rust_scan_repository(tmp_path)
    assert scan is not None
    assert scan["total_files"] == 3
    assert scan["languages"]["Python"]["files"] == 2

    boot = rust_generate_bootstrap(tmp_path)
    assert boot is not None
    assert boot["status"] == "ready"
    assert boot["repo_class"] == "python_only"
    assert len(boot["contract_sha256"]) == 64

    h1 = rust_hash_tree(tmp_path)
    h2 = rust_hash_tree(tmp_path)
    assert h1 is not None and h2 is not None
    assert h1["tree_sha256"] == h2["tree_sha256"]
    assert h1["file_count"] == 3


@pytest.mark.skipif(not rust_available(), reason="forge-scanner Rust binary not compiled")
def test_forge_scanner_binary_enforces_path_policy():
    bad = rust_check_path("src/../../.git/config", checkpoint="tool_call")
    assert bad is not None
    assert bad["decision"] == "BLOCK"

    out_of_scope = rust_check_path(
        "packages/beta/x.py",
        checkpoint="tool_call",
        allowed_prefixes=["packages/alpha"],
    )
    assert out_of_scope is not None
    assert out_of_scope["decision"] == "BLOCK"

    good = rust_check_path(
        "packages/alpha/x.py",
        checkpoint="tool_call",
        allowed_prefixes=["packages/alpha"],
    )
    assert good is not None
    assert good["decision"] == "ALLOW"
