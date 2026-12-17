"""Reproducible end-to-end repair demonstration for RepoForge.

Uses only a disposable synthetic repository. Demonstrates Blacksmith's safe
create-only hygiene repair and ActionRunner's explicitly approved source edit.
No external model is called: this isolates and verifies the mutation engine.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from repoforge.action_runner import ActionRunner
from repoforge.blacksmith import Blacksmith


def command(
    args: list[str],
    cwd: Path,
    log: list[str],
    *,
    expect: str = "success",
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)
    log.append(f"$ {' '.join(args)}\nexit={result.returncode}\n{result.stdout}{result.stderr}")
    if expect == "success" and result.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(args)}")
    if expect == "failure" and result.returncode == 0:
        raise RuntimeError(f"Expected command to fail but it passed: {' '.join(args)}")
    return result


def write_evidence(output_dir: Path, log: list[str], report: dict[str, Any]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "repair-e2e-report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    (output_dir / "repair-e2e.log").write_text("\n".join(log), encoding="utf-8")
    (output_dir / "repair-e2e.diff").write_text(report.get("diff", ""), encoding="utf-8")
    (output_dir / "repair-e2e-files.txt").write_text(
        "Created by Blacksmith:\n.gitignore\n\nModified by ActionRunner:\ncalculator.py\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=Path("repair-e2e-evidence"))
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()
    log = [
        "RepoForge repair E2E",
        "mode=synthetic disposable fixture",
        "model_inference=false",
    ]
    report: dict[str, Any] = {
        "schema_version": 1,
        "experiment": "repoforge_synthetic_repair_e2e",
        "status": "running",
        "model_inference": False,
        "target_repository": "temporary synthetic fixture",
    }

    try:
        with tempfile.TemporaryDirectory(prefix="repoforge-repair-e2e-") as temporary:
            repo = Path(temporary) / "broken-project"
            repo.mkdir()
            (repo / "README.md").write_text("# Synthetic repair fixture\n", encoding="utf-8")
            command(["git", "init", "-b", "repoforge/repair/e2e-fixture"], repo, log)
            command(["git", "config", "user.name", "RepoForge E2E"], repo, log)
            command(["git", "config", "user.email", "repoforge-e2e@example.invalid"], repo, log)

            blacksmith_result = Blacksmith(repo).run(apply_fixes=True)
            log.append(
                "BLACKSMITH APPLY RESULT\n" + json.dumps(blacksmith_result, indent=2)
            )
            ignore_file = repo / ".gitignore"
            if not ignore_file.is_file() or not any(
                item == {"path": ".gitignore", "status": "created"}
                for item in blacksmith_result["applied"]
            ):
                raise RuntimeError("Blacksmith did not create the expected safe .gitignore repair")
            command(["git", "add", "-A"], repo, log)
            command(["git", "commit", "-m", "fixture baseline with Blacksmith hygiene repair"], repo, log)

            broken_source = "def add(left, right):\n    return left - right\n"
            fixed_source = "def add(left, right):\n    return left + right\n"
            (repo / "calculator.py").write_text(broken_source, encoding="utf-8")
            (repo / "test_calculator.py").write_text(
                "from calculator import add\n\n"
                "def test_addition():\n"
                "    assert add(2, 3) == 5\n",
                encoding="utf-8",
            )
            command(["git", "add", "-A"], repo, log)
            command(["git", "commit", "-m", "add deliberately broken calculator fixture"], repo, log)

            before = command(
                [sys.executable, "-m", "pytest", "-q", "test_calculator.py"],
                repo,
                log,
                expect="failure",
            )
            if "1 failed" not in before.stdout + before.stderr:
                raise RuntimeError("Pre-repair test failed for an unexpected reason")

            mutation = ActionRunner(repo).run(
                [{"type": "modify", "file": "calculator.py", "content": fixed_source}],
                dry_run=False,
                approved_paths={"calculator.py"},
            )
            log.append("ACTION RUNNER APPLY RESULT\n" + json.dumps(mutation, indent=2))
            if mutation.get("status") != "completed" or mutation.get("completed") != 1:
                raise RuntimeError(
                    f"ActionRunner did not complete the approved source repair: {mutation}"
                )
            if (repo / "calculator.py").read_text(encoding="utf-8") != fixed_source:
                raise RuntimeError("Source file does not contain the expected repaired implementation")

            # Same-size edits made within one timestamp tick can leave a stale
            # timestamp-based .pyc. Remove fixture bytecode before re-running tests.
            shutil.rmtree(repo / "__pycache__", ignore_errors=True)
            after = command(
                [sys.executable, "-m", "pytest", "-q", "test_calculator.py"],
                repo,
                log,
            )
            if "1 passed" not in after.stdout + after.stderr:
                raise RuntimeError("Post-repair test output did not confirm one passing test")

            diff = command(["git", "diff", "--", "calculator.py"], repo, log)
            files = command(["git", "status", "--short"], repo, log)
            report.update({
                "status": "passed",
                "blacksmith": {
                    "mode": blacksmith_result["mode"],
                    "applied": blacksmith_result["applied"],
                    "created_file_exists": ignore_file.is_file(),
                    "created_file": ".gitignore",
                    "rank_before": blacksmith_result["before"]["rank"],
                    "rank_after": blacksmith_result["after"]["rank"],
                    "rank_change": blacksmith_result["rank_change"],
                },
                "action_runner": {
                    "status": mutation["status"],
                    "completed": mutation["completed"],
                    "executed": mutation["executed"],
                    "errors": mutation["errors"],
                    "policy_audit": mutation.get("policy_audit", []),
                },
                "test_evidence": {
                    "before_exit_code": before.returncode,
                    "before_failed_as_expected": True,
                    "after_exit_code": after.returncode,
                    "after_passed": True,
                    "test_file": "test_calculator.py",
                },
                "changed_files": ["calculator.py"],
                "hygiene_files_created": [".gitignore"],
                "working_tree_after_repair": files.stdout.splitlines(),
                "diff": diff.stdout,
                "limitations": [
                    "The patch content was supplied by this deterministic test harness, not generated by an AI model.",
                    "This proves the approved mutation engine can modify a file and the fixture test can verify it.",
                    "It does not prove Forge can autonomously diagnose and generate correct fixes for arbitrary repositories.",
                    "Blacksmith's autonomous repair demonstrated here is limited to safe create-if-absent hygiene files.",
                ],
            })
        write_evidence(output_dir, log, report)
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = f"{type(exc).__name__}: {exc}"
        log.append(f"EXPERIMENT FAILED: {report['error']}")
        write_evidence(output_dir, log, report)
        raise

    print(json.dumps({
        "status": "passed",
        "blacksmith_created": ".gitignore",
        "action_runner_modified": "calculator.py",
        "before_repair": "1 failed (expected)",
        "after_repair": "1 passed",
        "evidence_directory": str(output_dir),
        "model_inference": False,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
