"""Regression tests for target repository resolution, RepoBox CLI bridge, and CLI fixes."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.repobox import RepoBox


def _create_sample_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "README.md").write_text("# Demo Repo\n", encoding="utf-8")
    (path / "app.py").write_text("def greet() -> str:\n    return 'hi'\n", encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "command",
    [
        ["forge", "https://github.com/owner/repo", "add tests"],
        ["blacksmith", "https://github.com/owner/repo"],
        ["box", "import", "https://github.com/owner/repo"],
        ["blacksmith", "git@github.com:owner/repo.git"],
        ["validate", "owner/repo"],
    ],
)
def test_remote_url_and_shorthand_return_exit_2_with_clone_and_import_guidance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: list[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("REPOFORGE_BOX_DIR", str(tmp_path / "box"))
    runner = CliRunner()

    result = runner.invoke(app, command)

    assert result.exit_code == 2, result.output
    assert "git clone" in result.output
    assert "repoforge box import" in result.output


def test_box_target_prefix_resolves_across_cli_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    box_dir = tmp_path / "box"
    src = _create_sample_repo(tmp_path / "demo_repo")
    RepoBox(box_dir).import_repo(src, project_id="demo-app")
    expected_ws = RepoBox(box_dir).workspace_path("demo-app")

    monkeypatch.setenv("REPOFORGE_BOX_DIR", str(box_dir))
    runner = CliRunner()

    # blacksmith via REPOFORGE_BOX_DIR
    bs_res = runner.invoke(app, ["blacksmith", "box:demo-app"])
    assert bs_res.exit_code == 0, bs_res.output
    assert json.loads(bs_res.stdout)["before"]["path"] == str(expected_ws)

    # validate via box:demo-app (also verifies updated skipped-tests message)
    val_res = runner.invoke(app, ["validate", "box:demo-app"])
    assert val_res.exit_code == 0, val_res.output
    assert "Static validation passed." in val_res.output
    assert (
        "Target tests were not executed. "
        "Use --run-tests --sandbox docker to run tests in an isolated container."
    ) in val_res.output

    # forge (read-only plan_only) via box:demo-app
    forge_res = runner.invoke(app, ["forge", "box:demo-app", "review app.py"])
    assert forge_res.exit_code == 0, forge_res.output
    forge_payload = json.loads(forge_res.stdout)
    assert forge_payload["status"] == "plan_only"
    assert forge_payload["repository"] == str(expected_ws)

    # test, upgrade, and index via explicit --box-dir
    monkeypatch.delenv("REPOFORGE_BOX_DIR", raising=False)
    test_res = runner.invoke(app, ["test", "box:demo-app", "--box-dir", str(box_dir)])
    assert test_res.exit_code == 0, test_res.output

    upg_res = runner.invoke(app, ["upgrade", "box:demo-app", "--box-dir", str(box_dir)])
    assert upg_res.exit_code == 0, upg_res.output

    idx_out = tmp_path / "dict.json"
    idx_res = runner.invoke(
        app,
        ["index", "box:demo-app", "--output", str(idx_out), "--box-dir", str(box_dir)],
    )
    assert idx_res.exit_code == 0, idx_res.output
    assert idx_out.is_file()


def test_missing_path_matching_repobox_id_suggests_box_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    box_dir = tmp_path / "box"
    src = _create_sample_repo(tmp_path / "source_repo")
    RepoBox(box_dir).import_repo(src, project_id="my-service")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("REPOFORGE_BOX_DIR", str(box_dir))
    runner = CliRunner()

    result = runner.invoke(app, ["blacksmith", "my-service"])

    assert result.exit_code == 2, result.output
    assert "box:my-service" in result.output
    assert "repoforge box inspect my-service" in result.output


def test_missing_local_directory_explains_local_path_and_box_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("REPOFORGE_BOX_DIR", str(tmp_path / "box"))
    runner = CliRunner()

    result = runner.invoke(app, ["validate", str(tmp_path / "does-not-exist")])

    assert result.exit_code == 2, result.output
    assert "repoforge box import" in result.output
    assert "box:<project_id>" in result.output


def test_box_list_includes_box_dir_and_empty_hint(tmp_path: Path) -> None:
    box_dir = tmp_path / "empty_box"
    runner = CliRunner()

    empty_res = runner.invoke(app, ["box", "list", "--box-dir", str(box_dir)])
    assert empty_res.exit_code == 0, empty_res.output
    empty_payload = json.loads(empty_res.stdout)
    assert empty_payload["box_dir"] == str(box_dir.resolve())
    assert empty_payload["projects"] == []
    assert empty_payload["count"] == 0
    assert (
        empty_payload["hint"]
        == "Import a local repository with: repoforge box import /path/to/repo --id my-repo"
    )

    src = _create_sample_repo(tmp_path / "repo_one")
    RepoBox(box_dir).import_repo(src, project_id="repo-one")

    non_empty_res = runner.invoke(app, ["box", "list", "--box-dir", str(box_dir)])
    assert non_empty_res.exit_code == 0, non_empty_res.output
    non_empty_payload = json.loads(non_empty_res.stdout)
    assert non_empty_payload["box_dir"] == str(box_dir.resolve())
    assert non_empty_payload["count"] == 1
    assert "hint" not in non_empty_payload


def test_box_import_folder_with_spaces_hints_id_and_succeeds_with_id(tmp_path: Path) -> None:
    box_dir = tmp_path / "box"
    spaced_dir = _create_sample_repo(tmp_path / "My Spaced Repo")
    runner = CliRunner()

    failed = runner.invoke(app, ["box", "import", str(spaced_dir), "--box-dir", str(box_dir)])
    assert failed.exit_code == 2, failed.output
    assert "Pass --id <safe-name> (for example: --id my-repo)" in failed.output

    succeeded = runner.invoke(
        app,
        ["box", "import", str(spaced_dir), "--id", "my-spaced-repo", "--box-dir", str(box_dir)],
    )
    assert succeeded.exit_code == 0, succeeded.output
    assert json.loads(succeeded.stdout)["project_id"] == "my-spaced-repo"


def test_forge_loads_environment_provider_config_from_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _create_sample_repo(tmp_path / "repo")
    providers_cfg = tmp_path / "providers.json"
    providers_cfg.write_text("[]\n", encoding="utf-8")
    (tmp_path / ".env").write_text(
        f"REPOFORGE_PROVIDER_CONFIG={providers_cfg}\nOPENAI_API_KEY=must-not-load\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("REPOFORGE_PROVIDER_CONFIG", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    runner = CliRunner()
    result = runner.invoke(app, ["forge", str(repo), "inspect project"])

    assert result.exit_code == 0, result.output
    assert os.environ.get("REPOFORGE_PROVIDER_CONFIG") == str(providers_cfg)
    assert "OPENAI_API_KEY" not in os.environ
    monkeypatch.delenv("REPOFORGE_PROVIDER_CONFIG", raising=False)


def test_cli_help_documents_box_targets_and_truthful_forge_run_tests() -> None:
    runner = CliRunner()

    def _norm(args: list[str]) -> str:
        res = runner.invoke(
            app,
            args,
            env={"NO_COLOR": "1", "TERM": "dumb", "COLUMNS": "200"},
        )
        assert res.exit_code == 0, res.output
        clean = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", res.output)
        return " ".join(clean.replace("│", " ").split())

    for args in (
        ["--help"],
        ["box", "--help"],
        ["box", "import", "--help"],
        ["forge", "--help"],
        ["blacksmith", "--help"],
        ["validate", "--help"],
        ["test", "--help"],
        ["upgrade", "--help"],
        ["index", "--help"],
    ):
        rendered = _norm(args)
        assert "box:<project_id>" in rendered, args
        assert "REPOFORGE_BOX_DIR" in rendered, args

    forge_help = _norm(["forge", "--help"]).lower()
    assert "disabled in forge" in forge_help
    assert "sandbox docker" in forge_help
