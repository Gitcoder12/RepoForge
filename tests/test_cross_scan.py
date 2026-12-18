from pathlib import Path

import pytest

from repoforge.cross_scan import CrossRepositoryScanner, discover_repositories


def test_discovery_finds_git_directory_and_git_file(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "nested" / "second"
    (first / ".git").mkdir(parents=True)
    second.mkdir(parents=True)
    (second / ".git").write_text("gitdir: ../.git/modules/second\n", encoding="utf-8")

    repositories, truncated = discover_repositories(tmp_path, max_depth=3)

    assert repositories == [first.resolve(), second.resolve()]
    assert truncated is False


def test_discovery_does_not_descend_into_a_repository_or_ignored_directories(
    tmp_path: Path,
) -> None:
    outer = tmp_path / "outer"
    nested = outer / "submodule"
    ignored = tmp_path / ".venv" / "fake-repo"
    (outer / ".git").mkdir(parents=True)
    (nested / ".git").mkdir(parents=True)
    (ignored / ".git").mkdir(parents=True)

    repositories, _ = discover_repositories(tmp_path)

    assert repositories == [outer.resolve()]


def test_discovery_reports_truncation_instead_of_silently_dropping_repositories(
    tmp_path: Path,
) -> None:
    for name in ("one", "two", "three"):
        (tmp_path / name / ".git").mkdir(parents=True)

    repositories, truncated = discover_repositories(tmp_path, max_repositories=2)

    assert len(repositories) == 2
    assert truncated is True


def test_scanner_returns_clear_empty_workspace_report(tmp_path: Path) -> None:
    report = CrossRepositoryScanner().scan(tmp_path)

    assert report["mode"] == "read_only_cross_repository_scan"
    assert report["repositories_discovered"] == 0
    assert report["analysis"] is None
    assert any("No Git repositories" in notice for notice in report["notices"])


def test_scanner_calls_megazord_only_when_two_repositories_exist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from repoforge.megazord import MegazordEngine

    for name in ("one", "two"):
        (tmp_path / name / ".git").mkdir(parents=True)

    captured: dict[str, object] = {}

    def fake_suggest(self, paths, *, top_k=10):
        captured["paths"] = list(paths)
        captured["top_k"] = top_k
        return {"suggestions": []}

    monkeypatch.setattr(MegazordEngine, "suggest", fake_suggest)
    report = CrossRepositoryScanner().scan(tmp_path, top_k=4)

    assert report["repositories_discovered"] == 2
    assert report["analysis"] == {"suggestions": []}
    assert captured["top_k"] == 4
    assert len(captured["paths"]) == 2


def test_discovery_rejects_invalid_limits(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="max_repositories"):
        discover_repositories(tmp_path, max_repositories=0)

    with pytest.raises(ValueError, match="max_repositories"):
        discover_repositories(tmp_path, max_repositories=31)

    with pytest.raises(ValueError, match="max_depth"):
        discover_repositories(tmp_path, max_depth=-1)
