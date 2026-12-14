from pathlib import Path

import pytest

from repoforge.diff_preview import preview_actions


def test_modify_preview_contains_unified_diff_and_does_not_write(tmp_path: Path):
    target = tmp_path / "app.py"
    target.write_text("old = 1\n", encoding="utf-8")
    result = preview_actions(
        tmp_path,
        [{"type": "modify", "file": "app.py", "content": "new = 2\\n"}],
    )
    assert result["status"] == "preview_only"
    assert result["mutated"] is False
    assert "-old = 1" in result["previews"][0]["diff"]
    assert "+new = 2" in result["previews"][0]["diff"]
    assert target.read_text(encoding="utf-8") == "old = 1\n"


def test_create_and_delete_preview(tmp_path: Path):
    target = tmp_path / "remove.txt"
    target.write_text("bye\n", encoding="utf-8")
    result = preview_actions(
        tmp_path,
        [
            {"type": "create", "file": "new.txt", "content": "hello\n"},
            {"type": "delete", "file": "remove.txt"},
        ],
    )
    assert result["files_changed"] == 2
    assert result["previews"][0]["risk"] == "low"
    assert result["previews"][1]["risk"] == "high"
    assert target.exists()
    assert not (tmp_path / "new.txt").exists()


@pytest.mark.parametrize("path", ["../escape", "/tmp/escape", "C:\\escape", "a/../b"])
def test_rejects_unsafe_paths(tmp_path: Path, path: str):
    with pytest.raises(ValueError):
        preview_actions(tmp_path, [{"type": "create", "file": path, "content": "x"}])


def test_rejects_existing_create_target(tmp_path: Path):
    (tmp_path / "exists.txt").write_text("x", encoding="utf-8")
    with pytest.raises(FileExistsError):
        preview_actions(tmp_path, [{"type": "create", "file": "exists.txt", "content": "y"}])


def test_marks_policy_files_high_risk(tmp_path: Path):
    (tmp_path / "src/repoforge").mkdir(parents=True)
    (tmp_path / "src/repoforge/policy.py").write_text("x=1\n", encoding="utf-8")
    result = preview_actions(
        tmp_path,
        [{"type": "modify", "file": "src/repoforge/policy.py", "content": "x=2\\n"}],
    )
    assert result["previews"][0]["risk"] == "high"


def test_rejects_symlink_path_components(tmp_path: Path):
    outside = tmp_path.parent / "outside-preview"
    outside.mkdir(exist_ok=True)
    (outside / "secret.txt").write_text("secret", encoding="utf-8")
    link = tmp_path / "linked"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable on this platform")
    with pytest.raises(ValueError, match="symlink"):
        preview_actions(
            tmp_path,
            [{"type": "modify", "file": "linked/secret.txt", "content": "x"}],
        )


def test_rejects_duplicate_targets_in_one_batch(tmp_path: Path):
    with pytest.raises(ValueError, match="duplicate target"):
        preview_actions(
            tmp_path,
            [
                {"type": "create", "file": "new.txt", "content": "first\n"},
                {"type": "create", "file": "new.txt", "content": "second\n"},
            ],
        )
