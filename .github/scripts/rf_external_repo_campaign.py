from __future__ import annotations

import argparse
import asyncio
import collections
import json
import subprocess
import time
from pathlib import Path
from typing import Any

from repoforge import __version__
from repoforge.blacksmith import Blacksmith
from repoforge.dictionary import CodebaseIndexer
from repoforge.testing import TestForge
from repoforge.validator import Validator

MAX_FILES = 65_000
INDEX_MAX_FILE_BYTES = 1_000_000


def run_git_clone(repo: str, destination: Path) -> tuple[str, float]:
    url = f"https://github.com/{repo}.git"
    started = time.monotonic()
    result = subprocess.run(
        ["git", "clone", "--depth", "1", "--no-tags", url, str(destination)],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=900,
        check=False,
    )
    elapsed = round(time.monotonic() - started, 3)
    if result.returncode != 0:
        raise RuntimeError(
            f"git clone failed ({result.returncode}): {(result.stdout or '')[-5000:]}"
        )
    return url, elapsed


def git_inventory(root: Path) -> dict[str, Any]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=True,
    )
    paths = [item.decode("utf-8", errors="replace") for item in result.stdout.split(b"\0") if item]
    extensions: collections.Counter[str] = collections.Counter()
    for path in paths:
        suffix = Path(path).suffix.casefold()
        extensions[suffix or "(no extension)"] += 1
    return {
        "tracked_files": len(paths),
        "top_extensions": extensions.most_common(20),
        "mts_files": extensions.get(".mts", 0),
        "cts_files": extensions.get(".cts", 0),
        "makefiles": sum(Path(p).name.casefold() == "makefile" for p in paths),
    }


def safe_error(exc: Exception) -> dict[str, str]:
    return {"error_type": type(exc).__name__, "error": str(exc)[:4000]}


