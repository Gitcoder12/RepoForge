import stat
import subprocess

from repoforge.action_runner import ActionRunner


def _git_repo(path):
    subprocess.run(
        ["git", "init", "-b", "repoforge/repair/rollback-test"],
        cwd=path,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "config", "user.email", "tests@example.invalid"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "RepoForge Tests"], cwd=path, check=True)
    (path / "tracked.txt").write_text("baseline", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-m", "baseline"], cwd=path, check=True, capture_output=True)


def test_failed_batch_restores_modified_and_created_files(tmp_path, monkeypatch):
    _git_repo(tmp_path)
    target = tmp_path / "tracked.txt"
    target.chmod(0o640)
    original_mode = stat.S_IMODE(target.stat().st_mode)
    runner = ActionRunner(tmp_path)
    original_execute = runner._execute_dict_action
    calls = 0

    def fail_after_second_write(action, dry_run):
        nonlocal calls
        calls += 1
        original_execute(action, dry_run)
        if calls == 2:
            raise OSError("simulated disk failure after earlier writes")

    monkeypatch.setattr(runner, "_execute_dict_action", fail_after_second_write)
    result = runner.run(
        [
            {"type": "modify", "file": "tracked.txt", "content": "changed"},
            {"type": "create", "file": "new.txt", "content": "new"},
        ],
        approved_paths={"tracked.txt", "new.txt"},
        dry_run=False,
    )

    assert result["status"] == "rolled_back"
    assert target.read_text(encoding="utf-8") == "baseline"
    assert stat.S_IMODE(target.stat().st_mode) == original_mode
    assert not (tmp_path / "new.txt").exists()
    assert result["completed"] == 0


def test_duplicate_create_is_blocked_before_any_write(tmp_path):
    _git_repo(tmp_path)
    runner = ActionRunner(tmp_path)

    result = runner.run(
        [
            {"type": "create", "file": "generated.txt", "content": "first"},
            {"type": "create", "file": "generated.txt", "content": "second"},
        ],
        approved_paths={"generated.txt"},
        dry_run=False,
    )

    assert result["status"] == "blocked"
    assert not (tmp_path / "generated.txt").exists()
    assert result["completed"] == 0


def test_failed_batch_restores_deleted_file_and_permissions(tmp_path, monkeypatch):
    _git_repo(tmp_path)
    target = tmp_path / "tracked.txt"
    target.chmod(0o640)
    original_mode = stat.S_IMODE(target.stat().st_mode)
    runner = ActionRunner(tmp_path)
    original_execute = runner._execute_dict_action
    calls = 0

    def fail_after_second_write(action, dry_run):
        nonlocal calls
        calls += 1
        original_execute(action, dry_run)
        if calls == 2:
            raise OSError("simulated failure after delete and create")

    monkeypatch.setattr(runner, "_execute_dict_action", fail_after_second_write)
    result = runner.run(
        [
            {"type": "delete", "file": "tracked.txt"},
            {"type": "create", "file": "new.txt", "content": "new"},
        ],
        approved_paths={"tracked.txt", "new.txt"},
        allow_delete=True,
        dry_run=False,
    )

    assert result["status"] == "rolled_back"
    assert target.read_text(encoding="utf-8") == "baseline"
    assert stat.S_IMODE(target.stat().st_mode) == original_mode
    assert not (tmp_path / "new.txt").exists()
    assert result["completed"] == 0

def test_snapshot_runtime_error_blocks_batch_before_any_write(tmp_path, monkeypatch):
    _git_repo(tmp_path)
    runner = ActionRunner(tmp_path)

    original_resolve = runner._resolve_target
    calls = 0

    def fail_during_snapshot(filepath):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("simulated symlink resolution loop")
        return original_resolve(filepath)

    monkeypatch.setattr(runner, "_resolve_target", fail_during_snapshot)
    result = runner.run(
        [{"type": "create", "file": "new.txt", "content": "must not write"}],
        approved_paths={"new.txt"},
        dry_run=False,
    )

    assert result["status"] == "blocked"
    assert result["completed"] == 0
    assert not (tmp_path / "new.txt").exists()
