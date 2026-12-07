import subprocess
from pathlib import Path

import pytest

from repoforge.action_runner import ActionRunner


def _git_repo(path: Path) -> None:
    subprocess.run(
        ["git", "init", "-b", "feature/action-runner-tests"],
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


def test_failed_batch_rolls_back_prior_successful_writes(tmp_path: Path, monkeypatch) -> None:
    _git_repo(tmp_path)
    original = tmp_path / "tracked.txt"
    runner = ActionRunner(str(tmp_path))
    real_execute = runner._execute_dict_action
    calls = 0

    def fail_second(action, dry_run):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("injected failure")
        return real_execute(action, dry_run)

    monkeypatch.setattr(runner, "_execute_dict_action", fail_second)
    result = runner.run(
        [
            {"type": "modify", "file": "tracked.txt", "content": "changed"},
            {"type": "create", "file": "new.txt", "content": "new"},
        ],
        approved_paths={"tracked.txt", "new.txt"},
    )

    assert result["status"] == "rolled_back"
    assert original.read_text(encoding="utf-8") == "baseline"
    assert not (tmp_path / "new.txt").exists()
    assert result["completed"] == 0


def test_write_rejects_windows_drive_and_backslash_traversal(tmp_path: Path) -> None:
    _git_repo(tmp_path)
    runner = ActionRunner(str(tmp_path))
    for filepath in (r"C:\\temp\\outside.txt", r"..\\outside.txt"):
        result = runner.run(
            [{"type": "create", "file": filepath, "content": "unsafe"}],
            approved_paths={filepath},
        )
        assert result["status"] == "blocked"
