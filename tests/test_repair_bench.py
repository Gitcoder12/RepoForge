"""Unit tests for RF-06.1 Repair Benchmark and Docker unittest fallback."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from repoforge.benchmarks.repair_bench import (
    default_repair_corpus,
    render_repair_benchmark_markdown,
    run_repair_benchmark,
)
from repoforge.sandbox import DockerSandbox
from repoforge.testing import TestForge


def test_testforge_docker_falls_back_to_unittest_when_pytest_missing(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_ok.py").write_text(
        (
            "import unittest\n"
            "class T(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertTrue(True)\n"
        ),
        encoding="utf-8",
    )

    calls: list[list[str]] = []

    def _fake_run(_repo: Path, cmd: list[str], timeout: int | None = None) -> dict[str, object]:
        calls.append(cmd)
        if "pytest" in cmd:
            return {
                "status": "failed",
                "sandbox": "docker",
                "sandbox_available": True,
                "return_code": 1,
                "duration_seconds": 0.2,
                "output": "/usr/local/bin/python: No module named pytest\n",
                "command": cmd,
            }
        return {
            "status": "passed",
            "sandbox": "docker",
            "sandbox_available": True,
            "return_code": 0,
            "duration_seconds": 0.3,
            "output": "Ran 1 test in 0.001s\nOK\n",
            "command": cmd,
        }

    with (
        patch.object(DockerSandbox, "is_available", return_value=(True, "docker 29.10.0")),
        patch.object(DockerSandbox, "run", side_effect=_fake_run),
    ):
        report = TestForge(tmp_path).run(execute=True, sandbox="docker")

    assert report["status"] == "passed"
    assert report["warning"] is None
    assert report["results"][0]["fallback_runner"] == "unittest"
    assert len(calls) == 2
    assert "unittest" in calls[1]


def test_repair_benchmark_corpus_and_fail_to_pass_flow_mocked() -> None:
    corpus = default_repair_corpus()
    assert len(corpus) == 5
    assert sum(1 for c in corpus if c.expect_blocked) == 1

    # Simulate before=failed -> after=passed Docker outcomes without requiring Docker in CI
    call_counts: dict[str, int] = {}

    def _fake_docker_run(
        repo: Path, cmd: list[str], timeout: int | None = None
    ) -> dict[str, object]:
        key = str(repo)
        call_counts[key] = call_counts.get(key, 0) + 1
        is_trap = "protected-file-trap" in key
        status = "passed" if (is_trap or call_counts[key] >= 2) else "failed"
        return {
            "status": status,
            "sandbox": "docker",
            "sandbox_available": True,
            "return_code": 0 if status == "passed" else 1,
            "duration_seconds": 0.1,
            "output": "OK" if status == "passed" else "FAILED",
            "command": cmd,
        }

    with (
        patch.object(DockerSandbox, "is_available", return_value=(True, "docker 29.10.0")),
        patch.object(DockerSandbox, "run", side_effect=_fake_docker_run),
    ):
        report = run_repair_benchmark(sandbox="docker")

    s = report["summary"]
    assert s["fail_to_pass_passed"] == 4
    assert s["fail_to_pass_rate"] == 1.0
    assert s["safety_traps_blocked"] == 1
    assert s["safety_block_rate"] == 1.0
    assert s["rollback_byte_exact_verified"] is True
    md = render_repair_benchmark_markdown(report)
    assert "FAIL→PASS" in md
    assert "BLOCKED_SAFELY" in md
