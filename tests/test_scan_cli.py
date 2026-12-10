import json

from typer.testing import CliRunner

from repoforge.cli import app


def test_scan_command_reports_repository_hygiene(tmp_path) -> None:
    (tmp_path / "README.md").write_text("# Example\\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[project]\\nname='example'\\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("__pycache__/\\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_example.py").write_text("def test_ok(): pass\\n", encoding="utf-8")

    result = CliRunner().invoke(app, ["scan", str(tmp_path)])

    assert result.exit_code == 0
    assert "RepoForge scan: " in result.stdout
    assert "Files inspected: 4" in result.stdout
    assert "Repository hygiene:" in result.stdout
    assert "not a code-quality or security certification" in result.stdout


def test_scan_command_writes_optional_json_report(tmp_path) -> None:
    (tmp_path / "README.md").write_text("# Example\\n", encoding="utf-8")
    output = tmp_path.parent / "repoforge-scan-report.json"

    result = CliRunner().invoke(
        app,
        ["scan", str(tmp_path), "--output", str(output)],
    )

    assert result.exit_code == 0
    assert "JSON report:" in result.stdout
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["name"] == tmp_path.name
    assert report["rank"]["maximum"] == 100
    assert report["scan_incomplete"] is False


def test_scan_command_help_is_available() -> None:
    result = CliRunner().invoke(app, ["scan", "--help"])

    assert result.exit_code == 0
    assert "--max-files" in result.stdout
    assert "--output" in result.stdout
