"""Regression tests for fail-closed Docker test execution."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from repoforge.sandbox import DockerSandbox
from repoforge.testing import TestForge


def _python_test_repo(path: Path) -> Path:
    tests = path / "tests"
    tests.mkdir()
    (tests / "test_sample.py").write_text(
        "def test_sample():\n    assert True\n", encoding="utf-8"
    )
    return path


def test_docker_unavailable_blocks_before_starting_any_target_command(tmp_path: Path) -> None:
    repo = _python_test_repo(tmp_path)

    with (
        patch.object(DockerSandbox, "is_available", return_value=(False, "docker daemon offline")),
        patch.object(DockerSandbox, "run") as docker_run,
    ):
        report = TestForge(repo).run(execute=True, sandbox="docker")

    assert report["status"] == "blocked_unisolated"
    assert report["execution_blocked"] is True
    assert "docker daemon offline" in report["warning"]
    docker_run.assert_not_called()


def test_missing_pytest_does_not_fall_back_to_unittest(tmp_path: Path) -> None:
    repo = _python_test_repo(tmp_path)
    failure = {
        "status": "failed",
        "sandbox": "docker",
        "sandbox_available": True,
        "return_code": 1,
        "output": "/usr/local/bin/python: No module named pytest",
        "command": ["python", "-m", "pytest", "-q"],
    }

    with (
        patch.object(DockerSandbox, "is_available", return_value=(True, "docker 29.1")),
        patch.object(DockerSandbox, "run", return_value=failure) as docker_run,
    ):
        report = TestForge(repo).run(execute=True, sandbox="docker")

    assert report["status"] == "failed"
    assert len(report["results"]) == 1
    assert report["results"][0]["command"] == failure["command"]
    assert "fallback_runner" not in report["results"][0]
    docker_run.assert_called_once()
