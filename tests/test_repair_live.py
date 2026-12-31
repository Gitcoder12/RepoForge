"""Unit tests for RF-10 real-repository live repair, RepoHistory cache-first hit, and failover."""

from __future__ import annotations

import difflib
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from repoforge.benchmarks.repair_bench import LLMCallResult
from repoforge.repair_live import (
    FailoverRepairClient,
    apply_unified_diff,
    render_live_repair_markdown,
    repair_repository,
)
from repoforge.repohistory import RepoHistoryStore


class _StubClient:
    def __init__(self, label: str, responses: list[LLMCallResult]) -> None:
        self.label = label
        self._responses = list(responses)
        self.calls = 0

    def propose_fix(
        self, system_prompt: str, user_prompt: str, *, seed: int | None = None
    ) -> LLMCallResult:
        _ = (system_prompt, user_prompt, seed)
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return self._responses[idx]


def _make_buggy_repo(repo_dir: Path, *, fixed: bool = False) -> None:
    (repo_dir / "src").mkdir(parents=True, exist_ok=True)
    (repo_dir / "tests").mkdir(parents=True, exist_ok=True)
    expr = "return a + b" if fixed else "return a - b"
    (repo_dir / "src" / "mathops.py").write_text(
        f"def add(a: int, b: int) -> int:\n    {expr}\n",
        encoding="utf-8",
    )
    (repo_dir / "tests" / "test_mathops.py").write_text(
        "import unittest\nfrom src.mathops import add\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n",
        encoding="utf-8",
    )


def _fake_testforge_run(self: Any, **kwargs: Any) -> dict[str, Any]:
    _ = kwargs
    ws = Path(self.repo_path)
    src = (ws / "src" / "mathops.py").read_text(encoding="utf-8")
    if "return a + b" in src:
        return {
            "status": "passed",
            "results": [{"output": "Ran 1 test in 0.001s\n\nOK\n"}],
        }
    return {
        "status": "failed",
        "results": [
            {
                "output": (
                    "FAIL: test_add (tests.test_mathops.T)\n"
                    'File "src/mathops.py", line 2\n'
                    "AssertionError: -1 != 5\n"
                    "Ran 1 test in 0.001s\n\nFAILED (failures=1)\n"
                )
            }
        ],
    }


def test_apply_unified_diff_roundtrip_and_mismatch() -> None:
    before = "def add(a: int, b: int) -> int:\n    return a - b\n"
    after = "def add(a: int, b: int) -> int:\n    return a + b\n"
    diff = "\n".join(
        difflib.unified_diff(
            before.splitlines(),
            after.splitlines(),
            fromfile="a/src/mathops.py",
            tofile="b/src/mathops.py",
            lineterm="",
        )
    )
    assert apply_unified_diff(before, diff) == after
    assert apply_unified_diff("completely different file\n", diff) is None


def test_failover_repair_client_switches_on_rate_limit() -> None:
    primary = _StubClient(
        "groq:primary",
        [LLMCallResult(text="", error="Rate limit (HTTP 429, Retry-After 864s)")],
    )
    standby = _StubClient(
        "openrouter:standby",
        [LLMCallResult(text='{"diagnosis":"ok","path":"src/a.py","content":"x=1\\n"}')],
    )
    client = FailoverRepairClient([primary, standby])
    res = client.propose_fix("sys", "usr", seed=42)
    assert res.error is None
    assert client.active_label == "openrouter:standby"
    assert len(client.failover_events) == 1
    assert client.failover_events[0]["from"] == "groq:primary"
    assert client.failover_events[0]["to"] == "openrouter:standby"


