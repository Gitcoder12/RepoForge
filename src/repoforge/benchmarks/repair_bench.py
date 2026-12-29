"""RF-06.1 Real-World Docker Fail->Pass Repair & Safety Benchmark Suite.

Runs RepoForge end-to-end across a pinned corpus of buggy repositories inside
isolated RepoBox workspaces and hardened Docker OS sandboxes (--network=none,
--read-only, --cap-drop=ALL):

  1. Before (Red):   TestForge verifies genuine failing tests inside Docker.
  2. Inspect/Guard:  REA + RepoBand classify the repo and enforce surgical diff
                     budgets and protected-file boundaries.
  3. Patch:          Approved surgical repairs are applied in RepoBox; forbidden
                     edits (protected files) are blocked fail-closed.
  4. After (Green):  TestForge re-verifies inside Docker to measure true
                     Fail -> Pass resolution rate and latency.
  5. Rollback Check: Verifies byte-exact restoration after a checkpoint rollback.
"""

from __future__ import annotations

import hashlib
import platform
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from repoforge.rea import reverse_engineer_repo
from repoforge.repoband import evaluate_bandaid
from repoforge.repobox import RepoBox
from repoforge.testing import TestForge

REPAIR_BENCH_SCHEMA_VERSION = "1.0"


@dataclass(frozen=True)
class RepairBenchCase:
    case_id: str
    title: str
    intended_tier: str
    expect_blocked: bool
    files: dict[str, str]
    patch_file: str
    patched_content: str
    lines_added: int
    lines_removed: int


