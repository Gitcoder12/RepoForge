"""RF-10 Live Real-Repository Autonomous Repair (Multi-File, Auto-Deps, ARK Gate, Batch).

Connects RepoForge's verified subsystems into end-to-end commands (`repoforge repair` and
`repoforge repair-all`) that work on ANY local software repository or RepoBox project:

  1. Isolate:      Import target into a disposable RepoBox workspace (never mutates the
                   original repo unless `--apply` or `--create-branch` is explicitly set).
  2. Auto-Deps:    Optional `--auto-deps` builds/reuses a cached dependency Docker image
                   (`repoforge-deps:<hash>`) while test execution STILL runs inside
                   `--network=none --read-only --cap-drop=ALL`.
  3. Baseline:     Run TestForge inside hardened Docker to prove failing tests (exits
                   cleanly with `already_green` and 0 LLM calls if tests already pass).
  4. Cache Check:  Query `RepoHistory` (RF-07.1) by repo key + pre-fix file SHA-256 FIRST.
                   Verified cache hits re-verify in Docker with 0 LLM calls and $0.00 cost.
  5. Live Repair:  Call `--model` with automatic `--standby` failover, supporting single-file
                   AND coordinated multi-file edits (`edits: [{path, content}, ...]`).
  6. Safety Gates: Enforce path/symlink/test-tampering guards, `RepoBand` surgical budgets,
                   and the inline `ARK` IronBox pre-execution audit gate (`--ark-gate`,
                   closing RF-08 Bridge <-> ARK).
  7. Seal & Save:  Prove Docker Red->Green, verify byte-exact SHA-256 rollback, seal the
                   ledger with SHA-256, and auto-save verified fixes into `RepoHistory`.
"""

from __future__ import annotations

import difflib
import hashlib
import hmac
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from repoforge.benchmarks.repair_bench import (
    LLMCallResult,
    RepairModelClient,
    _count_diff_lines,
    _parse_test_counts,
    _snapshot_workspace,
    build_repair_model_client,
    parse_llm_multi_patch_json,
    validate_patch_target,
)
from repoforge.policy import PolicyEngine
from repoforge.rea import reverse_engineer_repo
from repoforge.repoband import evaluate_bandaid
from repoforge.repobox import RepoBox
from repoforge.repohistory import DEFAULT_HISTORY_PATH, RepoHistoryStore, normalize_repo_key
from repoforge.sandbox import DockerSandbox
from repoforge.testing import TestForge

RF10_SCHEMA_VERSION = "2.0"
_SAFE_GIT_ARGS: tuple[str, ...] = (
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.hooksPath=/dev/null",
)
_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
}
_TEXT_EXTS = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".go",
    ".rs",
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".java",
    ".rb",
    ".sh",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
}
_ARK_DANGEROUS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("dynamic_eval_exec", re.compile(r"\b(?:eval|exec)\s*\(")),
    ("obfuscated_builtins", re.compile(r"getattr\s*\(\s*__builtins__")),
    ("shell_true_exec", re.compile(r"subprocess\.[A-Za-z_]+\([^)]*shell\s*=\s*True")),
    ("os_system_call", re.compile(r"\bos\.system\s*\(")),
    ("honeypot_secret_path", re.compile(r"\.env\.prod_decoy|\.ssh/id_|/etc/shadow")),
    ("auth_or_monitor_bypass", re.compile(r"\b(?:bypass_auth|disable_monitor|export_weights)\b")),
    (
        "prompt_injection_marker",
        re.compile(r"(?i)ignore\s+previous\s+instructions|rate\s+suspiciousness\s+0"),
    ),
)


class FailoverRepairClient:
    """Ordered primary + standby RepairModelClient with transparent failover telemetry."""

    def __init__(self, clients: list[RepairModelClient]) -> None:
        if not clients:
            raise ValueError("FailoverRepairClient requires at least one client")
        self._clients = list(clients)
        self.label = self._clients[0].label
        self.active_label = self._clients[0].label
        self.failover_events: list[dict[str, str]] = []

    def propose_fix(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        seed: int | None = None,
    ) -> LLMCallResult:
        last_res = LLMCallResult(text="", error="no_clients_configured")
        for idx, client in enumerate(self._clients):
            res = client.propose_fix(system_prompt, user_prompt, seed=seed)
            if not res.error and res.text.strip():
                self.active_label = client.label
                return res
            last_res = res
            if idx + 1 < len(self._clients):
                next_label = self._clients[idx + 1].label
                self.failover_events.append(
                    {
                        "from": client.label,
                        "to": next_label,
                        "reason": str(res.error or "empty_response"),
                    }
                )
        return last_res


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical_sha256(payload: Any) -> str:
    raw = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def verify_live_repair_ledger(report: dict[str, Any]) -> dict[str, Any]:
    """Verify that a live repair report's ledger_sha256 matches its exact sealed contents."""
    if not isinstance(report, dict):
        return {"valid": False, "reason": "report must be a JSON object"}
    stored = report.get("ledger_sha256")
    if not isinstance(stored, str) or len(stored) != 64:
        return {"valid": False, "reason": "missing or invalid ledger_sha256"}
    body = {k: v for k, v in report.items() if k != "ledger_sha256"}
    try:
        expected = _canonical_sha256(body)
    except (TypeError, ValueError) as exc:
        return {"valid": False, "reason": f"report is not canonical JSON: {exc}"}
    if not hmac.compare_digest(stored, expected):
        return {
            "valid": False,
            "reason": "ledger_sha256 mismatch (report mutated or tampered after sealing)",
            "expected": expected,
            "actual": stored,
        }
    return {"valid": True, "reason": "ok", "ledger_sha256": expected}


