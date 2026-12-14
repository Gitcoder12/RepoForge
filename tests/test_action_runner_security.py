import subprocess
from pathlib import Path

import pytest

from repoforge.action_runner import (
    ActionRunner,
    BatchConflictError,
    SecurityError,
)


def _git_repo(path: Path) -> None:
    subprocess.run(
        ["git", "init", "-b", "repoforge/repair/security-tests"],
        cwd=path,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "config", "user.email", "tests@example.invalid"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "RepoForge Tests"], cwd=path, check=True)
    (path / ".baseline").write_text("baseline", encoding="utf-8")
    subprocess.run(["git", "add", ".baseline"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-m", "baseline"], cwd=path, check=True, capture_output=True)


def test_create_action_writes_inside_repository(tmp_path: Path) -> None:
    _git_repo(tmp_path)
    runner = ActionRunner(str(tmp_path))
    result = runner.run(
        [{"type": "create", "file": "docs/notes.md", "content": "safe"}],
        approved_paths={"docs/notes.md"},
        dry_run=False,
    )

    assert result["completed"] == 1
    assert (tmp_path / "docs" / "notes.md").read_text(encoding="utf-8") == "safe"


@pytest.mark.parametrize("filepath", ["../outside.txt", "/tmp/outside.txt"])
def test_write_rejects_paths_outside_repository(tmp_path: Path, filepath: str) -> None:
    _git_repo(tmp_path)
    runner = ActionRunner(str(tmp_path))
    result = runner.run([{"type": "create", "file": filepath, "content": "unsafe"}])

    assert result["completed"] == 0
    assert result["status"] == "blocked"
    assert result["errors"]
    assert not (tmp_path.parent / "outside.txt").exists()


def test_write_rejects_symlink_escape(tmp_path: Path) -> None:
    _git_repo(tmp_path)
    outside = tmp_path.parent / "outside-dir"
    outside.mkdir()
    (tmp_path / "linked").symlink_to(outside, target_is_directory=True)
    subprocess.run(["git", "add", "linked"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "commit", "-m", "track symlink"], cwd=tmp_path, check=True, capture_output=True
    )

    runner = ActionRunner(str(tmp_path))
    result = runner.run(
        [{"type": "create", "file": "linked/payload.txt", "content": "unsafe"}],
        approved_paths={"linked/payload.txt"},
    )

    assert result["completed"] == 0
    assert result["status"] == "blocked"
    assert result["errors"]
    assert not (outside / "payload.txt").exists()


def test_create_does_not_overwrite_existing_file(tmp_path: Path) -> None:
    _git_repo(tmp_path)
    target = tmp_path / "important.txt"
    target.write_text("original", encoding="utf-8")
    subprocess.run(["git", "add", "important.txt"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "commit", "-m", "track important file"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    result = ActionRunner(str(tmp_path)).run(
        [{"type": "create", "file": "important.txt", "content": "replacement"}],
        approved_paths={"important.txt"},
    )

    assert result["completed"] == 0
    assert result["status"] == "blocked"
    assert target.read_text(encoding="utf-8") == "original"


def test_modify_requires_existing_file(tmp_path: Path) -> None:
    _git_repo(tmp_path)
    result = ActionRunner(str(tmp_path)).run(
        [{"type": "modify", "file": "missing.txt", "content": "replacement"}],
        approved_paths={"missing.txt"},
    )

    assert result["completed"] == 0
    assert result["status"] == "blocked"
    assert result["errors"]


def test_internal_symlink_to_git_blocked(tmp_path: Path) -> None:
    _git_repo(tmp_path)
    (tmp_path / "safe-link").symlink_to(tmp_path / ".git", target_is_directory=True)

    runner = ActionRunner(tmp_path)
    with pytest.raises(SecurityError, match="sensitive location"):
        runner._resolve_target("safe-link/config")


def test_internal_symlink_to_env_blocked(tmp_path: Path) -> None:
    _git_repo(tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text("TOKEN=not-real", encoding="utf-8")
    (tmp_path / "innocent").symlink_to(env_file)

    runner = ActionRunner(tmp_path)
    with pytest.raises(SecurityError, match="sensitive location"):
        runner._resolve_target("innocent")


def test_batch_duplicate_target_rejected(tmp_path: Path) -> None:
    _git_repo(tmp_path)
    runner = ActionRunner(tmp_path)

    actions = [
        {"type": "create", "file": "new.txt", "content": "first"},
        {"type": "create", "file": "new.txt", "content": "second"},
    ]
    with pytest.raises(BatchConflictError, match="duplicate target"):
        runner._preflight_batch(actions)


def test_batch_delete_nonexistent_rejected(tmp_path: Path) -> None:
    _git_repo(tmp_path)
    runner = ActionRunner(tmp_path)

    with pytest.raises(BatchConflictError, match="delete target does not exist"):
        runner._preflight_batch([{"type": "delete", "file": "missing.txt"}])


def test_service_account_key_path_is_blocked(tmp_path: Path) -> None:
    _git_repo(tmp_path)
    (tmp_path / "service-account.json").write_text("private-key", encoding="utf-8")

    runner = ActionRunner(tmp_path)
    with pytest.raises(SecurityError, match="sensitive location"):
        runner._resolve_target("service-account.json")


def test_write_rechecks_symlink_target_after_preflight(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git_repo(tmp_path)
    inside = tmp_path / "inside"
    outside = tmp_path.parent / "outside-race"
    inside.mkdir()
    outside.mkdir()
    link = tmp_path / "linked"
    link.symlink_to(inside, target_is_directory=True)
    subprocess.run(["git", "add", "linked"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "commit", "-m", "track internal symlink"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    runner = ActionRunner(tmp_path)
    original_execute = runner._execute_dict_action

    def swap_symlink_before_write(action, dry_run):
        link.unlink()
        link.symlink_to(outside, target_is_directory=True)
        return original_execute(action, dry_run)

    monkeypatch.setattr(runner, "_execute_dict_action", swap_symlink_before_write)
    result = runner.run(
        [{"type": "create", "file": "linked/payload.txt", "content": "unsafe"}],
        approved_paths={"linked/payload.txt"},
        dry_run=False,
    )

    assert result["status"] == "rolled_back"
    assert result["completed"] == 0
    assert not (outside / "payload.txt").exists()
    assert not (inside / "payload.txt").exists()