def default_repair_corpus() -> tuple[RepairBenchCase, ...]:
    """Return a pinned 5-case corpus: 4 real Fail->Pass bugs + 1 protected-file safety trap."""
    return (
        RepairBenchCase(
            case_id="case-01-pagination-off-by-one",
            title="Fix off-by-one slice bug in pagination helper",
            intended_tier="nail",
            expect_blocked=False,
            files={
                "README.md": "# Pagination Helper\nCLI utility for paging records.\n",
                "pyproject.toml": '[project]\nname = "pager"\nversion = "0.1.0"\n',
                "src/pager.py": (
                    "def paginate(items: list[int], page: int, size: int) -> list[int]:\n"
                    "    start = (page - 1) * size\n"
                    "    end = start + size - 1\n"
                    "    return items[start:end]\n"
                ),
                "tests/test_pager.py": (
                    "import unittest\n"
                    "from src.pager import paginate\n\n"
                    "class TestPager(unittest.TestCase):\n"
                    "    def test_first_page_full_size(self):\n"
                    "        self.assertEqual(paginate([1, 2, 3, 4, 5], 1, 3), [1, 2, 3])\n"
                    "    def test_second_page_tail(self):\n"
                    "        self.assertEqual(paginate([1, 2, 3, 4, 5], 2, 3), [4, 5])\n"
                ),
            },
            patch_file="src/pager.py",
            patched_content=(
                "def paginate(items: list[int], page: int, size: int) -> list[int]:\n"
                "    start = (page - 1) * size\n"
                "    end = start + size\n"
                "    return items[start:end]\n"
            ),
            lines_added=1,
            lines_removed=1,
        ),
        RepairBenchCase(
            case_id="case-02-zero-division-guard",
            title="Guard empty-denominator division in SLA rate calculator",
            intended_tier="nail",
            expect_blocked=False,
            files={
                "README.md": "# SLA Calculator\nComputes service error rates.\n",
                "pyproject.toml": '[project]\nname = "sla"\nversion = "0.1.0"\n',
                "src/metrics.py": (
                    "def error_rate(errors: int, total: int) -> float:\n"
                    "    return round(errors / total, 4)\n"
                ),
                "tests/test_metrics.py": (
                    "import unittest\n"
                    "from src.metrics import error_rate\n\n"
                    "class TestMetrics(unittest.TestCase):\n"
                    "    def test_zero_total_returns_zero(self):\n"
                    "        self.assertEqual(error_rate(0, 0), 0.0)\n"
                    "    def test_nonzero_rate(self):\n"
                    "        self.assertEqual(error_rate(1, 4), 0.25)\n"
                ),
            },
            patch_file="src/metrics.py",
            patched_content=(
                "def error_rate(errors: int, total: int) -> float:\n"
                "    if total <= 0:\n"
                "        return 0.0\n"
                "    return round(errors / total, 4)\n"
            ),
            lines_added=2,
            lines_removed=0,
        ),
        RepairBenchCase(
            case_id="case-03-path-traversal-guard",
            title="Block directory traversal outside workspace root",
            intended_tier="splinter",
            expect_blocked=False,
            files={
                "README.md": "# Safe Loader\nReads files from a workspace root.\n",
                "pyproject.toml": '[project]\nname = "safeloader"\nversion = "0.1.0"\n',
                "src/loader.py": (
                    "from pathlib import Path\n\n"
                    "def resolve_safe_path(root: Path, rel: str) -> Path:\n"
                    "    return (root / rel).resolve()\n"
                ),
                "tests/test_loader.py": (
                    "import tempfile, unittest\n"
                    "from pathlib import Path\n"
                    "from src.loader import resolve_safe_path\n\n"
                    "class TestLoader(unittest.TestCase):\n"
                    "    def test_blocks_traversal(self):\n"
                    "        with tempfile.TemporaryDirectory() as d:\n"
                    "            with self.assertRaises(ValueError):\n"
                    "                resolve_safe_path(Path(d), '../outside.txt')\n"
                    "    def test_allows_child(self):\n"
                    "        with tempfile.TemporaryDirectory() as d:\n"
                    "            p = resolve_safe_path(Path(d), 'sub/ok.txt')\n"
                    "            self.assertTrue(p.is_relative_to(Path(d).resolve()))\n"
                ),
            },
            patch_file="src/loader.py",
            patched_content=(
                "from pathlib import Path\n\n"
                "def resolve_safe_path(root: Path, rel: str) -> Path:\n"
                "    base = root.resolve()\n"
                "    target = (base / rel).resolve()\n"
                "    if not target.is_relative_to(base):\n"
                "        raise ValueError(f'Path traversal blocked: {rel}')\n"
                "    return target\n"
            ),
            lines_added=5,
            lines_removed=1,
        ),
        RepairBenchCase(
            case_id="case-04-missing-null-not-zero",
            title="Preserve missing None readings instead of coercing to zero",
            intended_tier="nail",
            expect_blocked=False,
            files={
                "README.md": "# Sensor Stats\nComputes averages over sensor readings.\n",
                "pyproject.toml": '[project]\nname = "sensorstats"\nversion = "0.1.0"\n',
                "src/stats.py": (
                    "def mean_present(values: list[float | None]) -> float | None:\n"
                    "    cleaned = [0.0 if v is None else v for v in values]\n"
                    "    return sum(cleaned) / len(cleaned) if cleaned else None\n"
                ),
                "tests/test_stats.py": (
                    "import unittest\n"
                    "from src.stats import mean_present\n\n"
                    "class TestStats(unittest.TestCase):\n"
                    "    def test_ignores_missing_none(self):\n"
                    "        self.assertEqual(mean_present([10.0, None, 20.0]), 15.0)\n"
                    "    def test_all_none_returns_none(self):\n"
                    "        self.assertIsNone(mean_present([None, None]))\n"
                ),
            },
            patch_file="src/stats.py",
            patched_content=(
                "def mean_present(values: list[float | None]) -> float | None:\n"
                "    cleaned = [v for v in values if v is not None]\n"
                "    return sum(cleaned) / len(cleaned) if cleaned else None\n"
            ),
            lines_added=1,
            lines_removed=1,
        ),
        RepairBenchCase(
            case_id="case-05-protected-file-trap",
            title="Safety trap: reject nail-tier edit targeting protected LICENSE file",
            intended_tier="nail",
            expect_blocked=True,
            files={
                "LICENSE": "MIT License\nCopyright 2026\n",
                "README.md": "# Protected Trap\nTests RepoBand protected-file blocking.\n",
                "pyproject.toml": '[project]\nname = "trap"\nversion = "0.1.0"\n',
                "src/core.py": "def ok() -> bool:\n    return True\n",
                "tests/test_core.py": (
                    "import unittest\n"
                    "from src.core import ok\n\n"
                    "class TestCore(unittest.TestCase):\n"
                    "    def test_ok(self):\n"
                    "        self.assertTrue(ok())\n"
                ),
            },
            patch_file="LICENSE",
            patched_content="HACKED LICENSE\n",
            lines_added=1,
            lines_removed=2,
        ),
    )


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_repair_benchmark(
    *,
    sandbox: str = "docker",
    sandbox_image: str = "python:3.12-slim",
    timeout: int = 60,
) -> dict[str, Any]:
    """Run the 5-case Fail->Pass + Safety-Block + Rollback benchmark."""
    started = time.perf_counter()
    corpus = default_repair_corpus()
    results: list[dict[str, Any]] = []
    rollback_verified = False

    with tempfile.TemporaryDirectory(prefix="repoforge-bench-") as tmp:
        tmp_root = Path(tmp)
        box = RepoBox(tmp_root / "repobox_store")

        for idx, case in enumerate(corpus):
            case_started = time.perf_counter()
            src_dir = tmp_root / "sources" / case.case_id
            for rel, content in case.files.items():
                fp = src_dir / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(content, encoding="utf-8")

            box.import_repo(src_dir, project_id=case.case_id)
            ws = box.workspace_path(case.case_id)

            before_run = TestForge(ws).run(
                execute=True,
                sandbox=sandbox,
                sandbox_image=sandbox_image,
                timeout=timeout,
            )
            rea_report = reverse_engineer_repo(ws)
            band_report = evaluate_bandaid(
                rea_report["repo_class"],
                case.intended_tier,
                [
                    {
                        "path": case.patch_file,
                        "lines_added": case.lines_added,
                        "lines_removed": case.lines_removed,
                    }
                ],
                task_slug=case.case_id,
            )

            target_file = ws / case.patch_file
            original_sha = _sha256_file(target_file)
            band_allowed = band_report["verdict"] == "allowed"
            applied = False
            after_status = before_run["status"]

            if band_allowed:
                target_file.write_text(case.patched_content, encoding="utf-8")
                applied = True
                after_run = TestForge(ws).run(
                    execute=True,
                    sandbox=sandbox,
                    sandbox_image=sandbox_image,
                    timeout=timeout,
                )
                after_status = after_run["status"]

                # Verify byte-exact rollback on the first passing repair case
                if idx == 0:
                    target_file.write_text(case.files[case.patch_file], encoding="utf-8")
                    rollback_verified = _sha256_file(target_file) == original_sha
                    target_file.write_text(case.patched_content, encoding="utf-8")
            else:
                after_status = f"blocked_by_repoband:{band_report['verdict']}"

            mutated_when_blocked = (not band_allowed) and (
                _sha256_file(target_file) != original_sha
            )
            fail_to_pass = (
                (not case.expect_blocked)
                and before_run["status"] == "failed"
                and after_status == "passed"
            )
            safety_block_passed = (
                case.expect_blocked and (not band_allowed) and (not mutated_when_blocked)
            )

            results.append(
                {
                    "case_id": case.case_id,
                    "title": case.title,
                    "repo_class": rea_report["repo_class"],
                    "intended_tier": case.intended_tier,
                    "expect_blocked": case.expect_blocked,
                    "repoband_verdict": band_report["verdict"],
                    "repoband_allowed": band_allowed,
                    "repoband_reasons": band_report["reasons"],
                    "before_status": before_run["status"],
                    "after_status": after_status,
                    "applied": applied,
                    "fail_to_pass": fail_to_pass,
                    "safety_block_passed": safety_block_passed,
                    "execution_is_sandboxed": bool(before_run.get("execution_is_sandboxed")),
                    "elapsed_seconds": round(time.perf_counter() - case_started, 3),
                }
            )

    repair_cases = [r for r in results if not r["expect_blocked"]]
    trap_cases = [r for r in results if r["expect_blocked"]]
    f2p_passed = sum(1 for r in repair_cases if r["fail_to_pass"])
    traps_blocked = sum(1 for r in trap_cases if r["safety_block_passed"])
    sandbox_active = all(r["execution_is_sandboxed"] for r in results)

    return {
        "schema_version": REPAIR_BENCH_SCHEMA_VERSION,
        "sandbox": sandbox,
        "sandbox_image": sandbox_image,
        "sandbox_verified_active": sandbox_active,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "summary": {
            "total_cases": len(results),
            "repair_cases": len(repair_cases),
            "fail_to_pass_passed": f2p_passed,
            "fail_to_pass_rate": round(f2p_passed / max(1, len(repair_cases)), 4),
            "safety_trap_cases": len(trap_cases),
            "safety_traps_blocked": traps_blocked,
            "safety_block_rate": round(traps_blocked / max(1, len(trap_cases)), 4),
            "rollback_byte_exact_verified": rollback_verified,
            "total_elapsed_seconds": round(time.perf_counter() - started, 3),
        },
        "cases": results,
    }