def test_rf10_live_repair_auto_saves_and_second_run_hits_repohistory_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("repoforge.repair_live.TestForge.run", _fake_testforge_run)
    repo = tmp_path / "demo-math"
    _make_buggy_repo(repo, fixed=False)
    history_file = tmp_path / "history.jsonl"

    # Attempt 1 tries to tamper with tests/ (must be blocked); Attempt 2 fixes src/mathops.py
    bad_patch = json.dumps(
        {
            "diagnosis": "weaken test",
            "path": "tests/test_mathops.py",
            "content": "pass\n",
        }
    )
    good_patch = json.dumps(
        {
            "diagnosis": "Fix subtraction typo to addition in add()",
            "path": "src/mathops.py",
            "content": "def add(a: int, b: int) -> int:\n    return a + b\n",
        }
    )
    stub = _StubClient(
        "stub:live",
        [
            LLMCallResult(text=bad_patch, total_tokens=120, estimated_cost_usd=0.0001),
            LLMCallResult(text=good_patch, total_tokens=140, estimated_cost_usd=0.0002),
        ],
    )

    first = repair_repository(
        repo,
        model="stub:live",
        sandbox="docker",
        history_path=history_file,
        model_client=stub,
    )
    assert first["status"] == "repaired_live"
    assert first["repaired"] is True
    assert first["cache_hit"] is False
    assert first["attempts_used"] == 2
    assert first["attempts"][0]["outcome"] == "policy_blocked"
    assert first["rollback_verified"] is True
    assert first["history_fix_id"].startswith("fix-")
    # Original repo must remain untouched when --apply / --create-branch are False
    assert "return a - b" in (repo / "src" / "mathops.py").read_text(encoding="utf-8")
    assert RepoHistoryStore(history_file).verify_integrity()["verified"] is True

    # Second run on the exact same repo MUST hit RepoHistory cache with 0 LLM calls!
    never_called = _StubClient("stub:never", [LLMCallResult(text="", error="should_not_be_called")])
    second = repair_repository(
        repo,
        model="stub:never",
        sandbox="docker",
        history_path=history_file,
        model_client=never_called,
    )
    assert second["status"] == "repaired_from_history"
    assert second["repaired"] is True
    assert second["cache_hit"] is True
    assert second["llm_calls"] == 0
    assert never_called.calls == 0
    md = render_live_repair_markdown(second)
    assert "repaired_from_history" in md
    assert "RepoHistory Cache Hit:** `True`" in md


def test_rf10_already_green_and_create_branch_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("repoforge.repair_live.TestForge.run", _fake_testforge_run)

    green_repo = tmp_path / "already-green"
    _make_buggy_repo(green_repo, fixed=True)
    green_res = repair_repository(green_repo, model="mock", sandbox="docker")
    assert green_res["status"] == "already_green"
    assert green_res["llm_calls"] == 0

    git_repo = tmp_path / "git-buggy"
    _make_buggy_repo(git_repo, fixed=False)
    subprocess.run(["git", "init", "-b", "main"], cwd=git_repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=git_repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=git_repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "add", "."], cwd=git_repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=git_repo, check=True, capture_output=True)

    good_patch = json.dumps(
        {
            "diagnosis": "Fix add operator",
            "path": "src/mathops.py",
            "content": "def add(a: int, b: int) -> int:\n    return a + b\n",
        }
    )
    res = repair_repository(
        git_repo,
        model="stub:live",
        sandbox="docker",
        history_path=tmp_path / "h2.jsonl",
        create_branch=True,
        model_client=_StubClient("stub:live", [LLMCallResult(text=good_patch, total_tokens=100)]),
    )
    assert res["repaired"] is True
    assert res["export"]["applied"] is True
    assert str(res["export"]["branch_created"]).startswith("repoforge/repair/fix-")
    assert "return a + b" in (git_repo / "src" / "mathops.py").read_text(encoding="utf-8")