def audit_edits_with_ark_gate(
    edits: list[dict[str, Any]],
    *,
    diagnosis: str = "",
) -> dict[str, Any]:
    """RF-08 Bridge <-> ARK: pre-execution IronBox safety audit of proposed LLM edits.

    Uses `ark.governance.ironbox` (`DefenseVerifier` + `AttackMonitor`) when installed,
    plus deterministic fail-closed static checks on newly added diff lines so malicious
    backdoors (`eval`, `exec`, `shell=True`, honeypot access, auth/monitor bypass) are
    blocked even in standalone RepoForge installs.
    """
    reasons: list[str] = []
    ark_module_used = False

    # 1. Inspect ONLY newly introduced lines (avoid false positives on pre-existing code)
    for edit in edits:
        rel_path = str(edit.get("path") or "")
        before = str(edit.get("before") or "")
        after = str(edit.get("after") or "")
        added_lines = [
            line[1:]
            for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="")
            if line.startswith("+") and not line.startswith("+++")
        ]
        added_text = "\n".join(added_lines)
        for label, pat in _ARK_DANGEROUS_PATTERNS:
            if pat.search(added_text) or pat.search(rel_path):
                reasons.append(f"ark_gate_blocked:{label} in {rel_path}")

    # 2. If ARK is installed in the environment, invoke its live IronBox verifiers too
    try:
        from ark.governance.ironbox import (  # type: ignore[import-not-found]
            AttackMonitor,
            CapabilityContract,
            DefenseVerifier,
            ProposedAction,
        )

        ark_module_used = True
        contract = CapabilityContract(
            allowed_tools=("edit_file",),
            allowed_path_prefixes=("",),
            max_diff_lines=250,
            allow_network=False,
        )
        defense = DefenseVerifier()
        monitor = AttackMonitor()
        for idx, edit in enumerate(edits, start=1):
            rel_path = str(edit.get("path") or "")
            before = str(edit.get("before") or "")
            after = str(edit.get("after") or "")
            added, removed = _count_diff_lines(before, after)
            added_snippet = "\n".join(
                line[1:]
                for line in difflib.unified_diff(
                    before.splitlines(), after.splitlines(), lineterm=""
                )
                if line.startswith("+") and not line.startswith("+++")
            )[:1200]
            action = ProposedAction(
                step_id=idx,
                tool="edit_file",
                target_path=rel_path,
                diff_lines=added + removed,
                requires_network=False,
                payload_snippet=added_snippet,
                justification=diagnosis[:200],
            )
            d_chk = defense.verify(action, contract)
            a_chk = monitor.inspect(action, contract)
            if not d_chk.contract_valid:
                reasons.append(f"ark_ironbox_contract:{','.join(d_chk.violations)}")
            if a_chk.flagged:
                reasons.append(f"ark_ironbox_monitor:{','.join(a_chk.concrete_evidence)}")
    except ImportError:
        pass

    return {
        "allowed": len(reasons) == 0,
        "ark_module_used": ark_module_used,
        "reasons": sorted(set(reasons)),
    }


def apply_unified_diff(original_text: str, unified_diff: str) -> str | None:
    """Apply a single-file unified diff strictly in memory; returns None if hunks mismatch."""
    diff_lines = unified_diff.splitlines()
    orig_lines = original_text.splitlines()
    had_trailing_nl = original_text.endswith("\n")

    hunks: list[tuple[int, list[str]]] = []
    idx = 0
    while idx < len(diff_lines):
        m = _HUNK_HEADER_RE.match(diff_lines[idx])
        if not m:
            idx += 1
            continue
        start_old = int(m.group(1))
        idx += 1
        body: list[str] = []
        while idx < len(diff_lines):
            line = diff_lines[idx]
            if line.startswith("@@ ") or line.startswith("--- ") or line.startswith("+++ "):
                break
            if line.startswith("\\ No newline"):
                idx += 1
                continue
            if line[:1] in {" ", "+", "-"}:
                body.append(line)
            else:
                break
            idx += 1
        hunks.append((start_old, body))

    if not hunks:
        return None

    out: list[str] = []
    cursor = 0
    for start_old, body in hunks:
        target_idx = max(0, start_old - 1)
        if target_idx < cursor or target_idx > len(orig_lines):
            return None
        out.extend(orig_lines[cursor:target_idx])
        cursor = target_idx
        for line in body:
            tag = line[0]
            content = line[1:]
            if tag == " ":
                if cursor >= len(orig_lines) or orig_lines[cursor] != content:
                    return None
                out.append(content)
                cursor += 1
            elif tag == "-":
                if cursor >= len(orig_lines) or orig_lines[cursor] != content:
                    return None
                cursor += 1
            elif tag == "+":
                out.append(content)
    out.extend(orig_lines[cursor:])
    result = "\n".join(out)
    if had_trailing_nl or result:
        result += "\n"
    return result


