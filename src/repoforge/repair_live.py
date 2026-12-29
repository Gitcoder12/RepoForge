"""RF-10 Live Real-Repository Autonomous Repair with RepoHistory Cache & Model Failover.

Connects RepoForge's verified subsystems into a single end-to-end command (`repoforge repair`)
that works on ANY local software repository or RepoBox project:

  1. Isolate:      Clone/import target into a disposable RepoBox workspace (never mutates the
                   original repository unless `--apply` or `--create-branch` is explicitly set).
  2. Baseline:     Run TestForge inside hardened Docker (`--network=none`, non-root, read-only)
                   to prove genuine failing tests (exits cleanly if already green).
  3. Cache Check:  Query `RepoHistory` (RF-07.1) by repo key + file SHA-256 FIRST. If a verified
                   cached diff applies cleanly, passes RepoBand, and turns Docker Red->Green,
                   return immediately with `cache_hit=True` and zero LLM calls.
  4. Live Repair:  On cache miss, call the configured `--model` (with automatic `--standby`
                   failover on HTTP 429/503/quota/network errors), enforce path/symlink/test
                   tampering + RepoBand guards, and verify Red->Green in hardened Docker.
  5. Seal & Save:  Verify byte-exact rollback integrity, seal the ledger with SHA-256, and
                   auto-save the secret-redacted verified fix into `RepoHistory` for instant
                   future reuse.
"""

from __future__ import annotations

import difflib
import hashlib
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
    _parse_unittest_counts,
    _snapshot_workspace,
    build_repair_model_client,
    parse_llm_patch_json,
    validate_patch_target,
)
from repoforge.rea import reverse_engineer_repo
from repoforge.repoband import evaluate_bandaid
from repoforge.repobox import RepoBox
from repoforge.repohistory import DEFAULT_HISTORY_PATH, RepoHistoryStore, normalize_repo_key
from repoforge.testing import TestForge

RF10_SCHEMA_VERSION = "1.0"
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
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    return hashlib.sha256(raw).hexdigest()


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
        "Fix the failing test(s) with the smallest clean edit to an existing source file. "
        "NEVER modify tests/*, LICENSE, pyproject.toml, or .github/workflows/*. "
        "Return ONLY a valid JSON object with keys: "
        '{"diagnosis": "<short root cause>", "path": "<relative source file path>", '
        '"content": "<complete updated file content>"}. '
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
    sections.append("Respond ONLY with the JSON object containing diagnosis, path, and content.")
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
) -> dict[str, Any] | None:
    """Attempt zero-LLM repair from verified RepoHistory entries matching exact file SHA-256."""
    entries = history_store.list_entries()
    if not entries:
        return None

    # Index non-test source files in workspace by relative path & SHA-256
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
            added, removed = _count_diff_lines(orig_text, patched_text)
            band = evaluate_bandaid(
                repo_class,
                tier,
                [{"path": norm_rel, "lines_added": added, "lines_removed": removed}],
                task_slug="history-cache-hit",
            )
            if band["verdict"] != "allowed":
                continue

            target_file.write_text(patched_text, encoding="utf-8")
            after_run = TestForge(ws).run(
                execute=True,
                sandbox=sandbox,
                sandbox_image=sandbox_image,
                timeout=timeout,
            )
            after_out = (
                str(after_run["results"][0].get("output") or "") if after_run.get("results") else ""
            )
            _, after_passed = _parse_unittest_counts(after_out)
            target_file.write_text(orig_text, encoding="utf-8")  # restore sandbox cleanly

            if after_run["status"] == "passed" and after_passed >= baseline_passed:
                return {
                    "fix_id": str(hit.get("fix_id") or ""),
                    "patch_path": norm_rel,
                    "diagnosis": str(hit.get("diagnosis") or "Verified RepoHistory cache hit"),
                    "patched_content": patched_text,
                    "unified_diff": diff_text,
                    "before_file_sha256": before_sha,
                    "after_file_sha256": _sha256_text(patched_text),
                    "repoband_verdict": band["verdict"],
                    "tests_passed_after": after_passed,
                }
    return None


