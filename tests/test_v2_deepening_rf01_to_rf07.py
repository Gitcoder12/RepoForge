"""Focused unit, security, and regression tests for v2.0.0 deepening across RF-01 through RF-07."""

from __future__ import annotations

import ast
import asyncio
import io
import json
import subprocess
from pathlib import Path
from typing import Any, AsyncGenerator
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from repoforge import repo_inventory
from repoforge.audit_contract import (
    append_audit_record,
    build_audit_record,
    verify_audit_ledger,
)
from repoforge.base import BaseProvider
from repoforge.forge import ForgeWorkflow
from repoforge.mcp_graph import (
    _get_cached_graph,
    benchmark_mcp_graph,
    clear_graph_cache,
    graph_hubs,
    graph_neighbors,
    graph_search,
)
from repoforge.model_routing import ModelBenchmark, TaskSpec
from repoforge.plan_digest import (
    build_approval_receipt,
    compute_file_sha256,
    compute_plan_digest,
    verify_approval_receipt,
    verify_plan_approval,
)
from repoforge.policy import PolicyEngine
from repoforge.prompt_library.library import (
    BenchmarkProbe,
    PromptIntegrityError,
    PromptLibrary,
    PromptLibraryError,
    PromptTemplate,
)
from repoforge.rea import build_sparse_clone_plan
from repoforge.repair_live import (
    _export_verified_edits,
    _try_history_cache_repair,
    repair_repository,
    verify_live_repair_ledger,
)
from repoforge.repo_feed import _normalize_https_url, render_repo_feed_markdown
from repoforge.repoband import _is_protected, collect_git_numstat
from repoforge.repobox import RepoBox
from repoforge.repohistory import RepoHistoryStore
from repoforge.repologs import record_event
from repoforge.reponet import RepoNetEngine, check_license_compatibility
from repoforge.security.crucible import Crucible
from repoforge.security.warden import Warden
from repoforge.validator import ThreatVisitor

# --- RF-01 (Discover) ---


def test_rf01_prompt_template_prevents_chained_placeholder_injection() -> None:
    tmpl = PromptTemplate(
        id="test.chained-inject",
        version="1.0",
        title="Chained Injection Test",
        category="safety",
        consumers=("RepoForge",),
        description="Checks single-pass rendering",
        system_prompt="Repo={repo_name}; Secret={secret_var}",
        variables=("repo_name", "secret_var"),
        safety_invariants=("no_chained_expansion",),
        license="MIT",
        benchmark_probe=BenchmarkProbe(user_prompt="ping"),
    )
    rendered = tmpl.render(repo_name="{secret_var}", secret_var="TOP_SECRET")
    assert rendered == "Repo={secret_var}; Secret=TOP_SECRET"


