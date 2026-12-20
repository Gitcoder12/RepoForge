from __future__ import annotations

import subprocess

import pytest
from pathlib import Path

from repoforge.action_runner import ActionRunner


def _git_repo(path: Path) -> None:
    subprocess.run(
        ["git", "init", "-b", "feature/snapshot-failure-test"],
        cwd=path,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "config", "user.email", "tests@example.invalid"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "RepoForge Tests"], cwd=path, check=True)
    (path / ".baseline").write_text("baseline", encoding="utf-8")
    subprocess.run(["git", "add", ".baseline"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-m", "baseline"], cwd=path, check=True, capture_output=True)


@pytest.mark.parametrize("error", [OSError("snapshot read failed"), RuntimeError("symlink loop")])
def test_snapshot_failure_blocks_batch_before_any_write(
    tmp_path: Path, monkeypatch, error: Exception
) -> None:
    _git_repo(tmp_path)
    runner = ActionRunner(tmp_path)

    def fail_snapshot(actions):
        raise error

    monkeypatch.setattr(runner, "_snapshot_actions", fail_snapshot)
    result = runner.run(
        [{"type": "create", "file": "new.txt", "content": "must not write"}],
        approved_paths={"new.txt"},
        dry_run=False,
    )

    assert result["status"] == "blocked"
    assert result["completed"] == 0
    assert not (tmp_path / "new.txt").exists()
