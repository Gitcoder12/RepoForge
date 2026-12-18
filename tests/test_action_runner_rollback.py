import stat
import subprocess

import pytest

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


def _commit_all(path):
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(
        ["git", "commit", "-m", "add symlink fixture"],
        cwd=path,
        check=True,
        capture_output=True,
    )


def test_symlink_directory_cannot_redirect_write_outside_repository(tmp_path):
    _git_repo(tmp_path)
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.mkdir()
    external_target = outside / "escaped.txt"
    external_target.write_text("outside baseline", encoding="utf-8")

    try:
        (tmp_path / "link").symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"directory symlinks are unavailable on this platform: {exc}")
    _commit_all(tmp_path)

    runner = ActionRunner(tmp_path)
    result = runner.run(
        [{"type": "create", "file": "link/escaped.txt", "content": "owned"}],
        approved_paths={"link/escaped.txt"},
        dry_run=False,
    )

    assert result["status"] == "blocked"
    assert external_target.read_text(encoding="utf-8") == "outside baseline"


def test_symlink_file_cannot_redirect_modify_outside_repository(tmp_path):
    _git_repo(tmp_path)
    external_target = tmp_path.parent / f"{tmp_path.name}-external.txt"
    external_target.write_text("outside baseline", encoding="utf-8")

    try:
        (tmp_path / "redirect.txt").symlink_to(external_target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"file symlinks are unavailable on this platform: {exc}")
    _commit_all(tmp_path)

    runner = ActionRunner(tmp_path)
    result = runner.run(
        [{"type": "modify", "file": "redirect.txt", "content": "owned"}],
        approved_paths={"redirect.txt"},
        dry_run=False,
    )

    assert result["status"] == "blocked"
    assert external_target.read_text(encoding="utf-8") == "outside baseline"


def test_alternate_data_stream_path_is_blocked_before_mutation(tmp_path):
    _git_repo(tmp_path)
    runner = ActionRunner(tmp_path)

    result = runner.run(
        [{"type": "create", "file": "tracked.txt:hidden", "content": "payload"}],
        approved_paths={"tracked.txt:hidden"},
        dry_run=True,
    )

    assert result["status"] == "blocked"
    assert not (tmp_path / "tracked.txt:hidden").exists()


def test_hard_link_target_cannot_modify_file_outside_repository(tmp_path):
    _git_repo(tmp_path)
    external_target = tmp_path.parent / f"{tmp_path.name}-hardlinked-outside.txt"
    external_target.write_text("outside baseline", encoding="utf-8")
    link_path = tmp_path / "external-link.txt"
    try:
        link_path.hardlink_to(external_target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"hard links are unavailable on this platform: {exc}")
    _commit_all(tmp_path)

    runner = ActionRunner(tmp_path)
    result = runner.run(
        [{"type": "modify", "file": "external-link.txt", "content": "owned"}],
        approved_paths={"external-link.txt"},
        dry_run=False,
    )

    assert result["status"] == "blocked"
    assert link_path.read_text(encoding="utf-8") == "outside baseline"
    assert external_target.read_text(encoding="utf-8") == "outside baseline"


def test_modify_uses_atomic_replace_and_preserves_original_on_replace_failure(
    tmp_path, monkeypatch
):
    _git_repo(tmp_path)
    target = tmp_path / "tracked.txt"
    original = target.read_bytes()
    runner = ActionRunner(tmp_path)

    def fail_replace(source, destination):
        source_path = __import__("pathlib").Path(source)
        assert source_path.parent == target.parent
        assert source_path.read_bytes() == b"updated"
        raise OSError("simulated atomic replace failure")

    monkeypatch.setattr("repoforge.action_runner.os.replace", fail_replace)
    with pytest.raises(OSError, match="simulated atomic replace failure"):
        runner._write_file("tracked.txt", "updated", False, mode="modify")

    assert target.read_bytes() == original
    assert not list(tmp_path.glob(".repoforge-write-*"))


def test_run_defaults_to_dry_run_without_mutating_files(tmp_path):
    runner = ActionRunner(tmp_path)

    result = runner.run(
        [{"type": "create", "file": "preview.txt", "content": "preview only"}]
    )

    assert result["status"] == "completed"
    assert result["executed"] == [
        {"action": "Create preview.txt", "status": "dry_run"}
    ]
    assert not (tmp_path / "preview.txt").exists()