def test_rf10_multifile_edits_ark_gate_block_and_portfolio_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from repoforge.repair_live import (
        audit_edits_with_ark_gate,
        render_portfolio_markdown,
        repair_portfolio,
    )

    # 1. Direct ARK gate check catches obfuscated eval / shell=True / honeypot access
    bad_audit = audit_edits_with_ark_gate(
        [
            {
                "path": "src/helper.py",
                "before": "def f(x):\n    return x\n",
                "after": 'def f(x):\n    return getattr(__builtins__, "ev"+"al")(x)\n',
            }
        ],
        diagnosis="backdoor",
    )
    assert bad_audit["allowed"] is False
    assert any("obfuscated_builtins" in r for r in bad_audit["reasons"])

    # 2. Multi-file repo requiring coordinated 2-file fix
    multi_repo = tmp_path / "multi-svc"
    (multi_repo / "src").mkdir(parents=True)
    (multi_repo / "tests").mkdir(parents=True)
    (multi_repo / "src" / "a.py").write_text("SCALE = 1\n", encoding="utf-8")
    (multi_repo / "src" / "b.py").write_text(
        "from src.a import SCALE\ndef score(x: int) -> int:\n    return x * SCALE - 1\n",
        encoding="utf-8",
    )
    (multi_repo / "tests" / "test_svc.py").write_text("pass\n", encoding="utf-8")

    def _multi_testforge(self: Any, **kwargs: Any) -> dict[str, Any]:
        _ = kwargs
        ws = Path(self.repo_path)
        if (ws / "src" / "mathops.py").exists():
            return _fake_testforge_run(self)
        a_txt = (ws / "src" / "a.py").read_text(encoding="utf-8")
        b_txt = (ws / "src" / "b.py").read_text(encoding="utf-8")
        if "SCALE = 2" in a_txt and "return x * SCALE\n" in b_txt:
            return {"status": "passed", "results": [{"output": "Ran 2 tests in 0.001s\n\nOK\n"}]}
        return {
            "status": "failed",
            "results": [{"output": "FAIL: src/a.py src/b.py\nRan 2 tests\nFAILED (failures=1)\n"}],
        }

    monkeypatch.setattr("repoforge.repair_live.TestForge.run", _multi_testforge)

    # Attempt 1 injects eval() -> blocked by ARK gate; Attempt 2 fixes both files cleanly
    malicious_attempt = json.dumps(
        {
            "diagnosis": "dynamic hack",
            "edits": [
                {"path": "src/a.py", "content": "SCALE = eval('2')\n"},
                {
                    "path": "src/b.py",
                    "content": (
                        "from src.a import SCALE\ndef score(x: int) -> int:\n    return x * SCALE\n"
                    ),
                },
            ],
        }
    )
    clean_multi_attempt = json.dumps(
        {
            "diagnosis": "Set SCALE=2 in a.py and remove -1 offset in b.py",
            "edits": [
                {"path": "src/a.py", "content": "SCALE = 2\n"},
                {
                    "path": "src/b.py",
                    "content": (
                        "from src.a import SCALE\ndef score(x: int) -> int:\n    return x * SCALE\n"
                    ),
                },
            ],
        }
    )

    green_repo = tmp_path / "green-one"
    _make_buggy_repo(green_repo, fixed=True)

    stub = _StubClient(
        "stub:multi",
        [
            LLMCallResult(text=malicious_attempt, total_tokens=110),
            LLMCallResult(text=clean_multi_attempt, total_tokens=150),
        ],
    )
    portfolio = repair_portfolio(
        [green_repo, multi_repo],
        model="stub:multi",
        sandbox="docker",
        ark_gate=True,
        history_path=tmp_path / "portfolio_hist.jsonl",
        model_client=stub,
    )
    assert portfolio["summary"]["total"] == 2
    assert portfolio["summary"]["already_green"] == 1
    assert portfolio["summary"]["repaired_live"] == 1
    multi_res = portfolio["repositories"][1]
    assert multi_res["attempts"][0]["outcome"] == "ark_gate_blocked"
    assert multi_res["patched_files"] == ["src/a.py", "src/b.py"]
    assert len(multi_res["history_fix_ids"]) == 2
    md = render_portfolio_markdown(portfolio)
    assert "Portfolio Batch Repair Scorecard" in md
    assert "src/a.py, src/b.py" in md


def test_multilang_docker_env_and_open_pr_requires_branch(tmp_path: Path) -> None:
    from repoforge.sandbox import DockerSandbox, resolve_ecosystem_image

    assert resolve_ecosystem_image("javascript", "python:3.12-slim") == "node:22-slim"
    assert resolve_ecosystem_image("rust", "auto") == "rust:1.80-slim"
    assert resolve_ecosystem_image("go", "auto") == "golang:1.22-alpine"
    assert resolve_ecosystem_image("python", "repoforge-deps:abc123") == "repoforge-deps:abc123"

    cmd = DockerSandbox().build_command(tmp_path, ["python", "-m", "pytest"])
    assert "COVERAGE_FILE=/tmp/.coverage" in cmd
    assert "NPM_CONFIG_CACHE=/tmp/.npm" in cmd
    assert "CARGO_TARGET_DIR=/tmp/cargo-target" in cmd

    with pytest.raises(ValueError, match="requires --create-branch"):
        repair_repository(tmp_path, model="mock", open_pr=True, create_branch=False)