def run_campaign(repo: str, workdir: Path) -> dict[str, Any]:
    started = time.monotonic()
    slug = repo.lower().replace("/", "__")
    destination = workdir / slug
    report: dict[str, Any] = {
        "repository": repo,
        "repoforge_version": __version__,
        "mode": "read_only_external_repository_audit",
        "target_tests_executed": False,
        "target_files_modified": False,
        "limits": {
            "max_files": MAX_FILES,
            "max_indexed_file_bytes": INDEX_MAX_FILE_BYTES,
            "python_validator_sample": 300,
        },
    }

    try:
        url, clone_seconds = run_git_clone(repo, destination)
        report["clone"] = {"url": url, "status": "success", "duration_seconds": clone_seconds}
        sha = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=destination,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=30,
            check=True,
        ).stdout.strip()
        report["head_sha"] = sha
        report["inventory"] = git_inventory(destination)
    except Exception as exc:
        report["clone"] = {"status": "failed", **safe_error(exc)}
        report["status"] = "clone_failed"
        report["duration_seconds"] = round(time.monotonic() - started, 3)
        return report

    # 1. Blacksmith repository hygiene assessment: bounded, read-only inspection.
    try:
        snapshot = Blacksmith(destination, max_files=MAX_FILES).inspect()
        report["blacksmith"] = {
            "files_scanned": snapshot.get("files_scanned"),
            "scan_truncated": snapshot.get("scan_truncated"),
            "scan_incomplete": snapshot.get("scan_incomplete"),
            "languages": snapshot.get("languages", {}),
            "manifests": snapshot.get("manifests", []),
            "signals": snapshot.get("signals", {}),
            "rank": snapshot.get("rank", {}),
            "findings": snapshot.get("findings", []),
            "capabilities": snapshot.get("capabilities", []),
        }
    except Exception as exc:
        report["blacksmith"] = {"status": "error", **safe_error(exc)}

    # 2. TestForge discovers candidate test commands; execution remains disabled.
    try:
        plan = TestForge(destination, max_files=MAX_FILES).plan()
        report["testforge"] = {
            "status": plan.get("status"),
            "mode": plan.get("mode"),
            "scan": plan.get("scan", {}),
            "execution_is_sandboxed": plan.get("execution_is_sandboxed"),
            "commands": plan.get("commands", []),
            "warning": plan.get("warning"),
        }
    except Exception as exc:
        report["testforge"] = {"status": "error", **safe_error(exc)}

    # 3. Structural index: Python/JS/TS/Go plus registered conservative adapters.
    python_paths: list[str] = []
    try:
        index = CodebaseIndexer(
            destination,
            max_files=MAX_FILES,
            max_file_bytes=INDEX_MAX_FILE_BYTES,
        ).build()
        summary = index.get("summary", {})
        report["dictionary"] = {
            "summary": summary,
            "languages": index.get("languages", {}),
            "adapter_scope": [
                "Python", "JavaScript/TypeScript", "Go",
                "Java/Kotlin/C#/C/C++/Rust/Ruby/PHP/Swift/Dart",
                "Shell/PowerShell/SQL and other registered adapters",
            ],
        }
        python_paths = [
            item["path"] for item in index.get("files", [])
            if item.get("language") == "python"
        ]
        report["dictionary"]["python_files_available_for_validator"] = len(python_paths)
    except Exception as exc:
        report["dictionary"] = {"status": "error", **safe_error(exc)}

    # 4. Validator performs syntax/risk-rule inspection on a reproducible Python sample.
    # It does not install dependencies, import target modules, or run target tests.
    try:
        sample = python_paths[:300]
        if sample:
            validation = asyncio.run(
                Validator(str(destination)).validate(target_files=sample, run_tests=False)
            )
            rows = validation.get("results", [])
            syntax_errors = [
                row for row in rows
                if isinstance(row, dict) and isinstance(row.get("error"), str)
            ]
            review_flags = [
                row for row in rows
                if isinstance(row, dict) and isinstance(row.get("threats"), list)
                and row.get("threats")
            ]
            report["validator"] = {
                "mode": "static_python_ast_sample",
                "sampled_files": len(sample),
                "syntax_error_count": len(syntax_errors),
                "review_flagged_files": len(review_flags),
                "invalid_path_count": len(validation.get("invalid_paths", [])),
                "overall_validator_passed": validation.get("passed"),
                "syntax_error_examples": syntax_errors[:10],
                "review_flag_examples": review_flags[:10],
                "target_tests_executed": False,
            }
        else:
            report["validator"] = {
                "mode": "static_python_ast_sample",
                "sampled_files": 0,
                "status": "no_indexed_python_files",
                "target_tests_executed": False,
            }
    except Exception as exc:
        report["validator"] = {"status": "error", **safe_error(exc)}

    # Flag known test/index coverage gaps rather than silently calling the scan complete.
    gaps = []
    inventory = report.get("inventory", {})
    if inventory.get("mts_files", 0):
        gaps.append(
            f"{inventory['mts_files']} .mts files found; current RepoDictionary suffix mapping "
            "does not include .mts."
        )
    if inventory.get("cts_files", 0):
        gaps.append(
            f"{inventory['cts_files']} .cts files found; current RepoDictionary suffix mapping "
            "does not include .cts."
        )
    if inventory.get("makefiles", 0) and not (
        report.get("testforge", {}).get("commands")
    ):
        gaps.append("Makefile exists but TestForge did not discover a test command from it.")
    if report.get("blacksmith", {}).get("scan_incomplete"):
        gaps.append("Blacksmith file traversal did not complete within the configured bound.")
    if report.get("testforge", {}).get("status") == "scan_incomplete":
        gaps.append("TestForge file traversal did not complete within the configured bound.")
    if report.get("dictionary", {}).get("summary", {}).get("truncated"):
        gaps.append("RepoDictionary reached its configured candidate-file limit.")
    report["coverage_gaps"] = gaps

    component_errors = [
        key for key in ("blacksmith", "testforge", "dictionary", "validator")
        if report.get(key, {}).get("status") == "error"
    ]
    report["status"] = "component_error" if component_errors else "completed"
    report["component_errors"] = component_errors
    report["duration_seconds"] = round(time.monotonic() - started, 3)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    args.workdir.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = run_campaign(args.repo, args.workdir)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "repository": report.get("repository"),
        "status": report.get("status"),
        "files": report.get("inventory", {}).get("tracked_files"),
        "blacksmith_rank": report.get("blacksmith", {}).get("rank"),
        "testforge_status": report.get("testforge", {}).get("status"),
        "test_commands_found": len(report.get("testforge", {}).get("commands", [])),
        "dictionary_summary": report.get("dictionary", {}).get("summary"),
        "validator": report.get("validator"),
        "coverage_gaps": report.get("coverage_gaps", []),
        "duration_seconds": report.get("duration_seconds"),
    }, indent=2, ensure_ascii=False))
    return 1 if report.get("status") in {"clone_failed", "component_error"} else 0


if __name__ == "__main__":
    raise SystemExit(main())
