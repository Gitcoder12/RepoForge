#!/usr/bin/env python3
"""RepoForge read-only evaluation against the 15 user-supplied public repositories."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from repoforge.validator import Validator

REPOSITORIES = [
    ("langchain-ai/langchain", "https://github.com/langchain-ai/langchain.git"),
    ("run-llama/llama_index", "https://github.com/run-llama/llama_index.git"),
    ("pallets/flask", "https://github.com/pallets/flask.git"),
    ("fastapi/fastapi", "https://github.com/fastapi/fastapi.git"),
    ("psf/requests", "https://github.com/psf/requests.git"),
    ("microsoft/autogen", "https://github.com/microsoft/autogen.git"),
    ("crewAIInc/crewAI", "https://github.com/crewAIInc/crewAI.git"),
    ("promptfoo/promptfoo", "https://github.com/promptfoo/promptfoo.git"),
    ("confident-ai/deepeval", "https://github.com/confident-ai/deepeval.git"),
    ("SWE-bench/SWE-bench", "https://github.com/SWE-bench/SWE-bench.git"),
    ("gabrielvfonseca/stress-monorepo", "https://github.com/gabrielvfonseca/stress-monorepo.git"),
    ("IshitRaj/oddstate", "https://github.com/IshitRaj/oddstate.git"),
    ("anonedgegen/anonedgegen", "https://github.com/anonedgegen/anonedgegen.git"),
    ("HypothesisWorks/hypothesis", "https://github.com/HypothesisWorks/hypothesis.git"),
    ("ColinIanKing/stress-ng", "https://github.com/ColinIanKing/stress-ng.git"),
]


def run(command: list[str], cwd: Path | None = None, timeout: int = 600) -> dict[str, Any]:
    start = time.monotonic()
    try:
        p = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout, check=False,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"},
        )
        return {"code": p.returncode, "seconds": round(time.monotonic() - start, 3),
                "stdout": p.stdout[-10000:], "stderr": p.stderr[-10000:], "timeout": False}
    except subprocess.TimeoutExpired as exc:
        return {"code": None, "seconds": round(time.monotonic() - start, 3),
                "stdout": str(exc.stdout or "")[-10000:], "stderr": str(exc.stderr or "")[-10000:],
                "timeout": True}


def json_command(command: list[str], target: Path, timeout: int = 600) -> tuple[dict[str, Any], dict[str, Any]]:
    raw = run(command + [str(target)], timeout=timeout)
    data: dict[str, Any] = {}
    if raw["code"] == 0:
        try:
            data = json.loads(raw["stdout"])
        except (json.JSONDecodeError, TypeError):
            raw["parse_error"] = "Expected JSON from RepoForge CLI"
    return data, raw


def static_validation(target: Path) -> dict[str, Any]:
    result = asyncio.run(Validator(str(target)).validate(run_tests=False))
    rows = result.get("results", [])
    failures = [x for x in rows if isinstance(x, dict) and x.get("passed") is False]
    review_rows = [x for x in rows if isinstance(x, dict) and x.get("review_flags")]
    return {
        "passed": bool(result.get("passed")),
        "python_files_checked": len(rows),
        "failed_files": len(failures),
        "review_flagged_files": len(review_rows),
        "review_flag_count": sum(len(x.get("review_flags", [])) for x in review_rows),
        "invalid_paths": len(result.get("invalid_paths", [])),
        "examples": [
            {"file": x.get("file"), "threats": x.get("threats", []), "error": x.get("error")}
            for x in failures[:6]
        ],
        "review_examples": [
            {"file": x.get("file"), "review_flags": x.get("review_flags", [])}
            for x in review_rows[:6]
        ],
        "scope": "Static Python AST checks only; findings are review signals, not proof of vulnerability.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--clone-timeout", type=int, default=600)
    args = parser.parse_args()

    out = args.output_dir.expanduser().resolve()
    work = out / "work"
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)

    version = run(["repoforge", "version"], timeout=30)
    if version["code"] != 0:
        print(version["stderr"], file=sys.stderr)
        return 2

    report: dict[str, Any] = {
        "campaign": "RepoForge read-only 15-repository campaign",
        "repoforge_version": version["stdout"].strip(),
        "safety": {
            "blacksmith_apply": False,
            "testforge_execute": False,
            "validator_run_tests": False,
            "target_builds_or_installers": False,
            "target_generators": False,
            "index_output_inside_target": False,
        },
        "repositories": [],
    }

    for n, (name, url) in enumerate(REPOSITORIES, 1):
        target = work / f"{n:02d}-{re.sub(r'[^A-Za-z0-9_.-]+', '_', name)}"
        row: dict[str, Any] = {"repository": name, "clone_ok": False, "component_errors": []}
        print(f"::group::[{n}/15] {name}", flush=True)

        clone = run(["git", "clone", "--depth", "1", "--no-tags", "--single-branch", url, str(target)],
                    timeout=args.clone_timeout)
        row["clone"] = {k: clone[k] for k in ("code", "seconds", "timeout")}
        row["clone_ok"] = clone["code"] == 0 and target.is_dir()
        if not row["clone_ok"]:
            row["clone"]["stderr_tail"] = clone["stderr"][-3000:]
            row["component_errors"].append("clone_failed_or_timed_out")
            report["repositories"].append(row)
            shutil.rmtree(target, ignore_errors=True)
            print(json.dumps(row, ensure_ascii=False), flush=True)
            print("::endgroup::", flush=True)
            continue

        sha = run(["git", "rev-parse", "HEAD"], cwd=target, timeout=30)
        row["commit"] = sha["stdout"].strip() if sha["code"] == 0 else None

        # Blacksmith default dry-run; deliberately do not pass --apply.
        blacksmith, raw = json_command(["repoforge", "blacksmith"], target)
        if raw["code"] == 0 and "before" in blacksmith:
            snap = blacksmith["before"]
            row["blacksmith"] = {
                "scan_complete": not snap.get("scan_incomplete", True),
                "files_scanned": snap.get("files_scanned"),
                "scan_truncated": snap.get("scan_truncated"),
                "languages": snap.get("languages", {}),
                "manifests": snap.get("manifests", []),
                "rank": snap.get("rank", {}),
                "findings": snap.get("findings", []),
                "repair_plan": blacksmith.get("repair_plan", []),
                "applied": blacksmith.get("applied", []),
                "mode": blacksmith.get("mode"),
            }
            if blacksmith.get("applied"):
                row["component_errors"].append("unexpected_target_mutation")
        else:
            row["blacksmith_error"] = {"code": raw["code"], "timeout": raw["timeout"],
                                       "tail": (raw["stderr"] or raw["stdout"])[-3000:]}
            row["component_errors"].append("blacksmith_failed")

        # TestForge default plan-only mode; deliberately do not pass --execute.
        tests, raw = json_command(["repoforge", "test"], target)
        if raw["code"] == 0 and "scan" in tests:
            row["test_discovery"] = {
                "status": tests.get("status"),
                "scan": tests.get("scan", {}),
                "commands": tests.get("commands", []),
                "target_tests_executed": False,
            }
        else:
            row["test_discovery_error"] = {"code": raw["code"], "timeout": raw["timeout"],
                                           "tail": (raw["stderr"] or raw["stdout"])[-3000:]}
            row["component_errors"].append("testforge_failed")

        # RepoDictionary writes to the campaign output directory, not the target checkout.
        dictionary_file = out / f"{n:02d}-dictionary.json"
        raw = run(["repoforge", "index", str(target), "--max-files", "100000",
                   "--output", str(dictionary_file)], timeout=900)
        if raw["code"] == 0 and dictionary_file.is_file():
            try:
                data = json.loads(dictionary_file.read_text(encoding="utf-8"))
                row["index"] = {
                    **data.get("summary", {}),
                    "languages": data.get("languages", {}),
                    "inventory_entries": len(data.get("inventory", [])),
                    "output_file": dictionary_file.name,
                }
            except (OSError, json.JSONDecodeError) as exc:
                row["index_error"] = str(exc)
                row["component_errors"].append("index_output_invalid")
        else:
            row["index_error"] = {"code": raw["code"], "timeout": raw["timeout"],
                                  "tail": (raw["stderr"] or raw["stdout"])[-3000:]}
            row["component_errors"].append("index_failed")

        try:
            row["static_validation"] = static_validation(target)
        except Exception as exc:
            row["static_validation_error"] = f"{type(exc).__name__}: {exc}"
            row["component_errors"].append("static_validation_failed")

        report["repositories"].append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
        print("::endgroup::", flush=True)
        shutil.rmtree(target, ignore_errors=True)

    rows = report["repositories"]
    report["summary"] = {
        "requested": len(REPOSITORIES),
        "clones_succeeded": sum(bool(x.get("clone_ok")) for x in rows),
        "blacksmith_complete": sum(bool(x.get("blacksmith", {}).get("scan_complete")) for x in rows),
        "testforge_complete": sum(bool(x.get("test_discovery", {}).get("scan", {}).get("complete")) for x in rows),
        "indexes_complete": sum(
            x.get("index", {}).get("indexed_files") is not None and not x.get("index", {}).get("truncated")
            for x in rows
        ),
        "test_commands_discovered": sum(len(x.get("test_discovery", {}).get("commands", [])) for x in rows),
        "component_errors": sum(len(x.get("component_errors", [])) for x in rows),
    }

    report_path = out / "repoforge-15-repository-results.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = [
        "# RepoForge external repository campaign", "",
        f"- Requested: {report['summary']['requested']}",
        f"- Clones succeeded: {report['summary']['clones_succeeded']}",
        f"- Complete Blacksmith scans: {report['summary']['blacksmith_complete']}",
        f"- Complete TestForge scans: {report['summary']['testforge_complete']}",
        f"- Complete indexes: {report['summary']['indexes_complete']}",
        f"- Discovered test commands: {report['summary']['test_commands_discovered']}",
        f"- Component errors: {report['summary']['component_errors']}", "",
        "| Repository | Clone | Blacksmith | Rank | Indexed | Parse errors | TestForge | Static AST |",
        "|---|---|---|---:|---:|---:|---|---|",
    ]
    for x in rows:
        b, ix, td, va = x.get("blacksmith", {}), x.get("index", {}), x.get("test_discovery", {}), x.get("static_validation", {})
        rank = b.get("rank", {})
        md.append(
            f"| {x['repository']} | {'OK' if x.get('clone_ok') else 'FAIL'} "
            f"| {'complete' if b.get('scan_complete') else 'partial/error'} "
            f"| {rank.get('score', '—')} {rank.get('grade', '')} "
            f"| {ix.get('indexed_files', '—')} | {ix.get('parse_errors', '—')} "
            f"| {td.get('status', 'error')} | {va.get('failed_files', '—')} / {va.get('python_files_checked', '—')} |"
        )
    md += ["", "## Safety", "",
           "- Blacksmith ran in dry-run mode; no repairs were applied.",
           "- TestForge only discovered test commands; target test suites were not executed.",
           "- Validator performed static Python AST checks only.",
           "- RepoDictionary output was stored outside the target clones.",
           "- No target dependency installs, builds, generators, or benchmarks were run.",
           "- RepoRank is a hygiene heuristic, not a code-quality or security certification."]
    md_path = out / "repoforge-15-repository-results.md"
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")

    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as handle:
            handle.write("\n".join(md) + "\n")

    print(json.dumps(report["summary"], indent=2), flush=True)
    return 1 if report["summary"]["component_errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