def test_rf01_prompt_library_load_wraps_missing_keys_and_verifies_pinned_sha(
    tmp_path: Path,
) -> None:
    missing_key_catalog = tmp_path / "missing.json"
    missing_key_catalog.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "prompts": [
                    {
                        "id": "demo.missing-title",
                        "version": "1.0",
                        "category": "coding",
                        "system_prompt": "hello",
                        "benchmark_probe": {"user_prompt": "hi"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(PromptLibraryError, match="missing required key"):
        PromptLibrary.load_from_path(missing_key_catalog)

    bad_sha_catalog = tmp_path / "bad_sha.json"
    bad_sha_catalog.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "prompts": [
                    {
                        "id": "demo.bad-sha",
                        "version": "1.0",
                        "title": "Bad SHA",
                        "category": "coding",
                        "system_prompt": "hello world",
                        "sha256": "0" * 64,
                        "benchmark_probe": {"user_prompt": "hi"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(PromptIntegrityError, match="Pinned SHA-256 mismatch"):
        PromptLibrary.load_from_path(bad_sha_catalog)


def test_rf01_repo_inventory_bounds_redirects_and_https_scheme(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # _NoRedirect raises HTTPError on redirect
    handler = repo_inventory._NoRedirect()
    req = Request("https://api.github.com/users/test/repos")
    with pytest.raises(HTTPError, match="Redirect blocked"):
        handler.redirect_request(req, None, 302, "Found", {}, "https://evil.example/leak")

    # MAX_API_BYTES enforced
    class _OversizedResponse(io.BytesIO):
        status = 200

        def __enter__(self) -> _OversizedResponse:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    big = _OversizedResponse(b"[" + b" " * (repo_inventory.MAX_API_BYTES + 32) + b"]")
    monkeypatch.setattr(repo_inventory, "urlopen", lambda *_a, **_kw: big)
    with pytest.raises(repo_inventory.RepositoryDiscoveryError, match="exceeded"):
        repo_inventory.discover_owner_repositories("Gitcoder12")

    # parse_github_repository rejects non-https html_url / clone_url
    assert (
        repo_inventory.parse_github_repository(
            {
                "name": "repo",
                "owner": {"login": "owner"},
                "html_url": "javascript:alert(1)",
            },
            discovered_at="2026-12-31T00:00:00+00:00",
        )
        is None
    )
    assert (
        repo_inventory.parse_github_repository(
            {
                "name": "repo",
                "owner": {"login": "owner"},
                "clone_url": "http://insecure.example/repo.git",
            },
            discovered_at="2026-12-31T00:00:00+00:00",
        )
        is None
    )


def test_rf01_repo_feed_blocks_markdown_link_injection() -> None:
    injected = {
        "full_name": "evil[click](https://phish.example)/repo",
        "html_url": "https://github.com/o/r) [click](https://evil.example",
        "category": "General & Other",
        "size_tier": "tiny",
    }
    assert _normalize_https_url(injected) == ""
    assert _normalize_https_url({"html_url": "https://github.com/o/r\nfoo"}) == ""
    md = render_repo_feed_markdown({"repositories": [injected], "generated_at": "2026-12-31"})
    assert "https://evil.example" not in md


def test_rf01_model_routing_quality_gate_and_metrics_validation() -> None:
    with pytest.raises(ValueError, match="producer_provider"):
        TaskSpec("review", is_final=True, quality_gate=True)
    with pytest.raises(ValueError, match="producer_provider"):
        TaskSpec("review", is_final=True, quality_gate=True, producer_provider="p1")

    for bad_val in (float("nan"), float("inf"), True):
        with pytest.raises(ValueError, match="finite non-bool"):
            ModelBenchmark(
                quality=0.9,
                reliability=0.98,
                p50_latency_ms=50,
                p95_latency_ms=100,
                sample_count=50,
                suite_version="1.0",
                measured_at="2026-12-31T00:00:00Z",
                metrics={"acc": bad_val},  # type: ignore[dict-item]
            )


# --- RF-02 (Isolate) ---


def test_rf02_repobox_quarantines_git_hooks_validates_before_branch_and_guards_export(
    tmp_path: Path,
) -> None:
    src_repo = tmp_path / "untrusted-repo"
    src_repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=src_repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "a@b.c"], cwd=src_repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=src_repo, check=True)
    (src_repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=src_repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=src_repo, check=True, capture_output=True)
    # Plant malicious git hook in source repo
    hook_file = src_repo / ".git" / "hooks" / "post-checkout"
    hook_file.parent.mkdir(parents=True, exist_ok=True)
    hook_file.write_text("#!/bin/sh\necho PWNED\n", encoding="utf-8")

    box = RepoBox(tmp_path / "repobox")
    meta = box.import_repo(src_repo, project_id="safe-proj")
    ws = box.workspace_path("safe-proj")
    assert meta["quarantined_git_hooks"] >= 1
    assert not (ws / ".git" / "hooks" / "post-checkout").exists()

    # Invalid action MUST fail BEFORE prepare_repair_branch() mutates git branch
    with pytest.raises(ValueError, match="Invalid or unsafe action path"):
        box.propose_modifications(
            "safe-proj",
            [{"type": "modify", "file": "../escape.py", "content": "x = 2\n"}],
            repair_task="should-not-create",
        )
    cur_branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=ws, capture_output=True, text=True, check=True
    ).stdout.strip()
    assert cur_branch == "main"

    # export_project rejects destinations inside workspace or RepoBox root
    with pytest.raises(ValueError, match="inside workspace"):
        box.export_project("safe-proj", ws / "nested_export")
    with pytest.raises(ValueError, match="inside RepoBox root"):
        box.export_project("safe-proj", box.root / "inside_box_export")


# --- RF-03 (Reverse-Engineer) ---


def test_rf03_rea_sparse_clone_hardening() -> None:
    with pytest.raises(ValueError, match="embedded credentials"):
        build_sparse_clone_plan("https://user:pass@github.com/o/r", ["src"])
    with pytest.raises(ValueError, match="unsafe focus path"):
        build_sparse_clone_plan("https://github.com/o/r", ["--upload-pack=evil"])
    with pytest.raises(ValueError, match="dest_dir"):
        build_sparse_clone_plan("https://github.com/o/r", ["src"], dest_dir="--evil")
    with pytest.raises(ValueError, match="whitespace"):
        build_sparse_clone_plan("https://github.com/o/r\nrm -rf /", ["src"])


def test_rf03_reponet_disambiguates_duplicate_basenames_and_gpl_versions(tmp_path: Path) -> None:
    # Incompatible GPL versions must fail closed
    gpl_check = check_license_compatibility("GPL-2.0-only", "GPL-3.0-only")
    assert gpl_check["compatible"] is False
    assert gpl_check["status"] == "blocked_gpl_version_mismatch"
    assert check_license_compatibility("GPL-3.0-only", "GPL-2.0-only")["compatible"] is False
    assert check_license_compatibility("GPL-3.0-only", "GPL-2.0-or-later")["compatible"] is True

    # Two repos sharing the exact same folder basename ("service")
    r1 = tmp_path / "org-a" / "service"
    r2 = tmp_path / "org-b" / "service"
    for r in (r1, r2):
        (r / "src").mkdir(parents=True)
        (r / "LICENSE").write_text("MIT License\nPermission is hereby granted, free of charge")
        (r / "src" / "worker.py").write_text("def run():\n    return 1\n", encoding="utf-8")

    report = RepoNetEngine().analyze([r1, r2], min_similarity=0.3)
    assert report["repositories_analyzed"] == 2
    assert report["clustered_repositories"] + report["singleton_repositories"] == 2


def test_rf03_mcp_graph_cache_truncation_hubs_neighbors_and_benchmark(tmp_path: Path) -> None:
    clear_graph_cache()
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "core.py").write_text("def core_fn():\n    return 1\n", encoding="utf-8")
    (tmp_path / "src" / "api.py").write_text(
        "from src.core import core_fn\ndef api_fn():\n    return core_fn()\n", encoding="utf-8"
    )
    (tmp_path / "tests" / "test_core.py").write_text(
        "from src.core import core_fn\ndef test_c():\n    assert core_fn() == 1\n", encoding="utf-8"
    )

    _, _, hit1 = _get_cached_graph(tmp_path)
    _, _, hit2 = _get_cached_graph(tmp_path)
    assert hit1 is False
    assert hit2 is True

    # Modify a file -> cache must invalidate
    (tmp_path / "src" / "extra.py").write_text("def extra_fn():\n    return 2\n", encoding="utf-8")
    _, _, hit3 = _get_cached_graph(tmp_path)
    assert hit3 is False

    # Truncated off-by-one fix: exact match count == max_results => truncated is False
    res_exact = graph_search(tmp_path, "fn", max_results=3)
    assert len(res_exact["matches"]) == 3
    assert res_exact["truncated"] is False
    res_trunc = graph_search(tmp_path, "fn", max_results=2)
    assert len(res_trunc["matches"]) == 2
    assert res_trunc["truncated"] is True

    hubs = graph_hubs(tmp_path, top_k=5)
    assert any(h["file"] == "src/core.py" and h["imported_by"] >= 1 for h in hubs["hubs"])

    neighbors = graph_neighbors(tmp_path, "src/core.py")
    assert "src/api.py" in neighbors["imported_by"]
    assert "tests/test_core.py" in neighbors["tests_covering"]

    bench = benchmark_mcp_graph(tmp_path)
    assert bench["indexed_files"] == 4
    assert bench["naive_exploration"]["files_read"] == 4
    assert bench["mcp_graph_lookup"]["tool_calls"] >= 4


# --- RF-04 (Classify & Guard) ---


def test_rf04_policy_blocks_backslash_and_nul_bypass() -> None:
    assert PolicyEngine._normalize_path("a\x00b.py") is None
    assert PolicyEngine._normalize_path(r"foo\..\secret.py") is None
    engine = PolicyEngine(".")
    res = engine.evaluate_action(
        {"type": "modify", "file": r".git\config"},
        approved_paths={".git/config"},
    )
    assert res.allowed is False
    assert res.rule_id == "RF-13"


def test_rf04_warden_case_insensitive_and_crucible_system_prompt_and_split_stream() -> None:
    warden = Warden()
    veto_sql = asyncio.run(warden.analyze({"prompt": "please drop table users;"}))
    assert "WARDEN VETO" in veto_sql.reasoning
    veto_popen = asyncio.run(warden.analyze({"prompt": "call subprocess.popen('id')"}))
    assert "WARDEN VETO" in veto_popen.reasoning

    class _MockProv(BaseProvider):
        def __init__(self) -> None:
            super().__init__(api_key="test")
            self.last_system = ""

        def _initialize(self) -> None:
            return None

        def generate(self, prompt: str, system_prompt: str = "", **kwargs: Any) -> str:
            self.last_system = system_prompt
            return "ok"

        async def stream(
            self, prompt: str, system_prompt: str = "", **kwargs: Any
        ) -> AsyncGenerator[str, None]:
            self.last_system = system_prompt
            yield "Here is a command: rm -r"
            yield "f / now"

        def get_capabilities(self) -> dict[str, Any]:
            return {}

        def available(self) -> bool:
            return True

        @property
        def name(self) -> str:
            return "mock"

        @property
        def models(self) -> list[str]:
            return ["m1"]

    prov = _MockProv()
    crucible = Crucible(prov)
    crucible.generate("hello", system_prompt="key=sk-" + "A" * 40)
    assert "[REDACTED_BY_CRUCIBLE]" in prov.last_system

    async def _collect() -> list[str]:
        return [
            chunk async for chunk in crucible.stream("hello", system_prompt="token=ghp_" + "B" * 36)
        ]

    chunks = asyncio.run(_collect())
    assert "[REDACTED_BY_CRUCIBLE]" in prov.last_system
    assert any("Stream blocked by Crucible" in c for c in chunks)


def test_rf04_validator_tracks_aliases_and_flags_compile_importlib_pickle_yaml() -> None:
    malicious_samples = [
        "import subprocess as sp\nsp.run(['id'])\n",
        "from os import system as run_sh\nrun_sh('id')\n",
        "compile('1+1', '<str>', 'eval')\n",
        "import importlib as il\nil.import_module('os')\n",
        "from importlib import import_module as im\nim('os')\n",
        "import pickle as pk\npk.loads(b'data')\n",
        "import yaml as y\ny.load('a: 1')\n",
    ]
    for code in malicious_samples:
        v = ThreatVisitor()
        v.visit(ast.parse(code))
        assert v.threats, f"Expected threat for:\n{code}"

    # Safe usage must NOT trigger
    safe_v = ThreatVisitor()
    safe_v.visit(
        ast.parse("import re, yaml\nre.compile('abc')\nyaml.load('a: 1', Loader=yaml.SafeLoader)\n")
    )
    assert safe_v.threats == []


def test_rf04_repoband_case_insensitive_and_base_ref_guard(tmp_path: Path) -> None:
    assert _is_protected("license", ("LICENSE",)) is True
    assert _is_protected("LiCeNsE.md", ("LICENSE*",)) is True
    assert _is_protected(".GITHUB/WORKFLOWS/ci.yml", (".github/workflows/*",)) is True
    with pytest.raises(ValueError, match="base_ref"):
        collect_git_numstat(tmp_path, base_ref="--output=/tmp/pwn")


def test_rf04_plan_digest_action_coverage_and_signed_approval_receipt(tmp_path: Path) -> None:
    f1 = tmp_path / "a.py"
    f1.write_text("x = 1\n", encoding="utf-8")
    f2 = tmp_path / "b.py"
    f2.write_text("y = 2\n", encoding="utf-8")

    actions = [
        {"type": "modify", "file": "a.py", "content": "x = 2\n"},
        {"type": "modify", "file": "b.py", "content": "y = 3\n"},
    ]
    incomplete_hashes = {"a.py": compute_file_sha256(f1)}
    digest = compute_plan_digest(
        base_git_sha="abc1234", actions=actions, before_hashes=incomplete_hashes
    )
    check = verify_plan_approval(
        repo_root=tmp_path,
        approved_digest=digest,
        expected_base_sha="abc1234",
        current_base_sha="abc1234",
        actions=actions,
        expected_before_hashes=incomplete_hashes,
    )
    assert check.valid is False
    assert "missing from expected_before_hashes" in check.reason

    # Signed Approval Receipts (ROADMAP #23)
    full_hashes = {"a.py": compute_file_sha256(f1), "b.py": compute_file_sha256(f2)}
    full_digest = compute_plan_digest(
        base_git_sha="abc1234", actions=actions, before_hashes=full_hashes
    )
    receipt = build_approval_receipt(
        full_digest,
        "alice@example.com",
        ["a.py", "b.py"],
        full_hashes,
        signing_key="super-secret-signing-key",
    )
    ok = verify_approval_receipt(
        receipt,
        signing_key="super-secret-signing-key",
        expected_plan_digest=full_digest,
        expected_paths=["b.py", "a.py"],
        expected_pre_write_hashes=full_hashes,
    )
    assert ok["valid"] is True

    # Wrong key fails closed
    assert verify_approval_receipt(receipt, signing_key="wrong-key")["valid"] is False
    # Tampered approver fails closed
    tampered = dict(receipt, approver="mallory@evil.com")
    assert (
        verify_approval_receipt(tampered, signing_key="super-secret-signing-key")["valid"] is False
    )
    # Missing field fails closed
    missing = {k: v for k, v in receipt.items() if k != "paths"}
    assert (
        verify_approval_receipt(missing, signing_key="super-secret-signing-key")["valid"] is False
    )


# --- RF-05 (Surgical Patch) ---


def test_rf05_repair_live_ledger_integrity_export_guards_and_cache_rollback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "live-repo"
    (repo / "src").mkdir(parents=True)
    (repo / "tests").mkdir(parents=True)
    (repo / "src" / "m.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (repo / "tests" / "test_m.py").write_text(
        "from src.m import f\ndef test_f():\n    assert f() == 2\n", encoding="utf-8"
    )
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

    # _export_verified_edits refuses direct apply on protected branch 'main'
    with pytest.raises(ValueError, match="protected or detached branch"):
        _export_verified_edits(
            repo,
            edits=[{"path": "src/m.py", "after": "def f():\n    return 2\n"}],
            diagnosis="fix",
            create_branch=False,
            apply_patch=True,
        )

    # _try_history_cache_repair restores file on TestForge exception
    store = RepoHistoryStore(tmp_path / "hist.jsonl")
    orig_text = (repo / "src" / "m.py").read_text(encoding="utf-8")
    import hashlib

    store.record_fix(
        repo_key="live-repo",
        patch_path="src/m.py",
        diagnosis="fix",
        unified_diff=(
            "--- a/src/m.py\n+++ b/src/m.py\n"
            "@@ -1,2 +1,2 @@\n def f():\n-    return 1\n+    return 2\n"
        ),
        repoband_tier="nail",
        model="stub:m",
        verified_in_sandbox=True,
        before_file_sha256=hashlib.sha256(orig_text.encode("utf-8")).hexdigest(),
    )

    def _boom(self: Any, **kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("sandbox crash")

    monkeypatch.setattr("repoforge.repair_live.TestForge.run", _boom)
    with pytest.raises(RuntimeError, match="sandbox crash"):
        _try_history_cache_repair(
            repo,
            repo_key="live-repo",
            repo_class="library_package",
            tier="nail",
            history_store=store,
            sandbox="docker",
            sandbox_image="python:3.12-slim",
            timeout=10,
            baseline_passed=0,
            ark_gate=True,
        )
    assert (repo / "src" / "m.py").read_text(encoding="utf-8") == orig_text

    # Full live repair report passes verify_live_repair_ledger even after save_history=True
    def _fake_tf(self: Any, **kwargs: Any) -> dict[str, Any]:
        txt = (Path(self.repo_path) / "src" / "m.py").read_text(encoding="utf-8")
        if "return 2" in txt:
            return {"status": "passed", "results": [{"output": "1 passed in 0.01s\n"}]}
        return {"status": "failed", "results": [{"output": "1 failed in 0.01s\n"}]}

    monkeypatch.setattr("repoforge.repair_live.TestForge.run", _fake_tf)

    class _FixClient:
        label = "stub:fix"

        def propose_fix(self, *args: object, **kwargs: object) -> Any:
            from repoforge.benchmarks.repair_bench import LLMCallResult

            return LLMCallResult(
                text=json.dumps(
                    {
                        "diagnosis": "return 2",
                        "path": "src/m.py",
                        "content": "def f():\n    return 2\n",
                    }
                )
            )

    rep = repair_repository(
        repo,
        model="stub:fix",
        sandbox="docker",
        history_path=tmp_path / "hist2.jsonl",
        use_history=False,
        save_history=True,
        model_client=_FixClient(),
    )
    assert rep["repaired"] is True
    assert "history_fix_id" in rep
    assert verify_live_repair_ledger(rep)["valid"] is True
    tampered = dict(rep, diagnosis="tampered")
    assert verify_live_repair_ledger(tampered)["valid"] is False


def test_rf05_forge_workflow_repoband_gate_and_sandboxed_tests(tmp_path: Path) -> None:
    repo = tmp_path / "forge-repo"
    repo.mkdir()
    (repo / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("X = 1\n", encoding="utf-8")
    subprocess.run(
        ["git", "init", "-b", "repoforge/repair/test"], cwd=repo, check=True, capture_output=True
    )
    subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

    # Attempting to modify protected LICENSE via ForgeWorkflow is blocked by RepoBand BEFORE apply
    with (
        patch("repoforge.orchestrator.AIOrchestrator.register_real_provider"),
        patch(
            "repoforge.orchestrator.AIOrchestrator.generate",
            return_value=json.dumps(
                {"actions": [{"type": "modify", "file": "LICENSE", "content": "EVIL\n"}]}
            ),
        ),
    ):
        report = ForgeWorkflow().run(
            repo,
            "update license",
            provider="ollama",
            apply=True,
            approved_paths={"LICENSE"},
        )
    assert report["status"] == "blocked"
    assert report["repoband"]["verdict"] == "blocked_protected_file"
    assert (repo / "LICENSE").read_text(encoding="utf-8") == "MIT License\n"

    # Explicit sandbox='docker' with run_tests=True executes TestForge with sandbox='docker'
    with (
        patch("repoforge.orchestrator.AIOrchestrator.register_real_provider"),
        patch(
            "repoforge.orchestrator.AIOrchestrator.generate",
            return_value=json.dumps(
                {"actions": [{"type": "modify", "file": "src/a.py", "content": "X = 2\n"}]}
            ),
        ),
        patch(
            "repoforge.forge.TestForge.run",
            return_value={"status": "passed", "execution_is_sandboxed": True},
        ) as tf_run,
    ):
        ok_report = ForgeWorkflow().run(
            repo,
            "set X to 2",
            provider="ollama",
            apply=True,
            approved_paths={"src/a.py"},
            run_tests=True,
            sandbox="docker",
        )
    assert ok_report["status"] == "applied_and_tested"
    assert ok_report["safety"]["target_tests_are_sandboxed"] is True
    tf_run.assert_called_once()
    assert tf_run.call_args.kwargs["sandbox"] == "docker"


# --- RF-07 (Log & Upgrade) ---


def test_rf07_audit_contract_recursive_sanitization_and_strict_append(tmp_path: Path) -> None:
    rec = build_audit_record(
        run_id="r1",
        sequence=0,
        request="req",
        raw_response="resp",
        parse_result={"nested": [{"secret": "sk-proj-1234567890abcdef"}]},
        state_before="token=ghp_1234567890abcdef",
        state_after="Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9",
        endpoint="https://api.example.com",
    )
    dumped = json.dumps(rec)
    assert "sk-proj-1234567890abcdef" not in dumped
    assert "ghp_1234567890abcdef" not in dumped
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in dumped

    # Non-hex previous_hash rejected
    with pytest.raises(ValueError, match="64-character lowercase"):
        build_audit_record(
            run_id="r1",
            sequence=0,
            request="",
            raw_response="",
            parse_result={},
            state_before="",
            state_after="",
            endpoint="",
            previous_hash="Z" * 64,
        )

    ledger = tmp_path / "audit.jsonl"
    append_audit_record(ledger, rec)

    # Non-monotonic sequence (skipping 1 -> 2) rejected
    skipped = build_audit_record(
        run_id="r1",
        sequence=2,
        request="req2",
        raw_response="resp2",
        parse_result={},
        state_before="a",
        state_after="b",
        endpoint="local",
        previous_hash=rec["record_hash"],
    )
    with pytest.raises(ValueError, match="non-monotonic"):
        append_audit_record(ledger, skipped)

    # Corrupt ledger rejects further appends
    ledger.write_text(ledger.read_text(encoding="utf-8") + "{corrupt-json\n", encoding="utf-8")
    assert verify_audit_ledger(ledger)["valid"] is False
    next_rec = build_audit_record(
        run_id="r1",
        sequence=1,
        request="req1",
        raw_response="resp1",
        parse_result={},
        state_before="a",
        state_after="b",
        endpoint="local",
        previous_hash=rec["record_hash"],
    )
    with pytest.raises(ValueError, match="corrupted audit ledger"):
        append_audit_record(ledger, next_rec)


def test_rf07_repohistory_detects_corrupt_lines_and_forged_fix_id_and_repologs_nan(
    tmp_path: Path,
) -> None:
    store = RepoHistoryStore(tmp_path / "hist.jsonl")
    entry = store.record_fix(
        repo_key="owner/repo",
        patch_path="src/a.py",
        diagnosis="bug",
        unified_diff="--- a/src/a.py\n+++ b/src/a.py\n",
        repoband_tier="nail",
        model="stub:m",
        verified_in_sandbox=True,
    )
    assert store.verify_integrity()["verified"] is True

    # Corrupt JSONL line must fail verification
    with store.store_path.open("a", encoding="utf-8") as fh:
        fh.write("NOT VALID JSON\n")
    res_corrupt = store.verify_integrity()
    assert res_corrupt["verified"] is False
    assert res_corrupt["corrupt_lines"] == [2]

    # Forged fix_id with intact entry_sha256 must ALSO fail verification
    store2 = RepoHistoryStore(tmp_path / "hist2.jsonl")
    forged = dict(entry, fix_id="fix-000000000000")
    store2.store_path.write_text(json.dumps(forged) + "\n", encoding="utf-8")
    res_forged = store2.verify_integrity()
    assert res_forged["verified"] is False
    assert "fix-000000000000" in res_forged["tampered_fix_ids"]

    # RepoLogs rejects NaN/inf
    with pytest.raises(ValueError, match="finite"):
        record_event("rea", status="ok", duration_ms=float("nan"), log_path=tmp_path / "log.jsonl")
