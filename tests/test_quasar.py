import json
from pathlib import Path

import pytest

from repoforge.quasar import QuasarEngine, QuasarError, QuasarFeedback


def test_quasar_is_read_only_and_detects_basic_project_signals(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("# Example\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[project]\nname='example'\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    report = QuasarEngine(tmp_path).run()
    assert report["engine"] == "QUASAR"
    assert report["mode"] == "read_only_static"
    assert report["execution_performed"] is False
    assert report["signals"]["readme"] is True
    assert report["signals"]["tests"] is True
    assert report["quality_score"] < 100
    assert (tmp_path / "README.md").read_text(encoding="utf-8") == "# Example\n"


def test_quasar_skips_symlinks_and_ignored_directories(tmp_path: Path) -> None:
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "hidden.js").write_text("bad", encoding="utf-8")
    outside = tmp_path.parent / "quasar-outside.txt"
    outside.write_text("outside", encoding="utf-8")
    try:
        (tmp_path / "escape.txt").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable on this platform")
    report = QuasarEngine(tmp_path).run()
    assert report["files_scanned"] == 0
    assert report["files_skipped"] == 1


def test_quasar_enforces_resource_bounds(tmp_path: Path) -> None:
    with pytest.raises(QuasarError):
        QuasarEngine(tmp_path, max_files=0)


def test_quasar_fingerprint_is_deterministic(tmp_path: Path) -> None:
    (tmp_path / "main.py").write_text("print('safe')\n", encoding="utf-8")
    first = QuasarEngine(tmp_path).run()
    second = QuasarEngine(tmp_path).run()
    assert first["fingerprint"] == second["fingerprint"]


def test_feedback_learns_recurring_findings_without_mutating_source(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("print('ok')\n", encoding="utf-8")
    report = QuasarEngine(tmp_path).run()
    history_path = tmp_path.parent / "quasar-history.json"
    feedback = QuasarFeedback(history_path)
    first = feedback.observe(report)
    second = feedback.observe(report)
    assert first["source_mutation"] is False
    assert second["feedback_engine"] == "NEUTRON"
    assert second["self_modification"] is False
    assert second["records"] == 2
    assert second["recurring_findings"][0]["occurrences"] == 2
    stored = json.loads(history_path.read_text(encoding="utf-8"))
    assert stored[-1]["fingerprint"] == report["fingerprint"]


def test_feedback_rejects_wrong_schema(tmp_path: Path) -> None:
    with pytest.raises(QuasarError):
        QuasarFeedback(tmp_path / "history.json").observe({"engine": "other"})


def test_quasar_reports_truncation_only_when_more_files_exist(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("print('a')\n", encoding="utf-8")
    exact = QuasarEngine(tmp_path, max_files=1).run()
    assert exact["file_limit_reached"] is False
    (tmp_path / "b.py").write_text("print('b')\n", encoding="utf-8")
    truncated = QuasarEngine(tmp_path, max_files=1).run()
    assert truncated["file_limit_reached"] is True
