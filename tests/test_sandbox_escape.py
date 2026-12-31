"""ROADMAP #21: Sandbox Escape, Hardening Flags, Manifest Safety, and Zero-Fallback Tests."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from repoforge.benchmarks.repair_bench import LLMCallResult, RepairBenchCase, run_repair_benchmark
from repoforge.gvisor import GVisorSandbox
from repoforge.repair_live import repair_repository
from repoforge.repobox import RepoBox
from repoforge.sandbox import DockerSandbox, DockerSandboxConfig
from repoforge.testing import TestForge
from repoforge.validator import Validator


def _make_simple_python_repo(repo: Path) -> Path:
    (repo / "src").mkdir(parents=True, exist_ok=True)
    (repo / "tests").mkdir(parents=True, exist_ok=True)
    (repo / "src" / "app.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8"
    )
    (repo / "tests" / "test_app.py").write_text(
        "from src.app import add\ndef test_add():\n    assert add(1, 2) == 3\n",
        encoding="utf-8",
    )
    return repo


def test_docker_and_gvisor_enforce_all_hardening_flags_and_zero_host_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _make_simple_python_repo(tmp_path / "repo")
    # Inject synthetic secrets into host environment to verify ZERO leakage into container CLI args.
    secret_env = {
        "OPENAI_API_KEY": "sk-proj-secret1234567890abcdef",
        "GROQ_API_KEY": "gsk_secret1234567890abcdef",
        "DEEPSEEK_API_KEY": "sk-deepseek1234567890abcdef",
        "OPENROUTER_API_KEY": "sk-or-v1-secret1234567890abcdef",
        "GITHUB_TOKEN": "ghp_secret1234567890abcdef123456",
        "AWS_SECRET_ACCESS_KEY": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
    }
    for k, v in secret_env.items():
        monkeypatch.setenv(k, v)

    cfg = DockerSandboxConfig(
        image="python:3.12-slim",
        memory="256m",
        cpus="1.0",
        pids_limit=64,
        tmpfs_size="32m",
        timeout_seconds=30,
    )
    for cls, expect_runsc in ((DockerSandbox, False), (GVisorSandbox, True)):
        cmd = cls(cfg).build_command(repo, ["python", "-m", "pytest", "-q"], container_name="esc-1")
        assert "--network=none" in cmd
        assert "--ipc=none" in cmd
        assert "--read-only" in cmd
        assert "--cap-drop=ALL" in cmd
        assert "--security-opt=no-new-privileges" in cmd
        assert "--user" in cmd
        user_idx = cmd.index("--user")
        assert cmd[user_idx + 1] == "65534:65534"
        assert f"{repo.resolve()}:/workspace:ro" in cmd
        assert "--tmpfs" in cmd
        tmpfs_spec = cmd[cmd.index("--tmpfs") + 1]
        assert "/tmp:" in tmpfs_spec
        assert "noexec" in tmpfs_spec
        assert "nosuid" in tmpfs_spec
        assert "--pids-limit=64" in cmd
        assert "--memory=256m" in cmd
        assert "--cpus=1.0" in cmd
        assert ("--runtime=runsc" in cmd) is expect_runsc

        joined = " ".join(cmd)
        for env_key, env_val in secret_env.items():
            assert env_key not in joined
            assert env_val not in joined


def test_timeout_triggers_forced_container_cleanup(tmp_path: Path) -> None:
    repo = _make_simple_python_repo(tmp_path / "timeout_repo")
    calls: list[list[str]] = []

    def _fake_subprocess_run(
        cmd: list[str], *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        calls.append(list(cmd))
        if cmd[:2] == ["docker", "run"]:
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=5)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    sbx = DockerSandbox(DockerSandboxConfig(timeout_seconds=5))
    with (
        patch.object(DockerSandbox, "is_available", return_value=(True, "docker 29.0")),
        patch("repoforge.sandbox.subprocess.run", side_effect=_fake_subprocess_run),
    ):
        result = sbx.run(repo, ["python", "-c", "import time; time.sleep(60)"], timeout=5)

    assert result["status"] == "timed_out"
    assert len(calls) == 2
    assert calls[0][:2] == ["docker", "run"]
    container_name = calls[0][calls[0].index("--name") + 1]
    assert calls[1] == ["docker", "rm", "-f", container_name]


@pytest.mark.parametrize(
    "runtimes_json",
    [
        '{"runc":{"path":"runc"}}',
        '{"runsc":null}',
        '{"runsc":{}}',
        '{"runsc":{"path":""}}',
        "not-json",
    ],
)
def test_gvisor_rejects_missing_or_empty_runsc_entry(
    monkeypatch: pytest.MonkeyPatch, runtimes_json: str
) -> None:
    monkeypatch.setattr("repoforge.gvisor.shutil.which", lambda _: "/usr/bin/docker")
    monkeypatch.setattr(
        "repoforge.gvisor.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 0, stdout=runtimes_json, stderr=""
        ),
    )
    ok, _reason = GVisorSandbox.is_gvisor_available()
    assert ok is False


def test_gvisor_valid_runsc_avoids_redundant_docker_info_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _make_simple_python_repo(tmp_path / "gv_ok")
    info_calls: list[list[str]] = []
    run_calls: list[list[str]] = []

    def _fake_subprocess(
        cmd: list[str], *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        if len(cmd) >= 2 and cmd[1] == "info":
            info_calls.append(list(cmd))
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout='{"runc":{"path":"runc"},"runsc":{"path":"/usr/bin/runsc"}}',
                stderr="",
            )
        run_calls.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout="1 passed in 0.01s\n", stderr="")

    monkeypatch.setattr("repoforge.gvisor.shutil.which", lambda _: "/usr/bin/docker")
    monkeypatch.setattr(subprocess, "run", _fake_subprocess)

    res = GVisorSandbox().run(repo, ["python", "-m", "pytest", "-q"])
    assert res["status"] == "passed"
    assert res["sandbox"] == "gvisor"
    assert res["runtime"] == "runsc"
    assert res["fallback"] == "disabled"
    assert len(info_calls) == 1
    assert len(run_calls) == 1
    assert "--runtime=runsc" in run_calls[0]


def test_gvisor_zero_silent_fallback_end_to_end(tmp_path: Path) -> None:
    repo = _make_simple_python_repo(tmp_path / "gv_fail")
    box = RepoBox(tmp_path / "box")
    box.import_repo(repo, project_id="gv-proj")

    with (
        patch.object(
            GVisorSandbox, "is_gvisor_available", return_value=(False, "runsc not registered")
        ),
        patch.object(
            DockerSandbox, "is_available", return_value=(True, "docker 29.0 (runc available)")
        ),
        patch("repoforge.sandbox.subprocess.run") as docker_exec,
    ):
        # 1. Direct GVisorSandbox
        direct = GVisorSandbox().run(repo, ["python", "-m", "pytest"])
        assert direct["status"] == "blocked_unisolated"
        assert direct["fallback"] == "disabled"

        # 2. TestForge
        tf = TestForge(repo).run(execute=True, sandbox="gvisor")
        assert tf["status"] == "blocked_unisolated"
        assert tf["fallback"] == "disabled"

        # 3. Validator
        val = asyncio.run(Validator(str(repo)).validate(run_tests=True, sandbox="gvisor"))
        assert val["passed"] is False
        assert val["test_run"]["status"] == "blocked_unisolated"
        assert val["test_run"]["fallback"] == "disabled"

        # 4. RepoBox.verify_project
        vproj = box.verify_project("gv-proj", sandbox="gvisor")
        assert vproj["passed"] is False
        assert vproj["test_execution"]["status"] == "blocked_unisolated"

        # 5. repair_repository (RF-05/10)
        rep = repair_repository(repo, model="mock", sandbox="gvisor")
        assert rep["status"] == "baseline_blocked_unisolated"

        # 6. run_repair_benchmark (RF-09) fails fast with 0 LLM calls
        class _NeverCalledLLM:
            label = "stub:never"

            def propose_fix(self, *args: object, **kwargs: object) -> LLMCallResult:
                raise AssertionError("LLM must not be called when sandbox is blocked_unisolated")

        case = RepairBenchCase(
            case_id="gv-case",
            title="gvisor fail-closed",
            intended_tier="nail",
            expect_blocked=False,
            files={
                "src/a.py": "def f():\n    return 1\n",
                "tests/test_a.py": "from src.a import f\ndef test_f():\n    assert f() == 2\n",
            },
            mock_patch_file="src/a.py",
            mock_patched_content="def f():\n    return 2\n",
        )
        bench = run_repair_benchmark(
            sandbox="gvisor", model="stub:never", model_client=_NeverCalledLLM(), corpus=(case,)
        )
        assert bench["cases"][0]["before_status"] == "blocked_unisolated"
        assert bench["cases"][0]["attempts_used"] == 0
        assert bench["summary"]["llm_calls"] == 0
        assert bench["rollout_card"]["counts"]["blocked"] == 1

    # Crucially, Docker `run` (runc) was NEVER invoked anywhere!
    docker_calls = [
        c
        for c in docker_exec.call_args_list
        if c.args
        and isinstance(c.args[0], (list, tuple))
        and c.args[0]
        and "docker" in str(c.args[0][0]).lower()
    ]
    assert docker_calls == []


@pytest.mark.parametrize(
    "filename,content",
    [
        ("requirements.txt", "--index-url https://evil.example/simple\nrequests==2.32.0\n"),
        ("requirements.txt", "--extra-index-url https://evil.example/simple\n"),
        ("requirements.txt", "--find-links /tmp/wheels\n"),
        ("requirements.txt", "-f https://evil.example/wheels\n"),
        ("requirements.txt", "-e .\n"),
        ("requirements.txt", "--editable git+https://github.com/evil/pkg.git\n"),
        ("requirements.txt", "git+https://github.com/evil/pkg.git\n"),
        ("requirements.txt", "https://evil.example/evil-1.0.tar.gz\n"),
        ("requirements.txt", "http://evil.example/evil-1.0.whl\n"),
        ("requirements.txt", "/etc/passwd\n"),
        ("requirements.txt", "../local_pkg\n"),
        (
            "pyproject.toml",
            '[project]\nname = "bad"\nversion = "0.1.0"\ndependencies = ["evil @ git+https://evil.example/a.git"]\n',
        ),
        (
            "pyproject.toml",
            '[project]\nname = "bad"\nversion = "0.1.0"\n'
            "[project.optional-dependencies]\n"
            'dev = ["evil @ file:///tmp/evil"]\n',
        ),
    ],
)
def test_prepare_dependency_image_rejects_dangerous_manifests_before_docker_build(
    tmp_path: Path, filename: str, content: str
) -> None:
    repo = tmp_path / "untrusted"
    repo.mkdir()
    (repo / filename).write_text(content, encoding="utf-8")

    with (
        patch.object(DockerSandbox, "is_available", return_value=(True, "docker 29.0")),
        patch("repoforge.sandbox.subprocess.run") as mock_subproc,
    ):
        with pytest.raises(ValueError, match="Unsafe dependency manifest"):
            DockerSandbox.prepare_dependency_image(repo)
        mock_subproc.assert_not_called()
