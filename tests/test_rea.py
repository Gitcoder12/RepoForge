import json

import pytest
from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.rea import build_sparse_clone_plan, reverse_engineer_repo


def test_build_sparse_clone_plan_validates_inputs_and_enforces_repair_branch():
    plan = build_sparse_clone_plan(
        "https://github.com/Gitcoder12/TokenBurst",
        ["src/tokenizer.cpp", "cuda/kernels.cu"],
        task_slug="bpe-heap-fix",
    )
    assert plan["mode"] == "plan_only"
    assert plan["repair_branch"] == "repoforge/repair/bpe-heap-fix"
    assert plan["sparse_paths"] == ["src", "cuda"]
    assert any("--filter=blob:none" in cmd for cmd in plan["commands"])
    assert any("sparse-checkout set src cuda" in cmd for cmd in plan["commands"])

    with pytest.raises(ValueError):
        build_sparse_clone_plan("http://insecure.example/repo", ["src"])
    with pytest.raises(ValueError):
        build_sparse_clone_plan("https://github.com/o/r", ["../escape"])
    with pytest.raises(ValueError):
        build_sparse_clone_plan("https://github.com/o/r", ["src"], task_slug="bad/branch")


def test_reverse_engineer_repo_extracts_surfaces_hubs_and_class(tmp_path):
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
    src = tmp_path / "src"
    src.mkdir()
    (src / "core.py").write_text(
        'import os\nKEY = os.getenv("DEMO_API_KEY")\nURL = "https://api.example.org/v1"\n'
        "def compute(x):\n    return x + 1\n",
        encoding="utf-8",
    )
    (src / "cli.py").write_text(
        'import subprocess\nfrom core import compute\n@app.command("run")\n'
        'def run_cmd():\n    subprocess.run(["echo", "ok"])\n    return compute(1)\n',
        encoding="utf-8",
    )

    report = reverse_engineer_repo(
        tmp_path,
        sparse_url="https://github.com/example/demo",
    )
    assert report["mode"] == "read_only_defensive_re"
    assert "src/cli.py" in report["surfaces"]["entry_points"]
    assert any(c["command"] == "run" for c in report["surfaces"]["cli_commands"])
    assert any(e["name"] == "DEMO_API_KEY" for e in report["surfaces"]["env_vars"])
    assert any(h["host"] == "api.example.org" for h in report["surfaces"]["external_hosts"])
    assert "src/cli.py" in report["surfaces"]["process_hotspots"]
    assert report["sparse_clone_plan"]["repair_branch"].startswith("repoforge/repair/")


def test_rea_cli_runs_on_local_repo(tmp_path):
    (tmp_path / "main.py").write_text('print("hello")\n', encoding="utf-8")
    result = CliRunner().invoke(app, ["rea", str(tmp_path)])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["repository"] == tmp_path.name
    assert "main.py" in data["surfaces"]["entry_points"]
