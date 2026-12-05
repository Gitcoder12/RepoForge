from pathlib import Path

from repoforge.potential import scan_repository


def test_scan_is_read_only_and_reports_opportunities(tmp_path: Path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    before = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    report = scan_repository(tmp_path)
    after = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*"))
    assert before == after
    assert report["mode"] == "read_only_static"
    assert report["limits"]["target_code_executed"] is False
    assert report["inventory"]["files"] == 1
    assert {item["id"] for item in report["opportunities"]} >= {
        "test-foundation", "continuous-integration", "license"
    }


def test_scan_skips_symlinked_directories_and_caps_files(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("x = 2\n", encoding="utf-8")
    outside = tmp_path.parent / (tmp_path.name + "-outside")
    outside.mkdir()
    (outside / "secret.py").write_text("secret = True\n", encoding="utf-8")
    try:
        (tmp_path / "linked").symlink_to(outside, target_is_directory=True)
    except OSError:
        pass
    report = scan_repository(tmp_path, max_files=1)
    assert report["limits"]["files_examined"] == 1
    assert report["limits"]["truncated"] is True
    assert not any("secret.py" in item for item in report["inventory"]["test_files"])


def test_invalid_limits_rejected(tmp_path: Path):
    try:
        scan_repository(tmp_path, max_files=0)
    except ValueError as exc:
        assert "max_files" in str(exc)
    else:
        raise AssertionError("zero file cap must be rejected")
