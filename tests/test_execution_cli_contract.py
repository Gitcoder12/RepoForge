"""CLI contracts for fail-closed target test execution."""

from __future__ import annotations

from typer.testing import CliRunner

from repoforge.cli import app

runner = CliRunner()


def test_test_command_reports_blocked_execution_and_exits_nonzero(tmp_path):
    result = runner.invoke(app, ["test", str(tmp_path), "--execute"])

    assert result.exit_code == 1
    assert '"status": "blocked_unisolated"' in result.stdout
    assert "No repository-controlled command was started" in result.stdout


def test_validate_command_reports_blocked_execution_and_exits_nonzero(tmp_path):
    (tmp_path / "safe.py").write_text("VALUE = 1\n", encoding="utf-8")

    result = runner.invoke(app, ["validate", str(tmp_path), "--run-tests"])

    assert result.exit_code == 1
    combined_output = result.output + getattr(result, "stderr", "")
    assert "Validation failed: test_execution_blocked" in combined_output
    assert "Target test execution blocked:" in combined_output
