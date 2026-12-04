import stat
import subprocess

from repoforge.action_runner import ActionRunner


def _git_repo(path):
    subprocess.run(
        ["git", "init", "-b", "feature/rollback-test"],
        cwd=path,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "config", "user.email", "tests@example.invalid"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "RepoForge Tests"], cwd=path, check=True)
    (path / "tracked.txt").write_text("baseline", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-m", "baseline"], cwd=path, check=True, capture_output=True)


def test_failed_batch_restores_modified_files_and_removes_created_files(tmp_path, monkeypatch):
    _git_repo(tmp_path)
    runner = ActionRunner(tmp_path)
    original_execute = runner._execute_dict_action
    calls = 0

    def fail_third_action(action, dry_run):
        nonlocal calls
        calls += 1
        if calls == 3:
            raise OSError("simulated disk failure after earlier writes")
        original_execute(action, dry_run)

    monkeypatch.setattr(runner, "_execute_dict_action", fail_third_action)
    result = runner.run(
        [
            {"type": "modify", "file": "tracked.txt", "content": "changed"},
            {"type": "create", "file": "new.txt", "content": "new"},
            {"type": "delete", "file": "tracked.txt"},
        ],
        approved_paths={"tracked.txt", "new.txt"},
        allow_delete=True,
    )

    assert result["status"] == "rolled_back"
    assert (tmp_path / "tracked.txt").read_text(encoding="utf-8") == "baseline"
    assert not (tmp_path / "new.txt").exists()
    assert result["completed"] == 0


def test_duplicate_create_rolls_back_first_successful_create(tmp_path):
    _git_repo(tmp_path)
    runner = ActionRunner(tmp_path)

    result = runner.run(
        [
            {"type": "create", "file": "generated.txt", "content": "first"},
            {"type": "create", "file": "generated.txt", "content": "second"},
        ],
        approved_paths={"generated.txt"},
    )

    assert result["status"] == "rolled_back"
    assert not (tmp_path / "generated.txt").exists()
    assert result["completed"] == 0


def test_failed_delete_then_modify_restores_original_bytes_and_mode(tmp_path):
    _git_repo(tmp_path)
    target = tmp_path / "tracked.txt"
    target.chmod(0o640)
    original_mode = stat.S_IMODE(target.stat().st_mode)
    runner = ActionRunner(tmp_path)

    result = runner.run(
        [
            {"type": "delete", "file": "tracked.txt"},
            {"type": "modify", "file": "tracked.txt", "content": "replacement"},
        ],
        approved_paths={"tracked.txt"},
        allow_delete=True,
    )

    assert result["status"] == "rolled_back"
    assert target.read_text(encoding="utf-8") == "baseline"
    assert stat.S_IMODE(target.stat().st_mode) == original_mode
    assert result["completed"] == 0