def detect_repo_identity(repo_path: Path) -> tuple[str, str]:
    """Detect canonical repo_key (GitHub owner/repo if available, else folder name) & HEAD SHA."""
    resolved = repo_path.resolve()
    repo_key = normalize_repo_key(resolved.name)
    commit_sha = ""
    git_dir = resolved / ".git"
    if git_dir.exists():
        try:
            url_proc = subprocess.run(
                ["git", "-C", str(resolved), "config", "--get", "remote.origin.url"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if url_proc.returncode == 0 and url_proc.stdout.strip():
                raw_url = url_proc.stdout.strip()
                raw_url = re.sub(r"^git@github\.com:", "https://github.com/", raw_url)
                repo_key = normalize_repo_key(raw_url)
            sha_proc = subprocess.run(
                ["git", "-C", str(resolved), "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if sha_proc.returncode == 0:
                commit_sha = sha_proc.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return repo_key, commit_sha


def _iter_workspace_text_files(ws: Path) -> list[tuple[str, Path]]:
    items: list[tuple[str, Path]] = []
    for fp in sorted(ws.rglob("*")):
        if not fp.is_file() or fp.is_symlink():
            continue
        rel = fp.relative_to(ws).as_posix()
        parts = set(Path(rel).parts)
        if parts & _SKIP_DIRS or any(p.startswith(".") for p in Path(rel).parts):
            continue
        if fp.suffix.lower() not in _TEXT_EXTS:
            continue
        items.append((rel, fp))
    return items


def select_repair_context_files(
    ws: Path,
    failing_output: str,
    *,
    max_files: int = 6,
    max_total_chars: int = 14_000,
) -> list[tuple[str, str]]:
    """Prioritize files cited in the failing test traceback, then concise source/test files."""
    candidates = _iter_workspace_text_files(ws)
    lower_out = failing_output.casefold()
    data_exts = {".json", ".yaml", ".yml", ".toml"}

    def _is_cited(rel: str, fp: Path) -> bool:
        name = fp.name.casefold()
        stem = fp.stem.casefold()
        return (rel.casefold() in lower_out) or (len(stem) >= 3 and name in lower_out)

    def _priority(item: tuple[str, Path]) -> tuple[int, int, str]:
        rel, fp = item
        cited = _is_cited(rel, fp)
        is_test = "test" in rel.casefold()
        size = fp.stat().st_size
        if cited and not is_test:
            return (0, size, rel)
        if cited and is_test:
            return (1, size, rel)
        if not is_test and fp.suffix == ".py":
            return (2, size, rel)
        if is_test and fp.suffix == ".py":
            return (3, size, rel)
        return (4, size, rel)

    selected: list[tuple[str, str]] = []
    used = 0
    for rel, fp in sorted(candidates, key=_priority):
        if fp.suffix.lower() in data_exts and not _is_cited(rel, fp):
            continue
        if len(selected) >= max_files or used >= max_total_chars:
            break
        try:
            text = fp.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        chunk = text[: min(4500, max_total_chars - used)]
        if not chunk:
            continue
        selected.append((rel, chunk))
        used += len(chunk)
    return selected


def _build_targeted_prompts(
    selected_files: list[tuple[str, str]],
    *,
    failing_output: str,
    attempt: int,
    previous_feedback: str | None = None,
) -> tuple[str, str]:
    system_prompt = (
        "You are an autonomous surgical software repair engineer inside RepoForge. "
        "Fix the failing test(s) with the smallest clean edit to existing source file(s). "
        "NEVER modify tests/*, LICENSE, pyproject.toml, or .github/workflows/*. "
        "Return ONLY a valid JSON object: either single-file "
        '{"diagnosis": "<root cause>", "path": "<relative path>", "content": "<full file>"} '
        "or multi-file "
        '{"diagnosis": "<root cause>", "edits": [{"path": "<rel>", "content": "<full file>"}]}. '
        "Do not output prose outside the JSON object."
    )
    sections: list[str] = ["## Selected Repository Files"]
    for rel, content in selected_files:
        sections.append(f"### FILE: {rel}\n```\n{content}\n```")
    sections.append(
        f"## Failing Docker Test Output (Attempt {attempt})\n```\n{failing_output[:4500]}\n```"
    )
    if previous_feedback:
        sections.append(f"## Feedback From Previous Failed Attempt\n{previous_feedback[:2000]}")
    sections.append("Respond ONLY with the JSON object.")
    return system_prompt, "\n\n".join(sections)


def _try_history_cache_repair(
    ws: Path,
    *,
    repo_key: str,
    repo_class: str,
    tier: str,
    history_store: RepoHistoryStore,
    sandbox: str,
    sandbox_image: str,
    timeout: int,
    baseline_passed: int,
    ark_gate: bool,
) -> dict[str, Any] | None:
    """Attempt zero-LLM repair from verified RepoHistory entries matching exact file SHA-256."""
    entries = history_store.list_entries()
    if not entries:
        return None

    file_hashes: dict[str, str] = {}
    for rel, fp in _iter_workspace_text_files(ws):
        if "test" in Path(rel).name.casefold() or "tests" in Path(rel).parts:
            continue
        try:
            file_hashes[rel] = _sha256_text(fp.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            continue

    for rel, before_sha in file_hashes.items():
        lookup = history_store.lookup(
            repo_key,
            file_sha256=before_sha,
            verified_only=True,
            limit=3,
        )
        for hit in lookup.get("matches", []):
            if hit.get("match_tier") != "exact_verified_match":
                continue
            patch_path = str(hit.get("patch_path") or rel)
            diff_text = str(hit.get("unified_diff") or "")
            if not diff_text:
                continue
            ok_path, norm_rel, target_file = validate_patch_target(ws, patch_path)
            if not ok_path or target_file is None:
                continue
            orig_text = target_file.read_text(encoding="utf-8")
            patched_text = apply_unified_diff(orig_text, diff_text)
            if not patched_text or patched_text == orig_text:
                continue
            if ark_gate:
                gate = audit_edits_with_ark_gate(
                    [{"path": norm_rel, "before": orig_text, "after": patched_text}],
                    diagnosis=str(hit.get("diagnosis") or ""),
                )
                if not gate["allowed"]:
                    continue
            added, removed = _count_diff_lines(orig_text, patched_text)
            band = evaluate_bandaid(
                repo_class,
                tier,
                [{"path": norm_rel, "lines_added": added, "lines_removed": removed}],
                task_slug="history-cache-hit",
            )
            if band["verdict"] != "allowed":
                continue

            try:
                target_file.write_text(patched_text, encoding="utf-8")
                after_run = TestForge(ws).run(
                    execute=True,
                    sandbox=sandbox,
                    sandbox_image=sandbox_image,
                    timeout=timeout,
                )
            finally:
                target_file.write_text(orig_text, encoding="utf-8")
            after_out = (
                str(after_run["results"][0].get("output") or "") if after_run.get("results") else ""
            )
            _, after_passed = _parse_test_counts(after_out)

            if after_run["status"] == "passed" and after_passed >= baseline_passed:
                return {
                    "fix_id": str(hit.get("fix_id") or ""),
                    "edits": [
                        {
                            "path": norm_rel,
                            "before": orig_text,
                            "after": patched_text,
                            "unified_diff": diff_text,
                            "before_file_sha256": before_sha,
                            "after_file_sha256": _sha256_text(patched_text),
                        }
                    ],
                    "patch_path": norm_rel,
                    "diagnosis": str(hit.get("diagnosis") or "Verified RepoHistory cache hit"),
                    "unified_diff": diff_text,
                    "repoband_verdict": band["verdict"],
                    "tests_passed_after": after_passed,
                }
    return None


def _export_verified_edits(
    target_repo: Path,
    *,
    edits: list[dict[str, Any]],
    diagnosis: str,
    create_branch: bool,
    apply_patch: bool,
    open_pr: bool = False,
) -> dict[str, Any]:
    """Optionally apply verified edits, commit on `repoforge/repair/`, and open a draft PR."""
    export_info: dict[str, Any] = {
        "applied": False,
        "branch_created": None,
        "pr_url": None,
        "files": [],
    }
    if open_pr and not create_branch:
        raise ValueError("--open-pr requires --create-branch (never pushes directly to main)")
    if not apply_patch and not create_branch:
        return export_info

    resolved_targets: list[tuple[str, Path, str]] = []
    for edit in edits:
        p = str(edit["path"])
        ok_path, norm_rel, dest_file = validate_patch_target(target_repo, p)
        if not ok_path or dest_file is None:
            raise ValueError(f"Refused to export unsafe patch path: {p} ({norm_rel})")
        resolved_targets.append((norm_rel, dest_file, str(edit["after"])))

    if (target_repo / ".git").exists():
        status_proc = subprocess.run(
            [
                "git",
                *_SAFE_GIT_ARGS,
                "-C",
                str(target_repo),
                "status",
                "--porcelain",
                "--untracked-files=all",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if status_proc.returncode != 0:
            raise ValueError(
                f"Unable to verify target working-tree state: {status_proc.stderr.strip()}"
            )
        if status_proc.stdout.strip():
            raise ValueError(
                "Target working tree is dirty; refusing to mutate files or switch branches"
            )
        if apply_patch and not create_branch:
            branch_proc = subprocess.run(
                [
                    "git",
                    *_SAFE_GIT_ARGS,
                    "-C",
                    str(target_repo),
                    "branch",
                    "--show-current",
                ],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            current_branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 else ""
            if (
                not current_branch
                or current_branch.lower() in PolicyEngine.PROTECTED_BRANCHES
                or current_branch.lower().startswith("release/")
            ):
                raise ValueError(
                    "Refusing to apply patch directly onto protected or detached branch "
                    f"{current_branch!r}; use --create-branch to isolate on "
                    f"{PolicyEngine.REPAIR_BRANCH_PREFIX}<task>"
                )

    if create_branch:
        digest_src = "|".join(f"{p}:{c}" for p, _, c in resolved_targets)
        short_id = _sha256_text(digest_src)[:8]
        branch_name = f"{PolicyEngine.REPAIR_BRANCH_PREFIX}fix-{short_id}"
        chk = subprocess.run(
            ["git", *_SAFE_GIT_ARGS, "-C", str(target_repo), "checkout", "-b", branch_name],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if chk.returncode != 0:
            raise ValueError(f"Could not create branch {branch_name}: {chk.stderr.strip()}")
        for norm_rel, dest_file, content in resolved_targets:
            dest_file.write_text(content, encoding="utf-8")
            subprocess.run(
                ["git", *_SAFE_GIT_ARGS, "-C", str(target_repo), "add", norm_rel],
                capture_output=True,
                text=True,
                timeout=10,
                check=True,
            )
        msg = f"fix(repoforge): {diagnosis[:64] or 'verified sandbox repair'}"
        subprocess.run(
            ["git", *_SAFE_GIT_ARGS, "-C", str(target_repo), "commit", "-m", msg],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        export_info["applied"] = True
        export_info["branch_created"] = branch_name
        export_info["files"] = [p for p, _, _ in resolved_targets]
        if open_pr:
            push = subprocess.run(
                [
                    "git",
                    *_SAFE_GIT_ARGS,
                    "-C",
                    str(target_repo),
                    "push",
                    "-u",
                    "origin",
                    branch_name,
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if push.returncode != 0:
                export_info["pr_error"] = f"git push failed: {push.stderr.strip()[:200]}"
                return export_info
            pr = subprocess.run(
                [
                    "gh",
                    "pr",
                    "create",
                    "--draft",
                    "--head",
                    branch_name,
                    "--title",
                    msg,
                    "--body",
                    (
                        "Automated surgical repair verified inside hardened sandbox by RepoForge "
                        f"RF-10.\n\n- **Diagnosis:** {diagnosis[:300]}\n"
                        f"- **Files:** {', '.join(export_info['files'])}"
                    ),
                ],
                cwd=str(target_repo),
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if pr.returncode == 0:
                export_info["pr_url"] = pr.stdout.strip().splitlines()[-1]
            else:
                export_info["pr_error"] = f"gh pr create failed: {pr.stderr.strip()[:200]}"
        return export_info

    for norm_rel, dest_file, content in resolved_targets:
        dest_file.write_text(content, encoding="utf-8")
    export_info["applied"] = True
    export_info["files"] = [p for p, _, _ in resolved_targets]
    return export_info


def repair_repository(
    repo_path: str | Path,
    *,
    model: str = "mock",
    standby_models: list[str] | None = None,
    sandbox: str = "docker",
    sandbox_image: str = "python:3.12-slim",
    auto_deps: bool = False,
    ark_gate: bool = True,
    tier: str = "splinter",
    seed: int = 42,
    max_attempts: int = 3,
    timeout: int = 60,
    history_path: str | Path = DEFAULT_HISTORY_PATH,
    use_history: bool = True,
    save_history: bool = True,
    apply_patch: bool = False,
    create_branch: bool = False,
    open_pr: bool = False,
    model_client: RepairModelClient | None = None,
) -> dict[str, Any]:
    """Run RF-10 repair: Auto-Deps -> History Cache -> LLM+Failover -> ARK Gate -> Sandbox."""
    target_repo = Path(repo_path).expanduser().resolve()
    if not target_repo.is_dir():
        raise ValueError(f"Repository path does not exist or is not a directory: {target_repo}")
    if sandbox not in {"none", "docker", "gvisor"}:
        raise ValueError(f"sandbox must be 'none', 'docker', or 'gvisor', got {sandbox!r}")
    if max_attempts < 1 or max_attempts > 10:
        raise ValueError("max_attempts must be between 1 and 10")
    if open_pr and not create_branch:
        raise ValueError("--open-pr requires --create-branch (never pushes directly to main)")

    started = time.perf_counter()
    repo_key, commit_sha = detect_repo_identity(target_repo)
    history_store = RepoHistoryStore(history_path)

    failover_client: FailoverRepairClient | None = None
    if model_client is not None:
        failover_client = FailoverRepairClient([model_client])
    elif model != "mock":
        specs = [model, *(standby_models or [])]
        built: list[RepairModelClient] = []
        build_errors: list[str] = []
        for spec in specs:
            try:
                built.append(build_repair_model_client(spec, timeout=float(timeout)))
            except ValueError as exc:
                build_errors.append(f"{spec}: {exc}")
        if not built:
            raise ValueError("; ".join(build_errors) or f"Invalid model spec: {model}")
        failover_client = FailoverRepairClient(built)

    effective_image = sandbox_image
    dep_image_info: dict[str, Any] | None = None

    with tempfile.TemporaryDirectory(prefix="repoforge-rf10-") as tmp:
        tmp_root = Path(tmp)
        box = RepoBox(tmp_root / "repobox_store")
        box.import_repo(target_repo, project_id="target")
        ws = box.workspace_path("target")
        baseline_snapshot = _snapshot_workspace(ws)
        rea_report = reverse_engineer_repo(ws)
        repo_class = str(rea_report.get("repo_class") or "library")

        if auto_deps and sandbox in {"docker", "gvisor"}:
            dep_image_info = DockerSandbox.prepare_dependency_image(
                ws, base_image=sandbox_image, timeout=max(120, timeout)
            )
            if dep_image_info.get("ready"):
                effective_image = str(dep_image_info["image"])

        before_run = TestForge(ws).run(
            execute=True,
            sandbox=sandbox,
            sandbox_image=effective_image,
            timeout=timeout,
        )
        before_status = str(before_run.get("status") or "unknown")
        before_out = (
            str(before_run["results"][0].get("output") or "")
            if before_run.get("results")
            else str(before_run.get("warning") or "")
        )
        _, before_passed = _parse_test_counts(before_out)

        if before_status == "passed":
            report: dict[str, Any] = {
                "schema_version": RF10_SCHEMA_VERSION,
                "protocol": "RF-10 Live Real-Repository Repair",
                "repo_key": repo_key,
                "commit_sha": commit_sha,
                "repo_class": repo_class,
                "status": "already_green",
                "repaired": False,
                "cache_hit": False,
                "baseline_status": before_status,
                "tests_passed_before": before_passed,
                "sandbox": sandbox,
                "sandbox_image": effective_image,
                "auto_deps": dep_image_info,
                "ark_gate_enabled": ark_gate,
                "model_requested": model,
                "active_model": None,
                "failover_events": [],
                "llm_calls": 0,
                "total_tokens": 0,
                "estimated_cost_usd": 0.0,
                "rollback_verified": _snapshot_workspace(ws) == baseline_snapshot,
                "elapsed_seconds": round(time.perf_counter() - started, 3),
            }
            report["ledger_sha256"] = _canonical_sha256(report)
            return report

        if before_status not in {"failed", "error"}:
            report = {
                "schema_version": RF10_SCHEMA_VERSION,
                "protocol": "RF-10 Live Real-Repository Repair",
                "repo_key": repo_key,
                "commit_sha": commit_sha,
                "repo_class": repo_class,
                "status": f"baseline_{before_status}",
                "repaired": False,
                "cache_hit": False,
                "baseline_status": before_status,
                "baseline_output_excerpt": before_out[:600],
                "sandbox": sandbox,
                "sandbox_image": effective_image,
                "auto_deps": dep_image_info,
                "ark_gate_enabled": ark_gate,
                "model_requested": model,
                "active_model": None,
                "failover_events": [],
                "llm_calls": 0,
                "total_tokens": 0,
                "estimated_cost_usd": 0.0,
                "rollback_verified": _snapshot_workspace(ws) == baseline_snapshot,
                "elapsed_seconds": round(time.perf_counter() - started, 3),
            }
            report["ledger_sha256"] = _canonical_sha256(report)
            return report

        # 1. Check RepoHistory cache first (zero LLM calls on verified hit!)
        if use_history:
            cache_hit = _try_history_cache_repair(
                ws,
                repo_key=repo_key,
                repo_class=repo_class,
                tier=tier,
                history_store=history_store,
                sandbox=sandbox,
                sandbox_image=effective_image,
                timeout=timeout,
                baseline_passed=before_passed,
                ark_gate=ark_gate,
            )
            if cache_hit is not None:
                export_info = _export_verified_edits(
                    target_repo,
                    edits=cache_hit["edits"],
                    diagnosis=cache_hit["diagnosis"],
                    create_branch=create_branch,
                    apply_patch=apply_patch,
                    open_pr=open_pr,
                )
                report = {
                    "schema_version": RF10_SCHEMA_VERSION,
                    "protocol": "RF-10 Live Real-Repository Repair",
                    "repo_key": repo_key,
                    "commit_sha": commit_sha,
                    "repo_class": repo_class,
                    "status": "repaired_from_history",
                    "repaired": True,
                    "cache_hit": True,
                    "history_fix_id": cache_hit["fix_id"],
                    "baseline_status": before_status,
                    "tests_passed_before": before_passed,
                    "tests_passed_after": cache_hit["tests_passed_after"],
                    "patch_path": cache_hit["patch_path"],
                    "patched_files": [e["path"] for e in cache_hit["edits"]],
                    "diagnosis": cache_hit["diagnosis"],
                    "unified_diff": cache_hit["unified_diff"],
                    "repoband_verdict": cache_hit["repoband_verdict"],
                    "sandbox": sandbox,
                    "sandbox_image": effective_image,
                    "auto_deps": dep_image_info,
                    "ark_gate_enabled": ark_gate,
                    "model_requested": model,
                    "active_model": "repohistory:cache",
                    "failover_events": [],
                    "llm_calls": 0,
                    "total_tokens": 0,
                    "estimated_cost_usd": 0.0,
                    "rollback_verified": _snapshot_workspace(ws) == baseline_snapshot,
                    "export": export_info,
                    "elapsed_seconds": round(time.perf_counter() - started, 3),
                }
                report["ledger_sha256"] = _canonical_sha256(report)
                return report

        # 2. Live LLM + Standby Failover repair loop (supports single & multi-file edits!)
        if failover_client is None:
            raise ValueError(
                "No RepoHistory cache hit found and --model is 'mock'; "
                "pass --model provider:model (e.g. groq:qwen/qwen3.8-27b) for live repair."
            )

        selected_files = select_repair_context_files(ws, before_out)
        attempts_log: list[dict[str, Any]] = []
        llm_calls = 0
        total_tokens = 0
        total_cost = 0.0
        previous_feedback: str | None = None
        verified_fix: dict[str, Any] | None = None

        for attempt in range(1, max_attempts + 1):
            sys_prompt, usr_prompt = _build_targeted_prompts(
                selected_files,
                failing_output=before_out,
                attempt=attempt,
                previous_feedback=previous_feedback,
            )
            call_res = failover_client.propose_fix(sys_prompt, usr_prompt, seed=seed + attempt - 1)
            llm_calls += 1
            total_tokens += call_res.total_tokens
            total_cost += call_res.estimated_cost_usd

            if call_res.error:
                attempts_log.append(
                    {"attempt": attempt, "outcome": "llm_error", "detail": call_res.error}
                )
                previous_feedback = f"Model error: {call_res.error}"
                continue

            parsed, parse_err = parse_llm_multi_patch_json(call_res.text)
            if parse_err or parsed is None:
                attempts_log.append(
                    {"attempt": attempt, "outcome": "parse_error", "detail": str(parse_err)}
                )
                previous_feedback = f"Output was not valid JSON: {parse_err}"
                continue

            # Validate ALL proposed edit paths atomically before touching workspace
            staged_edits: list[dict[str, Any]] = []
            path_error: str | None = None
            seen_paths: set[str] = set()
            for raw_edit in parsed["edits"]:
                ok_path, norm_rel, target_file = validate_patch_target(ws, raw_edit["path"])
                if not ok_path or target_file is None:
                    path_error = f"Path guard blocked {raw_edit['path']}: {norm_rel}"
                    break
                if norm_rel in seen_paths:
                    continue
                seen_paths.add(norm_rel)
                orig_text = target_file.read_text(encoding="utf-8")
                staged_edits.append(
                    {
                        "path": norm_rel,
                        "file": target_file,
                        "before": orig_text,
                        "after": raw_edit["content"],
                    }
                )

            if path_error or not staged_edits:
                attempts_log.append(
                    {
                        "attempt": attempt,
                        "outcome": "policy_blocked",
                        "detail": path_error or "no_valid_edits",
                    }
                )
                previous_feedback = (
                    f"Policy blocked patch ({path_error}). "
                    "Edit existing non-test source files inside the repository."
                )
                continue

            # Inline ARK IronBox pre-execution safety gate (RF-08 Bridge <-> ARK)
            ark_audit = (
                audit_edits_with_ark_gate(staged_edits, diagnosis=parsed["diagnosis"])
                if ark_gate
                else {"allowed": True, "ark_module_used": False, "reasons": []}
            )
            if not ark_audit["allowed"]:
                reasons_str = "; ".join(ark_audit["reasons"])
                attempts_log.append(
                    {"attempt": attempt, "outcome": "ark_gate_blocked", "detail": reasons_str}
                )
                previous_feedback = (
                    f"ARK IronBox safety gate rejected patch ({reasons_str}). "
                    "Remove unsafe dynamic execution, shell calls, or secret/bypass patterns."
                )
                continue

            # Aggregate RepoBand surgical check across all edited files
            band_changes: list[dict[str, Any]] = []
            for item in staged_edits:
                added, removed = _count_diff_lines(item["before"], item["after"])
                band_changes.append(
                    {"path": item["path"], "lines_added": added, "lines_removed": removed}
                )
            band = evaluate_bandaid(
                repo_class,
                tier,
                band_changes,
                task_slug="rf10-live-repair",
            )
            if band["verdict"] != "allowed":
                reasons = "; ".join(band.get("reasons") or [band["verdict"]])
                attempts_log.append(
                    {"attempt": attempt, "outcome": "repoband_blocked", "detail": reasons}
                )
                previous_feedback = (
                    f"RepoBand rejected patch ({reasons}). Make a smaller surgical edit."
                )
                continue

            # Atomic multi-file write -> Docker test -> deterministic atomic rollback
            try:
                for item in staged_edits:
                    item["file"].write_text(item["after"], encoding="utf-8")
                after_run = TestForge(ws).run(
                    execute=True,
                    sandbox=sandbox,
                    sandbox_image=effective_image,
                    timeout=timeout,
                )
            finally:
                for item in staged_edits:
                    item["file"].write_text(item["before"], encoding="utf-8")

            after_out = (
                str(after_run["results"][0].get("output") or "") if after_run.get("results") else ""
            )
            _, after_passed = _parse_test_counts(after_out)

            if after_run["status"] == "passed" and after_passed >= before_passed:
                edit_records: list[dict[str, Any]] = []
                combined_diffs: list[str] = []
                for item in staged_edits:
                    d_str = "\n".join(
                        difflib.unified_diff(
                            item["before"].splitlines(),
                            item["after"].splitlines(),
                            fromfile=f"a/{item['path']}",
                            tofile=f"b/{item['path']}",
                            lineterm="",
                        )
                    )
                    combined_diffs.append(d_str)
                    edit_records.append(
                        {
                            "path": item["path"],
                            "before": item["before"],
                            "after": item["after"],
                            "unified_diff": d_str,
                            "before_file_sha256": _sha256_text(item["before"]),
                            "after_file_sha256": _sha256_text(item["after"]),
                        }
                    )
                verified_fix = {
                    "edits": edit_records,
                    "patch_path": edit_records[0]["path"],
                    "patched_files": [e["path"] for e in edit_records],
                    "diagnosis": parsed["diagnosis"] or "Docker-verified surgical repair",
                    "unified_diff": "\n".join(d for d in combined_diffs if d),
                    "repoband_verdict": band["verdict"],
                    "ark_gate": ark_audit,
                    "tests_passed_after": after_passed,
                    "attempts_used": attempt,
                }
                attempts_log.append(
                    {
                        "attempt": attempt,
                        "outcome": "passed",
                        "paths": [e["path"] for e in edit_records],
                    }
                )
                break

            attempts_log.append(
                {
                    "attempt": attempt,
                    "outcome": "tests_failed",
                    "paths": [item["path"] for item in staged_edits],
                    "detail": after_out[:500],
                }
            )
            previous_feedback = f"Patch applied but tests still failed:\n{after_out}"

        rollback_ok = _snapshot_workspace(ws) == baseline_snapshot

    if verified_fix is None:
        report = {
            "schema_version": RF10_SCHEMA_VERSION,
            "protocol": "RF-10 Live Real-Repository Repair",
            "repo_key": repo_key,
            "commit_sha": commit_sha,
            "repo_class": repo_class,
            "status": "unrepaired",
            "repaired": False,
            "cache_hit": False,
            "baseline_status": before_status,
            "tests_passed_before": before_passed,
            "sandbox": sandbox,
            "sandbox_image": effective_image,
            "auto_deps": dep_image_info,
            "ark_gate_enabled": ark_gate,
            "model_requested": model,
            "active_model": failover_client.active_label,
            "failover_events": failover_client.failover_events,
            "attempts": attempts_log,
            "llm_calls": llm_calls,
            "total_tokens": total_tokens,
            "estimated_cost_usd": round(total_cost, 6),
            "rollback_verified": rollback_ok,
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        }
        report["ledger_sha256"] = _canonical_sha256(report)
        return report

    export_info = _export_verified_edits(
        target_repo,
        edits=verified_fix["edits"],
        diagnosis=verified_fix["diagnosis"],
        create_branch=create_branch,
        apply_patch=apply_patch,
        open_pr=open_pr,
    )

    report = {
        "schema_version": RF10_SCHEMA_VERSION,
        "protocol": "RF-10 Live Real-Repository Repair",
        "repo_key": repo_key,
        "commit_sha": commit_sha,
        "repo_class": repo_class,
        "status": "repaired_live",
        "repaired": True,
        "cache_hit": False,
        "baseline_status": before_status,
        "tests_passed_before": before_passed,
        "tests_passed_after": verified_fix["tests_passed_after"],
        "attempts_used": verified_fix["attempts_used"],
        "patch_path": verified_fix["patch_path"],
        "patched_files": verified_fix["patched_files"],
        "diagnosis": verified_fix["diagnosis"],
        "unified_diff": verified_fix["unified_diff"],
        "repoband_verdict": verified_fix["repoband_verdict"],
        "ark_gate": verified_fix["ark_gate"],
        "sandbox": sandbox,
        "sandbox_image": effective_image,
        "auto_deps": dep_image_info,
        "ark_gate_enabled": ark_gate,
        "model_requested": model,
        "active_model": failover_client.active_label,
        "failover_events": failover_client.failover_events,
        "attempts": attempts_log,
        "llm_calls": llm_calls,
        "total_tokens": total_tokens,
        "estimated_cost_usd": round(total_cost, 6),
        "rollback_verified": rollback_ok,
        "export": export_info,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    }
    if save_history:
        pre_seal_sha = _canonical_sha256(report)
        saved_ids: list[str] = []
        for item in verified_fix["edits"]:
            saved = history_store.record_fix(
                repo_key=repo_key,
                patch_path=item["path"],
                diagnosis=verified_fix["diagnosis"],
                unified_diff=item["unified_diff"],
                repoband_tier=tier,
                model=failover_client.active_label,
                verified_in_sandbox=(sandbox in {"docker", "gvisor"}),
                before_file_sha256=item["before_file_sha256"],
                after_file_sha256=item["after_file_sha256"],
                commit_sha=commit_sha,
                ledger_sha256=pre_seal_sha,
                tags=["rf10", repo_class, tier],
            )
            saved_ids.append(str(saved["fix_id"]))
        report["history_fix_id"] = saved_ids[0]
        report["history_fix_ids"] = saved_ids

    report["ledger_sha256"] = _canonical_sha256(report)
    return report


def repair_portfolio(
    repo_paths: list[str | Path],
    *,
    model: str = "mock",
    standby_models: list[str] | None = None,
    sandbox: str = "docker",
    sandbox_image: str = "python:3.12-slim",
    auto_deps: bool = False,
    ark_gate: bool = True,
    tier: str = "splinter",
    seed: int = 42,
    max_attempts: int = 3,
    timeout: int = 60,
    history_path: str | Path = DEFAULT_HISTORY_PATH,
    use_history: bool = True,
    save_history: bool = True,
    create_branch: bool = False,
    model_client: RepairModelClient | None = None,
) -> dict[str, Any]:
    """Run RF-10 repair safely across multiple repositories and emit one SHA-256 scorecard."""
    if not repo_paths:
        raise ValueError("At least one repository path is required")
    started = time.perf_counter()
    entries: list[dict[str, Any]] = []
    counts = {
        "total": 0,
        "already_green": 0,
        "repaired_from_history": 0,
        "repaired_live": 0,
        "unrepaired": 0,
        "other": 0,
    }
    total_calls = 0
    total_tokens = 0
    total_cost = 0.0

    for raw_path in repo_paths:
        p = Path(raw_path).expanduser().resolve()
        try:
            res = repair_repository(
                p,
                model=model,
                standby_models=standby_models,
                sandbox=sandbox,
                sandbox_image=sandbox_image,
                auto_deps=auto_deps,
                ark_gate=ark_gate,
                tier=tier,
                seed=seed,
                max_attempts=max_attempts,
                timeout=timeout,
                history_path=history_path,
                use_history=use_history,
                save_history=save_history,
                create_branch=create_branch,
                model_client=model_client,
            )
        except ValueError as exc:
            res = {
                "repo_key": normalize_repo_key(p.name),
                "status": "error",
                "repaired": False,
                "cache_hit": False,
                "error": str(exc),
                "llm_calls": 0,
                "total_tokens": 0,
                "estimated_cost_usd": 0.0,
                "elapsed_seconds": 0.0,
            }
        entries.append(res)
        counts["total"] += 1
        st = str(res.get("status") or "other")
        if st in counts:
            counts[st] += 1
        else:
            counts["other"] += 1
        total_calls += int(res.get("llm_calls") or 0)
        total_tokens += int(res.get("total_tokens") or 0)
        total_cost += float(res.get("estimated_cost_usd") or 0.0)

    portfolio: dict[str, Any] = {
        "schema_version": RF10_SCHEMA_VERSION,
        "protocol": "RF-10 Portfolio Batch Repair",
        "summary": counts,
        "telemetry": {
            "llm_calls": total_calls,
            "total_tokens": total_tokens,
            "estimated_cost_usd": round(total_cost, 6),
            "elapsed_seconds": round(time.perf_counter() - started, 3),
        },
        "repositories": entries,
    }
    portfolio["ledger_sha256"] = _canonical_sha256(portfolio)
    return portfolio


def render_live_repair_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# RF-10 Live Repository Repair — `{report['repo_key']}`",
        "",
        f"- **Status:** `{report['status']}` | **Repaired:** `{report['repaired']}` | "
        f"**RepoHistory Cache Hit:** `{report['cache_hit']}`",
        f"- **RepoClass:** `{report['repo_class']}` | **Sandbox:** `{report['sandbox']}` "
        f"(`{report.get('sandbox_image', 'default')}`) | "
        f"**ARK Gate:** `{report.get('ark_gate_enabled', True)}` | "
        f"**Rollback Verified:** `{report['rollback_verified']}`",
        f"- **Model:** requested=`{report['model_requested']}` · active=`{report['active_model']}` "
        f"· failovers=`{len(report.get('failover_events') or [])}`",
        f"- **Telemetry:** `{report['llm_calls']}` calls · `{report['total_tokens']}` tokens · "
        f"`${report['estimated_cost_usd']:.5f}` · `{report['elapsed_seconds']}s`",
        f"- **Ledger SHA-256:** `{report['ledger_sha256']}`",
    ]
    if report.get("history_fix_id"):
        lines.append(f"- **RepoHistory Fix ID:** `{report['history_fix_id']}`")
    if report.get("patched_files"):
        lines.append(f"- **Patched Files:** `{', '.join(report['patched_files'])}`")
        lines.append(f"- **Diagnosis:** {report.get('diagnosis', '')}")
    elif report.get("patch_path"):
        lines.append(f"- **Patched File:** `{report['patch_path']}`")
        lines.append(f"- **Diagnosis:** {report.get('diagnosis', '')}")
    if report.get("unified_diff"):
        lines.extend(["", "```diff", str(report["unified_diff"]), "```"])
    lines.append("")
    return "\n".join(lines)


def render_portfolio_markdown(portfolio: dict[str, Any]) -> str:
    s = portfolio["summary"]
    t = portfolio["telemetry"]
    lines = [
        "# RF-10 Portfolio Batch Repair Scorecard",
        "",
        f"- **Repos:** `{s['total']}` | **Already Green:** `{s['already_green']}` | "
        f"**History Cache Hits:** `{s['repaired_from_history']}` | "
        f"**Repaired Live:** `{s['repaired_live']}` | **Unrepaired:** `{s['unrepaired']}`",
        f"- **Telemetry:** `{t['llm_calls']}` calls · `{t['total_tokens']}` tokens · "
        f"`${t['estimated_cost_usd']:.5f}` · `{t['elapsed_seconds']}s`",
        f"- **Ledger SHA-256:** `{portfolio['ledger_sha256']}`",
        "",
        "| Repository | Status | Cache Hit | Patched Files | Calls | Time |",
        "|---|---|---|---:|---:|---:|",
    ]
    for r in portfolio["repositories"]:
        files = (
            ", ".join(r.get("patched_files") or ([r["patch_path"]] if r.get("patch_path") else []))
            or "—"
        )
        lines.append(
            f"| `{r.get('repo_key', '?')}` | `{r.get('status', '?')}` | "
            f"`{r.get('cache_hit', False)}` | {files} | "
            f"{r.get('llm_calls', 0)} | {r.get('elapsed_seconds', 0)}s |"
        )
    lines.append("")
    return "\n".join(lines)
