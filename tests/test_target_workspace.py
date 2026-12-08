import subprocess

import pytest

from repoforge.target_workspace import create_repair_branch


def _repo(path):
    subprocess.run(["git", "init", "-b", "main"], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "tests@example.invalid"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "RepoForge Tests"], cwd=path, check=True)
    (path / "original.txt").write_text("untouched", encoding="utf-8")
    subprocess.run(["git", "add", "original.txt"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-m", "baseline"], cwd=path, check=True, capture_output=True)


def test_dirty_tree_is_preserved_and_denied(tmp_path):
    _repo(tmp_path)
    (tmp_path / "user-change.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(RuntimeError, match="dirty"):
        create_repair_branch(tmp_path, "audit")
    assert (tmp_path / "user-change.txt").read_text(encoding="utf-8") == "keep"
    assert (
        subprocess.run(
            ["git", "branch", "--show-current"], cwd=tmp_path, capture_output=True, text=True
        ).stdout.strip()
        == "main"
    )


def test_explicit_base_creates_only_a_new_branch(tmp_path):
    _repo(tmp_path)
    branch = create_repair_branch(tmp_path, "Fix issue #42", base_ref="main")
    assert branch == "repoforge/repair/fix-issue-42"
    assert (tmp_path / "original.txt").read_text(encoding="utf-8") == "untouched"
    assert (
        subprocess.run(
            ["git", "branch", "--show-current"], cwd=tmp_path, capture_output=True, text=True
        ).stdout.strip()
        == branch
    )


def test_existing_branch_is_not_overwritten(tmp_path):
    _repo(tmp_path)
    create_repair_branch(tmp_path, "same-task", base_ref="main")
    with pytest.raises(RuntimeError, match="already exists"):
        create_repair_branch(tmp_path, "same-task", base_ref="main")