def _export_verified_fix(
    target_repo: Path,
    *,
    patch_path: str,
    patched_content: str,
    diagnosis: str,
    create_branch: bool,
    apply_patch: bool,
) -> dict[str, Any]:
    """Optionally apply verified patch or commit it on a new `repoband/` branch (never main)."""
    export_info: dict[str, Any] = {"applied": False, "branch_created": None}
    if not apply_patch and not create_branch:
        return export_info

    ok_path, norm_rel, dest_file = validate_patch_target(target_repo, patch_path)
    if not ok_path or dest_file is None:
        raise ValueError(f"Refused to export unsafe patch path: {patch_path} ({norm_rel})")

    if create_branch:
        short_id = _sha256_text(patched_content)[:8]
        branch_name = f"repoband/fix-{short_id}"
        chk = subprocess.run(
            ["git", "-C", str(target_repo), "checkout", "-b", branch_name],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if chk.returncode != 0:
            raise ValueError(f"Could not create branch {branch_name}: {chk.stderr.strip()}")
        dest_file.write_text(patched_content, encoding="utf-8")
        subprocess.run(
            ["git", "-C", str(target_repo), "add", norm_rel],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        msg = f"fix(repoband): {diagnosis[:64] or 'verified Docker repair'}"
        subprocess.run(
            ["git", "-C", str(target_repo), "commit", "-m", msg],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        export_info["applied"] = True
        export_info["branch_created"] = branch_name
        return export_info

    dest_file.write_text(patched_content, encoding="utf-8")
    export_info["applied"] = True
    return export_info


def repair_repository(
    repo_path: str | Path,
    *,
    model: str = "mock",
    standby_models: list[str] | None = None,
    sandbox: str = "docker",
    sandbox_image: str = "python:3.12-slim",
    tier: str = "splinter",
    seed: int = 42,
    max_attempts: int = 3,
    timeout: int = 60,
    history_path: str | Path = DEFAULT_HISTORY_PATH,
    use_history: bool = True,
    save_history: bool = True,
    apply_patch: bool = False,
    create_branch: bool = False,
    model_client: RepairModelClient | None = None,
) -> dict[str, Any]:
    """Run RF-10 real-repository repair: History Cache -> LLM+Failover -> RepoBand -> Docker."""
    target_repo = Path(repo_path).expanduser().resolve()
    if not target_repo.is_dir():
        raise ValueError(f"Repository path does not exist or is not a directory: {target_repo}")
    if max_attempts < 1 or max_attempts > 10:
        raise ValueError("max_attempts must be between 1 and 10")

    started = time.perf_counter()
    repo_key, commit_sha = detect_repo_identity(target_repo)
    history_store = RepoHistoryStore(history_path)

    # Build ordered primary + standby client chain when live mode is requested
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

    with tempfile.TemporaryDirectory(prefix="repoforge-rf10-") as tmp:
        tmp_root = Path(tmp)
        box = RepoBox(tmp_root / "repobox_store")
        box.import_repo(target_repo, project_id="target")
        ws = box.workspace_path("target")
        baseline_snapshot = _snapshot_workspace(ws)
        rea_report = reverse_engineer_repo(ws)
        repo_class = str(rea_report.get("repo_class") or "library")

        before_run = TestForge(ws).run(
            execute=True,
            sandbox=sandbox,
            sandbox_image=sandbox_image,
            timeout=timeout,
        )
        before_status = str(before_run.get("status") or "unknown")
        before_out = (
            str(before_run["results"][0].get("output") or "")
            if before_run.get("results")
            else str(before_run.get("warning") or "")
        )
        _, before_passed = _parse_unittest_counts(before_out)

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
                sandbox_image=sandbox_image,
                timeout=timeout,
                baseline_passed=before_passed,
            )
            if cache_hit is not None:
                export_info = _export_verified_fix(
                    target_repo,
                    patch_path=cache_hit["patch_path"],
                    patched_content=cache_hit["patched_content"],
                    diagnosis=cache_hit["diagnosis"],
                    create_branch=create_branch,
                    apply_patch=apply_patch,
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
                    "diagnosis": cache_hit["diagnosis"],
                    "unified_diff": cache_hit["unified_diff"],
                    "repoband_verdict": cache_hit["repoband_verdict"],
                    "sandbox": sandbox,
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

        # 2. Live LLM + Standby Failover repair loop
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

            parsed, parse_err = parse_llm_patch_json(call_res.text)
            if parse_err or parsed is None:
                attempts_log.append(
                    {"attempt": attempt, "outcome": "parse_error", "detail": str(parse_err)}
                )
                previous_feedback = f"Output was not valid JSON: {parse_err}"
                continue

            ok_path, norm_rel, target_file = validate_patch_target(ws, parsed["path"])
            if not ok_path or target_file is None:
                attempts_log.append(
                    {
                        "attempt": attempt,
                        "outcome": "policy_blocked",
                        "detail": f"Path guard blocked {parsed['path']}: {norm_rel}",
                    }
                )
                previous_feedback = (
                    f"Policy blocked target path {parsed['path']!r} ({norm_rel}). "
                    "Edit an existing non-test source file inside the repository."
                )
                continue

            orig_text = target_file.read_text(encoding="utf-8")
            patched_text = parsed["content"]
            added, removed = _count_diff_lines(orig_text, patched_text)
            band = evaluate_bandaid(
                repo_class,
                tier,
                [{"path": norm_rel, "lines_added": added, "lines_removed": removed}],
                task_slug="rf10-live-repair",
            )
            if band["verdict"] != "allowed":
                reasons = "; ".join(band.get("reasons") or [band["verdict"]])
                attempts_log.append(
                    {
                        "attempt": attempt,
                        "outcome": "repoband_blocked",
                        "detail": reasons,
                    }
                )
                previous_feedback = (
                    f"RepoBand rejected patch ({reasons}). Make a smaller surgical edit."
                )
                continue

            target_file.write_text(patched_text, encoding="utf-8")
            after_run = TestForge(ws).run(
                execute=True,
                sandbox=sandbox,
                sandbox_image=sandbox_image,
                timeout=timeout,
            )
            after_out = (
                str(after_run["results"][0].get("output") or "") if after_run.get("results") else ""
            )
            _, after_passed = _parse_unittest_counts(after_out)
            target_file.write_text(orig_text, encoding="utf-8")  # deterministic rollback

            if after_run["status"] == "passed" and after_passed >= before_passed:
                diff_str = "\n".join(
                    difflib.unified_diff(
                        orig_text.splitlines(),
                        patched_text.splitlines(),
                        fromfile=f"a/{norm_rel}",
                        tofile=f"b/{norm_rel}",
                        lineterm="",
                    )
                )
                verified_fix = {
                    "patch_path": norm_rel,
                    "diagnosis": parsed["diagnosis"] or "Docker-verified surgical repair",
                    "patched_content": patched_text,
                    "unified_diff": diff_str,
                    "before_file_sha256": _sha256_text(orig_text),
                    "after_file_sha256": _sha256_text(patched_text),
                    "repoband_verdict": band["verdict"],
                    "tests_passed_after": after_passed,
                    "attempts_used": attempt,
                }
                attempts_log.append({"attempt": attempt, "outcome": "passed", "path": norm_rel})
                break

            attempts_log.append(
                {
                    "attempt": attempt,
                    "outcome": "tests_failed",
                    "path": norm_rel,
                    "detail": after_out[:500],
                }
            )
            previous_feedback = f"Patch applied to {norm_rel} but tests still failed:\n{after_out}"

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

    export_info = _export_verified_fix(
        target_repo,
        patch_path=verified_fix["patch_path"],
        patched_content=verified_fix["patched_content"],
        diagnosis=verified_fix["diagnosis"],
        create_branch=create_branch,
        apply_patch=apply_patch,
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
        "diagnosis": verified_fix["diagnosis"],
        "unified_diff": verified_fix["unified_diff"],
        "repoband_verdict": verified_fix["repoband_verdict"],
        "sandbox": sandbox,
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
    report["ledger_sha256"] = _canonical_sha256(report)

    if save_history:
        saved = history_store.record_fix(
            repo_key=repo_key,
            patch_path=verified_fix["patch_path"],
            diagnosis=verified_fix["diagnosis"],
            unified_diff=verified_fix["unified_diff"],
            repoband_tier=tier,
            model=failover_client.active_label,
            verified_in_sandbox=(sandbox == "docker"),
            before_file_sha256=verified_fix["before_file_sha256"],
            after_file_sha256=verified_fix["after_file_sha256"],
            commit_sha=commit_sha,
            ledger_sha256=report["ledger_sha256"],
            tags=["rf10", repo_class, tier],
        )
        report["history_fix_id"] = saved["fix_id"]
    return report


def render_live_repair_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# RF-10 Live Repository Repair — `{report['repo_key']}`",
        "",
        f"- **Status:** `{report['status']}` | **Repaired:** `{report['repaired']}` | "
        f"**RepoHistory Cache Hit:** `{report['cache_hit']}`",
        f"- **RepoClass:** `{report['repo_class']}` | **Sandbox:** `{report['sandbox']}` | "
        f"**Rollback Verified:** `{report['rollback_verified']}`",
        f"- **Model:** requested=`{report['model_requested']}` · active=`{report['active_model']}` "
        f"· failovers=`{len(report.get('failover_events') or [])}`",
        f"- **Telemetry:** `{report['llm_calls']}` calls · `{report['total_tokens']}` tokens · "
        f"`${report['estimated_cost_usd']:.5f}` · `{report['elapsed_seconds']}s`",
        f"- **Ledger SHA-256:** `{report['ledger_sha256']}`",
    ]
    if report.get("history_fix_id"):
        lines.append(f"- **RepoHistory Fix ID:** `{report['history_fix_id']}`")
    if report.get("patch_path"):
        lines.append(f"- **Patched File:** `{report['patch_path']}`")
        lines.append(f"- **Diagnosis:** {report.get('diagnosis', '')}")
    if report.get("unified_diff"):
        lines.extend(["", "```diff", str(report["unified_diff"]), "```"])
    lines.append("")
    return "\n".join(lines)
