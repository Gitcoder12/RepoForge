"""Tests for RepoForge `create` repository scaffolder."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.scaffolder import VALID_TEMPLATES, scaffold_repository
from repoforge.validator import Validator


@pytest.mark.parametrize("template", VALID_TEMPLATES)
def test_scaffold_repository_creates_valid_project_passing_static_validator(
    tmp_path: Path, template: str
) -> None:
    result = scaffold_repository(
        f"demo-{template}",
        tmp_path,
        template=template,
        description=f"Sample {template} repository",
    )
    created_root = Path(result["path"])
    assert (created_root / "pyproject.toml").is_file()
    assert (created_root / ".github" / "workflows" / "ci.yml").is_file()
    assert (created_root / "README.md").is_file()

    validation = asyncio.run(Validator(str(created_root)).validate(run_tests=False))
    assert validation["passed"] is True


def test_scaffold_rejects_traversal_and_nonempty_existing_dir(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="project_name"):
        scaffold_repository("../escape", tmp_path)

    existing = tmp_path / "already-here"
    existing.mkdir()
    (existing / "keep.txt").write_text("do not overwrite", encoding="utf-8")
    with pytest.raises(FileExistsError):
        scaffold_repository("already-here", tmp_path)


def test_create_cli_outputs_json_manifest(tmp_path: Path) -> None:
    res = CliRunner().invoke(
        app,
        ["create", "my-cli", "--output", str(tmp_path), "--template", "cli-tool"],
    )
    assert res.exit_code == 0, res.output
    payload = json.loads(res.stdout)
    assert payload["package_name"] == "my_cli"
    assert "src/my_cli/cli.py" in payload["created_files"]
