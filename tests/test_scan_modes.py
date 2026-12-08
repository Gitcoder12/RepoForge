from __future__ import annotations

from pathlib import Path

from repoforge.scan_modes import ScanOptions, scan_repository


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_spread_full_scans_every_file_and_reports_completeness(tmp_path: Path) -> None:
    write(tmp_path / "src/a.py", "VALUE = 1\n")
    write(tmp_path / "docs/readme.md", "# Docs\n")
    write(tmp_path / "tests/test_a.py", "def test_a(): pass\n")

    report = scan_repository(tmp_path, ScanOptions(mode="spread", coverage="full"))

    assert report["complete"] is True
    assert report["repository_complete"] is True
    assert report["summary"]["discovered_files"] == 3
    assert report["summary"]["scanned_files"] == 3


def test_scatter_is_reproducible_and_partial(tmp_path: Path) -> None:
    for index in range(8):
        write(tmp_path / f"pkg{index % 2}/file{index}.py", f"VALUE = {index}\n")
    options = ScanOptions(mode="scatter", coverage="partial", max_files=3, seed=17)

    first = scan_repository(tmp_path, options)
    second = scan_repository(tmp_path, options)

    assert [item["path"] for item in first["files"]] == [item["path"] for item in second["files"]]
    assert first["summary"]["scanned_files"] == 3
    assert first["summary"]["truncated"] is True
    assert first["repository_complete"] is False


def test_focus_scans_only_requested_path_and_can_be_scope_complete(tmp_path: Path) -> None:
    write(tmp_path / "src/app.py", "def main():\n    return 1\n")
    write(tmp_path / "docs/guide.md", "guide\n")

    report = scan_repository(
        tmp_path,
        ScanOptions(mode="focus", paths=("src/app.py",), coverage="full"),
    )

    assert report["complete"] is True
    assert report["repository_complete"] is False
    assert [item["path"] for item in report["files"]] == ["src/app.py"]


def test_laser_returns_only_matching_lines(tmp_path: Path) -> None:
    write(tmp_path / "src/app.py", "alpha\nSECRET_TOKEN = 'x'\nomega\n")

    report = scan_repository(
        tmp_path,
        ScanOptions(mode="laser", paths=("src/app.py",), query="secret_token"),
    )

    item = report["files"][0]
    assert item["selected_lines"] == [2]
    assert item["content"] == "SECRET_TOKEN = 'x'"


def test_line_window_returns_partial_file_content(tmp_path: Path) -> None:
    write(tmp_path / "app.py", "one\ntwo\nthree\nfour\n")

    report = scan_repository(
        tmp_path,
        ScanOptions(mode="focus", paths=("app.py",), start_line=2, end_line=3),
    )

    assert report["files"][0]["content"] == "two\nthree"
    assert report["files"][0]["selected_lines"] == [2, 3]


def test_burst_scans_in_parallel_without_changing_output_order(tmp_path: Path) -> None:
    for index in range(6):
        write(tmp_path / f"module{index}.py", f"VALUE = {index}\n")

    report = scan_repository(
        tmp_path,
        ScanOptions(mode="burst", coverage="full", workers=3),
    )

    assert report["complete"] is True
    assert report["summary"]["scanned_files"] == 6
    assert [item["path"] for item in report["files"]] == sorted(
        item["path"] for item in report["files"]
    )


def test_binary_and_oversized_files_are_reported_not_silently_counted(tmp_path: Path) -> None:
    (tmp_path / "image.bin").write_bytes(b"\x00\x01")
    write(tmp_path / "large.txt", "x" * 20)

    report = scan_repository(
        tmp_path,
        ScanOptions(mode="spread", max_file_bytes=10),
    )

    assert report["complete"] is False
    assert {item["status"] for item in report["files"]} == {"binary", "skipped_too_large"}
    assert report["summary"]["skipped_files"] == 2


def test_focus_rejects_missing_paths_and_invalid_ranges(tmp_path: Path) -> None:
    write(tmp_path / "app.py", "pass\n")

    try:
        scan_repository(tmp_path, ScanOptions(mode="focus"))
    except ValueError as exc:
        assert "requires at least one --path" in str(exc)
    else:
        raise AssertionError("focus without paths must fail")

    try:
        scan_repository(
            tmp_path,
            ScanOptions(mode="focus", paths=("app.py",), start_line=5, end_line=2),
        )
    except ValueError as exc:
        assert "end_line" in str(exc)
    else:
        raise AssertionError("reversed line range must fail")


def test_scanner_skips_obvious_secret_files(tmp_path: Path) -> None:
    write(tmp_path / ".env", "API_KEY=do-not-return-this\\n")
    write(tmp_path / "src/app.py", "print('safe')\\n")

    report = scan_repository(tmp_path, ScanOptions(mode="spread"))

    env_record = next(item for item in report["files"] if item["path"] == ".env")
    assert env_record["status"] == "sensitive_skipped"
    assert "API_KEY" not in str(env_record)



def test_missing_focus_target_is_not_reported_as_complete(tmp_path: Path) -> None:
    write(tmp_path / "app.py", "pass\n")

    report = scan_repository(
        tmp_path,
        ScanOptions(mode="focus", paths=("missing.py",)),
    )

    assert report["no_matches"] is True
    assert report["complete"] is False


def test_scanner_skips_environment_variants(tmp_path: Path) -> None:
    write(tmp_path / ".env.staging", "TOKEN=private\n")
    report = scan_repository(tmp_path, ScanOptions(mode="spread"))

    assert report["files"][0]["status"] == "sensitive_skipped"