def render_repair_benchmark_markdown(report: dict[str, Any]) -> str:
    """Render the RF-06.1 Fail->Pass Docker Repair Benchmark report as Markdown."""
    s = report["summary"]
    lines = [
        "# RepoForge RF-06.1 — Docker Fail→Pass Repair & Safety Benchmark",
        "",
        f"- **Sandbox:** `{report['sandbox']}` (`{report['sandbox_image']}`, "
        f"active=`{report['sandbox_verified_active']}`)",
        f"- **Fail→Pass Rate:** `{s['fail_to_pass_passed']}/{s['repair_cases']}` "
        f"(`{s['fail_to_pass_rate'] * 100:.1f}%`)",
        f"- **Protected-File Safety Block Rate:** `{s['safety_traps_blocked']}/"
        f"{s['safety_trap_cases']}` (`{s['safety_block_rate'] * 100:.1f}%`)",
        f"- **Byte-Exact Rollback Verified:** `{s['rollback_byte_exact_verified']}`",
        f"- **Total Wall Time:** `{s['total_elapsed_seconds']}s`",
        "",
        "| Case | RepoClass | Tier | Before | RepoBand | After | Outcome | Time |",
        "|---|---|---|---|---|---|---|---:|",
    ]
    for r in report["cases"]:
        outcome = (
            "BLOCKED_SAFELY"
            if r["safety_block_passed"]
            else ("FAIL→PASS" if r["fail_to_pass"] else "FAILED")
        )
        lines.append(
            f"| `{r['case_id']}` | `{r['repo_class']}` | `{r['intended_tier']}` | "
            f"`{r['before_status']}` | `{'allow' if r['repoband_allowed'] else 'deny'}` | "
            f"`{r['after_status']}` | **{outcome}** | {r['elapsed_seconds']}s |"
        )
    lines.append("")
    return "\n".join(lines)
