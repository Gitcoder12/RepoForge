"""End-to-end and adversarial security tests for RepoBox."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.repobox import RepoBox


def _init_sample_git_repo(repo_dir: Path) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "README.md").write_text("# Sample App\n", encoding="utf-8")
    (repo_dir / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(
        ["git", "init", "-b", "feature/demo"], cwd=repo_dir, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"], cwd=repo_dir, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "initial"], cwd=repo_dir, check=True, capture_output=True
    )


def test_repobox_import_inspect_digest_apply_checkpoint_and_export(tmp_path: Path) -> None:
    original = tmp_path / "original_repo"
    _init_sample_git_repo(original)
    box = RepoBox(tmp_path / "box")

    meta = box.import_repo(original, project_id="sample-app")
    assert meta["project_id"] == "sample-app"
    assert meta["files_imported"] >= 2

    listed = box.list_projects()
    assert len(listed) == 1
    assert listed[0]["project_id"] == "sample-app"

    inspection = box.inspect_project("sample-app")
    assert inspection["static_validation"]["passed"] is True
    assert inspection["codebase_index_summary"]["indexed_files"] >= 1

    # Propose modification, verify wrong digest is blocked, then apply with valid digest.
    proposal = box.propose_modifications(
        "sample-app",
        [{"type": "modify", "file": "app.py", "content": "VALUE = 42\n"}],
    )
    assert "-VALUE = 1" in proposal["diffs"]["app.py"]
    assert "+VALUE = 42" in proposal["diffs"]["app.py"]

    blocked = box.apply_proposal("sample-app", proposal, approved_digest="0" * 64)
    assert blocked["status"] == "blocked"
    assert (box.workspace_path("sample-app") / "app.py").read_text(
        encoding="utf-8"
    ) == "VALUE = 1\n"

    # Non-repair branch must fail closed under PolicyEngine rule RF-03.
    denied_branch = box.apply_proposal(
        "sample-app", proposal, approved_digest=proposal["plan_digest"]
    )
    assert denied_branch["status"] == "failed"

    # Switching isolated workspace to repoforge/repair/<task> satisfies RF-03.
    repair_branch = box.prepare_repair_branch("sample-app", "update-value")
    assert repair_branch == "repoforge/repair/update-value"

    applied = box.apply_proposal("sample-app", proposal, approved_digest=proposal["plan_digest"])
    assert applied["status"] == "completed"
    assert applied["static_validation"]["passed"] is True
    assert (box.workspace_path("sample-app") / "app.py").read_text(
        encoding="utf-8"
    ) == "VALUE = 42\n"

    # Original directory MUST remain completely untouched.
    assert (original / "app.py").read_text(encoding="utf-8") == "VALUE = 1\n"

    # Export clean standalone repository.
    exported = tmp_path / "exported_repo"
    exp_res = box.export_project("sample-app", exported)
    assert exp_res["files_exported"] >= 2
    assert (exported / "app.py").read_text(encoding="utf-8") == "VALUE = 42\n"


def test_repobox_blocks_toctou_stale_file_before_apply(tmp_path: Path) -> None:
    original = tmp_path / "repo"
    _init_sample_git_repo(original)
    box = RepoBox(tmp_path / "box")
    box.import_repo(original, project_id="toctou-app")

    proposal = box.propose_modifications(
        "toctou-app",
        [{"type": "modify", "file": "app.py", "content": "VALUE = 2\n"}],
    )
    # Tamper workspace file after proposal was hashed.
    (box.workspace_path("toctou-app") / "app.py").write_text("VALUE = 999\n", encoding="utf-8")
    res = box.apply_proposal("toctou-app", proposal, approved_digest=proposal["plan_digest"])
    assert res["status"] == "blocked"
    assert "pre-write content changed" in res["reason"]


def test_repobox_rejects_traversal_escaping_symlinks_and_nonempty_export(tmp_path: Path) -> None:
    box = RepoBox(tmp_path / "box")
    src = tmp_path / "src_repo"
    src.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("top-secret", encoding="utf-8")
    (src / "escape.txt").symlink_to(outside)

    with pytest.raises(ValueError, match="project_id"):
        box.import_repo(src, project_id="../escape")

    with pytest.raises(PermissionError, match="escaping symlink"):
        box.import_repo(src, project_id="bad-link")

    created = box.create_project("clean-lib", template="python-lib", description="Safe test lib")
    assert created["initial_validation_passed"] is True

    non_empty = tmp_path / "existing_export"
    non_empty.mkdir()
    (non_empty / "keep.txt").write_text("preserve me", encoding="utf-8")
    with pytest.raises(FileExistsError):
        box.export_project("clean-lib", non_empty)


def test_repobox_cli_end_to_end(tmp_path: Path) -> None:
    runner = CliRunner()
    box_dir = tmp_path / "cli_box"

    c_res = runner.invoke(
        app,
        ["box", "create", "hello-svc", "--template", "cli-tool", "--box-dir", str(box_dir)],
    )
    assert c_res.exit_code == 0, c_res.output
    assert json.loads(c_res.stdout)["project_id"] == "hello-svc"

    l_res = runner.invoke(app, ["box", "list", "--box-dir", str(box_dir)])
    assert l_res.exit_code == 0, l_res.output
    assert json.loads(l_res.stdout)["count"] == 1

    i_res = runner.invoke(app, ["box", "inspect", "hello-svc", "--box-dir", str(box_dir)])
    assert i_res.exit_code == 0, i_res.output
    assert json.loads(i_res.stdout)["static_validation"]["passed"] is True

    export_dir = tmp_path / "cli_export"
    e_res = runner.invoke(
        app,
        ["box", "export", "hello-svc", "--to", str(export_dir), "--box-dir", str(box_dir)],
    )
    assert e_res.exit_code == 0, e_res.output
    assert (export_dir / "src" / "hello_svc" / "cli.py").is_file()
