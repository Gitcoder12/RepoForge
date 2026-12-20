"""CLI coverage for the five bounded iteration primitives."""

import json

from typer.testing import CliRunner

from repoforge.cli import app

runner = CliRunner()


def test_cycle_rotate_command_uses_requested_order() -> None:
    result = runner.invoke(
        app,
        [
            "cycle",
            "rotate",
            "--strategy",
            "static",
            "--strategy",
            "security",
            "--count",
            "3",
        ],
    )

    assert result.exit_code == 0
    assert json.loads(result.stdout)["sequence"] == ["static", "security", "static"]


def test_cycle_revolve_command_ranks_candidates_by_goal() -> None:
    result = runner.invoke(
        app,
        [
            "cycle",
            "revolve",
            "--goal",
            "security scanner",
            "docs overview",
            "security policy",
            "security scanner",
        ],
    )

    assert result.exit_code == 0
    assert json.loads(result.stdout)["items"] == [
        "security scanner",
        "security policy",
        "docs overview",
    ]


def test_cycle_sweep_command_reports_bounded_inventory(tmp_path) -> None:
    (tmp_path / "a.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("value = 2\n", encoding="utf-8")

    result = runner.invoke(app, ["cycle", "sweep", str(tmp_path), "--max-files", "2"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["operation"] == "SWEEP"
    assert payload["paths"] == ["a.py", "b.py"]
    assert payload["truncated"] is False


def test_cycle_run_command_stops_early_and_respects_budget() -> None:
    result = runner.invoke(
        app,
        [
            "cycle",
            "run",
            "--start",
            "0",
            "--increment",
            "2",
            "--max-cycles",
            "5",
            "--stop-at",
            "4",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["state"] == 4
    assert payload["iterations"] == 2
    assert payload["stopped_early"] is True


def test_cycle_recycle_reuses_only_valid_cached_evidence() -> None:
    result = runner.invoke(
        app,
        [
            "cycle",
            "recycle",
            "--key",
            "audit",
            "--candidate-json",
            '{"passed": false}',
            "--cache-json",
            '{"audit": {"passed": true}}',
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["reused"] is True
    assert payload["value"] == {"passed": True}
    assert payload["cache"]["audit"] == {"passed": True}


def test_cycle_recycle_rejects_invalid_new_evidence() -> None:
    result = runner.invoke(
        app,
        [
            "cycle",
            "recycle",
            "--key",
            "audit",
            "--candidate-json",
            '{"passed": false}',
        ],
    )

    assert result.exit_code == 1
    payload = json.loads(result.stdout)
    assert payload["accepted"] is False
    assert payload["cache"] == {}


def test_cycle_help_exposes_all_five_operations() -> None:
    result = runner.invoke(app, ["cycle", "--help"])

    assert result.exit_code == 0
    for command in ("rotate", "revolve", "sweep", "run", "recycle"):
        assert command in result.stdout
