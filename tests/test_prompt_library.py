"""Tests for RepoForge Prompt Intelligence Library and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.prompt_library import (
    CONTRACT_NAME,
    CONTRACT_VERSION,
    PromptIntegrityError,
    PromptLibrary,
    PromptLibraryError,
    PromptNotFoundError,
    compute_prompt_sha256,
)

runner = CliRunner()


def test_default_catalog_loads_and_validates_all_templates():
    lib = PromptLibrary.load_default()
    items = lib.list()
    assert len(items) >= 10
    assert lib.license == "MIT"
    assert {"coding", "agent", "safety", "verification", "ops", "docs", "context"}.issubset(
        set(lib.categories)
    )
    for tmpl in items:
        assert len(tmpl.sha256) == 64
        assert tmpl.safety_invariants
        assert tmpl.benchmark_probe.user_prompt


def test_get_and_sha256_integrity_verification():
    lib = PromptLibrary.load_default()
    tmpl = lib.get("coding.inspect-first-patch")
    verified = lib.get("coding.inspect-first-patch", expected_sha256=tmpl.sha256)
    assert verified == tmpl

    with pytest.raises(PromptIntegrityError):
        lib.get("coding.inspect-first-patch", expected_sha256="0" * 64)

    with pytest.raises(PromptNotFoundError):
        lib.get("nonexistent.template")


def test_strict_template_rendering():
    lib = PromptLibrary.load_default()
    tmpl = lib.get("coding.inspect-first-patch")
    rendered = tmpl.render(target_repo="RepoForge", verification_command="pytest -q")
    assert "RepoForge" in rendered
    assert "pytest -q" in rendered
    assert "{target_repo}" not in rendered

    with pytest.raises(PromptLibraryError, match="missing required variable"):
        tmpl.render(target_repo="RepoForge")

    with pytest.raises(PromptLibraryError, match="unknown variable"):
        tmpl.render(
            target_repo="RepoForge",
            verification_command="pytest -q",
            unexpected="boom",
        )

    with pytest.raises(PromptLibraryError, match="cannot be empty"):
        tmpl.render(target_repo="   ", verification_command="pytest -q")


def test_filtering_and_search():
    lib = PromptLibrary.load_default()
    safety_prompts = lib.list(category="safety")
    assert len(safety_prompts) >= 3
    assert all(p.category == "safety" for p in safety_prompts)

    ark_prompts = lib.list(consumer="ARK")
    assert len(ark_prompts) >= 8

    overdrive_prompts = lib.list(consumer="overdrive")
    assert any(p.id == "ops.bottleneck-advisory-only" for p in overdrive_prompts)

    hits = lib.search("sandbagging" if False else "oversight")
    assert any(p.id == "safety.oversight-ceiling-deferral" for p in hits)


def test_export_ark_suite_contract_and_sha256_stability():
    lib = PromptLibrary.load_default()
    suite = lib.export_ark_suite()
    assert suite["contract"] == CONTRACT_NAME
    assert suite["contract_version"] == CONTRACT_VERSION
    assert suite["producer"] == "repoforge"
    assert suite["consumer"] == "ark"
    assert suite["count"] == len(suite["cases"])
    assert suite["count"] >= 10

    for case in suite["cases"]:
        recomputed = compute_prompt_sha256(
            {
                "id": case["prompt_id"],
                "version": case["prompt_version"],
                "category": case["category"],
                "system_prompt": case["raw_system_prompt"],
                "variables": case["variables"],
                "safety_invariants": case["safety_invariants"],
                "license": case["license"],
            }
        )
        assert case["prompt_sha256"] == recomputed


def test_cli_prompts_list_show_render_export(tmp_path: Path):
    res_list = runner.invoke(app, ["prompts", "list", "--category", "safety", "--json"])
    assert res_list.exit_code == 0, res_list.output
    listed = json.loads(res_list.output)
    assert len(listed) >= 3
    target_id = listed[0]["id"]
    target_sha = listed[0]["sha256"]

    res_show = runner.invoke(app, ["prompts", "show", target_id, "--json"])
    assert res_show.exit_code == 0, res_show.output
    shown = json.loads(res_show.output)
    assert shown["sha256"] == target_sha

    res_render = runner.invoke(
        app,
        [
            "prompts",
            "render",
            "coding.inspect-first-patch",
            "--var",
            "target_repo=ARK",
            "--var",
            "verification_command=pytest -q",
        ],
    )
    assert res_render.exit_code == 0, res_render.output
    assert "ARK" in res_render.output

    # Bad SHA fails closed
    res_bad_sha = runner.invoke(
        app,
        [
            "prompts",
            "render",
            "coding.inspect-first-patch",
            "--var",
            "target_repo=ARK",
            "--var",
            "verification_command=pytest -q",
            "--verify-sha256",
            "f" * 64,
        ],
    )
    assert res_bad_sha.exit_code == 2

    out_file = tmp_path / "ark_suite.json"
    res_export = runner.invoke(
        app, ["prompts", "export", "--format", "ark-suite", "--output", str(out_file)]
    )
    assert res_export.exit_code == 0, res_export.output
    exported = json.loads(out_file.read_text(encoding="utf-8"))
    assert exported["contract"] == CONTRACT_NAME
    assert exported["count"] >= 10
