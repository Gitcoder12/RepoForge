"""Unit and fail-closed security tests for RepoForge's opt-in Docker OS sandbox."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest

from repoforge.sandbox import DockerSandbox, DockerSandboxConfig
from repoforge.testing import TestForge
from repoforge.validator import Validator


def test_docker_sandbox_builds_strict_hardened_flags(tmp_path: Path) -> None:
    repo = tmp_path / "target"
    repo.mkdir()
    sbx = DockerSandbox(
        DockerSandboxConfig(
            image="python:3.12-slim",
            memory="256m",
            cpus="0.5",
            pids_limit=64,
            timeout_seconds=30,
        )
    )
    cmd = sbx.build_command(repo, ["python", "-m", "pytest", "-q"], container_name="sbx-test")

    assert cmd[:4] == ["docker", "run", "--rm", "--name"]
    assert "--network=none" in cmd
    assert "--ipc=none" in cmd
    assert "--read-only" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges" in cmd
    assert "--ulimit" in cmd
    assert "nofile=256:256" in cmd
    assert "--pids-limit=64" in cmd
    assert "--memory=256m" in cmd
    assert "--cpus=0.5" in cmd
    assert "--user" in cmd
    assert "65534:65534" in cmd
    assert f"{repo.resolve()}:/workspace:ro" in cmd
    with pytest.raises(ValueError, match="safe strings"):
        sbx.build_command(repo, ["python\x00bad"])
    # Ensure no host secret env vars leak into docker args
    joined = " ".join(cmd)
    for sensitive in ("OPENAI_API_KEY", "GH_TOKEN", "AWS_SECRET", "ANTHROPIC_API_KEY"):
        assert sensitive not in joined


def test_docker_sandbox_rejects_invalid_config() -> None:
    with pytest.raises(ValueError, match="image"):
        DockerSandbox(DockerSandboxConfig(image="python:3.12; rm -rf /"))
    with pytest.raises(ValueError, match="pids_limit"):
        DockerSandbox(DockerSandboxConfig(pids_limit=2))


def test_testforge_and_validator_fail_closed_without_docker_sandbox(tmp_path: Path) -> None:
    repo = tmp_path / "sample"
    repo.mkdir()
    (repo / "test_ok.py").write_text("def test_one():\n    assert 1 == 1\n", encoding="utf-8")

    # Default (sandbox='none') MUST remain strictly blocked_unisolated.
    tf_default = TestForge(repo).run(execute=True)
    assert tf_default["status"] == "blocked_unisolated"

    val_default = asyncio.run(Validator(str(repo)).validate(run_tests=True))
    assert val_default["passed"] is False
    assert val_default["test_run"]["status"] == "blocked_unisolated"

    # Explicit sandbox='docker' MUST still fail closed when Docker daemon is unavailable.
    with patch.object(DockerSandbox, "is_available", return_value=(False, "docker daemon offline")):
        tf_docker = TestForge(repo).run(execute=True, sandbox="docker")
        assert tf_docker["status"] == "blocked_unisolated"
        assert "unavailable" in tf_docker["warning"].lower()

        val_docker = asyncio.run(Validator(str(repo)).validate(run_tests=True, sandbox="docker"))
        assert val_docker["passed"] is False
        assert val_docker["test_run"]["status"] == "blocked_unisolated"


def test_docker_sandbox_executes_when_available_mocked(tmp_path: Path) -> None:
    repo = tmp_path / "sample_ok"
    repo.mkdir()
    (repo / "test_ok.py").write_text("def test_one():\n    assert 1 == 1\n", encoding="utf-8")

    fake_result = {
        "status": "passed",
        "sandbox": "docker",
        "sandbox_available": True,
        "image": "python:3.12-slim",
        "return_code": 0,
        "duration_seconds": 0.4,
        "output": "1 passed in 0.05s",
        "command": ["python", "-m", "pytest", "-q", "-o", "cache_dir=/tmp/pytest_cache"],
    }
    with (
        patch.object(DockerSandbox, "is_available", return_value=(True, "docker 29.1.3")),
        patch.object(DockerSandbox, "run", return_value=fake_result),
    ):
        tf_res = TestForge(repo).run(execute=True, sandbox="docker")
        assert tf_res["status"] == "passed"
        assert tf_res["execution_is_sandboxed"] is True

        val_res = asyncio.run(Validator(str(repo)).validate(run_tests=True, sandbox="docker"))
        assert val_res["passed"] is True
        assert val_res["test_run"]["status"] == "passed"
