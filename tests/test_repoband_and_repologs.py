import json

import pytest
from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.repoband import evaluate_bandaid, infer_actual_tier, inspect_repo_band
from repoforge.repologs import (
    load_events,
    record_event,
    sanitize_log_text,
    summarize_logs_for_upgrades,
)


def test_repoband_allows_proportional_nail_fix_and_blocks_amputation():
    nail_ok = evaluate_bandaid(
        "systems_native",
        "nail",
        [{"path": "src/tokenizer.cpp", "lines_added": 4, "lines_removed": 2}],
        task_slug="utf8-bounds",
    )
    assert nail_ok["verdict"] == "allowed"
    assert nail_ok["actual_tier"] == "nail"
    assert nail_ok["repair_branch"] == "repoforge/repair/utf8-bounds"
    assert "| `src/tokenizer.cpp` | +4 | -2 | 6 | no |" in nail_ok["change_table_markdown"]

    # Don't amputate for a stuck nail!
    overkill = evaluate_bandaid(
        "systems_native",
        "nail",
        [
            {"path": "src/a.cpp", "lines_added": 180, "lines_removed": 90},
            {"path": "src/b.cpp", "lines_added": 120, "lines_removed": 60},
            {"path": "src/c.cpp", "lines_added": 50, "lines_removed": 20},
        ],
    )
    assert overkill["verdict"] == "blocked_overkill"
    assert overkill["actual_tier"] == "amputation"


def test_repoband_blocks_protected_file_on_low_tier():
    blocked = evaluate_bandaid(
        "systems_native",
        "nail",
        [{"path": "CMakeLists.txt", "lines_added": 2, "lines_removed": 1}],
    )
    assert blocked["verdict"] == "blocked_protected_file"
    assert blocked["protected_hits"] == ["CMakeLists.txt"]

    with pytest.raises(ValueError):
        evaluate_bandaid("general_repo", "invalid_tier", [])


def test_infer_actual_tier_boundaries():
    assert infer_actual_tier(1, 5) == "nail"
    assert infer_actual_tier(2, 20) == "nail"
    assert infer_actual_tier(3, 80) == "splinter"
    assert infer_actual_tier(8, 300) == "fracture"
    assert infer_actual_tier(12, 50) == "amputation"
    assert infer_actual_tier(1, 500) == "amputation"


def test_repologs_redacts_secrets_and_summarizes_upgrades(tmp_path):
    secret_text = "Auth failed: Bearer eyJhbGciOiJIUzI1NiJ9.token123 ghp_AbCdEfGhIjKlMnOpQrStUvWx"
    cleaned = sanitize_log_text(secret_text)
    assert "ghp_" not in cleaned
    assert "eyJhbGci" not in cleaned
    assert "[REDACTED" in cleaned

    log_file = tmp_path / "events.jsonl"
    record_event(
        "rea",
        status="ok",
        repo_name="ARK",
        repo_class="ml_research",
        duration_ms=42.5,
        log_path=log_file,
    )
    record_event(
        "band",
        status="blocked",
        repo_name="TokenBurst",
        repo_class="systems_native",
        duration_ms=15.0,
        error_type="blocked_overkill",
        error_message="token=supersecretvalue123 caused overflow",
        metadata={"api_key": "sk-1234567890abcdef"},
        log_path=log_file,
    )
    # Append one corrupt line to ensure resilient loading
    with log_file.open("a", encoding="utf-8") as handle:
        handle.write("{corrupt-json\n")

    loaded = load_events(log_file)
    assert loaded["malformed_lines"] == 1
    assert len(loaded["events"]) == 2
    assert "supersecretvalue123" not in (loaded["events"][1]["error_message"] or "")
    assert loaded["events"][1]["metadata"]["api_key"] == "[REDACTED]"

    summary = summarize_logs_for_upgrades(loaded["events"])
    assert summary["total_events"] == 2
    assert summary["status_counts"] == {"blocked": 1, "ok": 1}
    assert len(summary["upgrade_recommendations"]) == 1
    assert summary["upgrade_recommendations"][0]["error_type"] == "blocked_overkill"


def test_band_and_logs_cli_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setenv("REPOFORGE_LOG_DIR", str(tmp_path / "logs"))
    repo = tmp_path / "mini"
    repo.mkdir()
    (repo / "main.py").write_text("print('hi')\n", encoding="utf-8")

    res_band = CliRunner().invoke(app, ["band", str(repo), "--tier", "nail"])
    assert res_band.exit_code == 0, res_band.output
    data = json.loads(res_band.output)
    assert data["evaluation"]["verdict"] == "allowed"

    res_logs = CliRunner().invoke(app, ["logs"])
    assert res_logs.exit_code == 0, res_logs.output
    logs_data = json.loads(res_logs.output)
    assert logs_data["summary"]["total_events"] >= 1
    assert logs_data["summary"]["status_counts"].get("ok", 0) >= 1


def test_inspect_repo_band_on_clean_dir(tmp_path):
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    out = inspect_repo_band(tmp_path, intended_tier="nail")
    assert out["repo_class"] == "web_app"
    assert out["diff_status"] == "clean_or_no_git"
