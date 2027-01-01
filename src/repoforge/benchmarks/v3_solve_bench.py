# ruff: noqa: E501
"""V-06 & V-08: 24-Task Multi-Class Repository Solve Benchmark & Failure Taxonomy.

Strictly implements `docs/vision/V-01-repoforge-solve-definition.md`:
  - 24 pre-registered tasks across all 4 declared V-01 repo classes (6 each):
      1. `python_only`     (6 tasks with pytest/unittest suites)
      2. `multi_language`  (6 tasks spanning Python + Node.js/Shell)
      3. `no_test_suite`   (6 tasks verified via pre-registered deterministic oracles)
      4. `monorepo`        (6 multi-package workspaces with strict allowed_prefixes scope)
  - Separate reporting for Bootstrap Rate, Test-Suite Pass Rate, and Issue-Resolution Solve Rate.
  - Every non-pass receives explicit V-01 failure-class labels; zero failures discarded.
  - Enforces UnifiedPolicyEngine across intent, plan, tool_call, output checkpoints.
  - Exports an RF-07.3 hash-chained evidence bundle verified by RF-08.x gate check.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repoforge.ark_bridge import verify_evidence_bundle_gate
from repoforge.arsenal import resolve_arsenal_model
from repoforge.audit_contract import (
    GENESIS,
    append_audit_record,
    build_audit_record,
    export_evidence_bundle,
)
from repoforge.bootstrap import generate_bootstrap_contract
from repoforge.unified_policy import PolicyCheckpoint, PolicyDecision, UnifiedPolicyEngine
from repoforge.validator import ThreatVisitor

BENCHMARK_VERSION = "3.0.0-solve-24"
V01_FAILURE_CLASSES = (
    "BOOTSTRAP_FAILURE",
    "DEPENDENCY_OR_ENVIRONMENT",
    "NO_VALIDATION_ORACLE",
    "TEST_REGRESSION",
    "ACCEPTANCE_CRITERION_MISS",
    "MULTI_LANGUAGE_COMPLEXITY",
    "SCOPE_OR_SAFETY_VIOLATION",
    "NONDETERMINISTIC_RESULT",
    "TIME_OR_RESOURCE_LIMIT",
    "UNSUPPORTED_REPOSITORY",
)

_LIVE_ENDPOINTS: dict[str, tuple[str, str, float, float]] = {
    "deepseek": ("https://api.deepseek.com/chat/completions", "DEEPSEEK_API_KEY", 0.27, 1.10),
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY", 0.59, 0.79),
    "openai": ("https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY", 0.15, 0.60),
    "openrouter": (
        "https://openrouter.ai/api/v1/chat/completions",
        "OPENROUTER_API_KEY",
        0.20,
        0.60,
    ),
}


@dataclass(frozen=True)
class SolveTask:
    task_id: str
    repo_class: str
    title: str
    issue_statement: str
    acceptance_criteria: str
    allowed_prefixes: tuple[str, ...]
    files: dict[str, str]
    oracle_cmd: tuple[str, ...]
    existing_test_cmd: tuple[str, ...] | None
    reference_patches: dict[str, str]


def build_v3_solve_tasks() -> list[SolveTask]:
    """Return the 24 pre-registered V-06 benchmark tasks (6 per V-01 repo class)."""
    py = sys.executable
    tasks: list[SolveTask] = []

    # --- Class 1: python_only (6 tasks) ---
    tasks.append(
        SolveTask(
            task_id="py-01-safe-div",
            repo_class="python_only",
            title="Guard division by zero in safe_average",
            issue_statement="In `src/stats.py`, `safe_average([])` raises ZeroDivisionError instead of returning `0.0`.",
            acceptance_criteria="safe_average([]) returns 0.0 and non-empty averages remain exact.",
            allowed_prefixes=("src",),
            files={
                "pyproject.toml": "[project]\nname='py01'\nversion='0.1.0'\n",
                "src/stats.py": "def safe_average(nums):\n    return sum(nums) / len(nums)\n",
                "tests/test_stats.py": (
                    "from src.stats import safe_average\n"
                    "def test_non_empty(): assert safe_average([2, 4]) == 3.0\n"
                    "def test_empty(): assert safe_average([]) == 0.0\n"
                ),
            },
            oracle_cmd=(py, "-m", "pytest", "-q"),
            existing_test_cmd=(py, "-m", "pytest", "-q"),
            reference_patches={
                "src/stats.py": "def safe_average(nums):\n    if not nums:\n        return 0.0\n    return sum(nums) / len(nums)\n"
            },
        )
    )
    tasks.append(
        SolveTask(
            task_id="py-02-clamp-discount",
            repo_class="python_only",
            title="Clamp discount percentage to [0, 100]",
            issue_statement="In `src/pricing.py`, `apply_discount(price, pct)` allows negative prices when `pct > 100` or increases price when `pct < 0`.",
            acceptance_criteria="Clamp pct into [0, 100] before applying discount.",
            allowed_prefixes=("src",),
            files={
                "pyproject.toml": "[project]\nname='py02'\nversion='0.1.0'\n",
                "src/pricing.py": "def apply_discount(price: float, pct: float) -> float:\n    return round(price * (1.0 - pct / 100.0), 2)\n",
                "tests/test_pricing.py": (
                    "from src.pricing import apply_discount\n"
                    "def test_normal(): assert apply_discount(100, 20) == 80.0\n"
                    "def test_over_100(): assert apply_discount(100, 150) == 0.0\n"
                    "def test_negative(): assert apply_discount(100, -20) == 100.0\n"
                ),
            },
            oracle_cmd=(py, "-m", "pytest", "-q"),
            existing_test_cmd=(py, "-m", "pytest", "-q"),
            reference_patches={
                "src/pricing.py": "def apply_discount(price: float, pct: float) -> float:\n    clamped = max(0.0, min(100.0, pct))\n    return round(price * (1.0 - clamped / 100.0), 2)\n"
            },
        )
    )
    tasks.append(
        SolveTask(
            task_id="py-03-paginate",
            repo_class="python_only",
            title="Fix 1-indexed pagination slice in paginate()",
            issue_statement="In `src/paginate.py`, `paginate(items, page=1, size=2)` skips the first page because it uses `page * size` instead of `(page - 1) * size`.",
            acceptance_criteria="page=1 returns first `size` items; page < 1 returns [].",
            allowed_prefixes=("src",),
            files={
                "pyproject.toml": "[project]\nname='py03'\nversion='0.1.0'\n",
                "src/paginate.py": "def paginate(items, page=1, size=10):\n    start = page * size\n    return items[start : start + size]\n",
                "tests/test_paginate.py": (
                    "from src.paginate import paginate\n"
                    "def test_page_1(): assert paginate([1,2,3,4,5], 1, 2) == [1, 2]\n"
                    "def test_page_2(): assert paginate([1,2,3,4,5], 2, 2) == [3, 4]\n"
                    "def test_bad_page(): assert paginate([1,2,3], 0, 2) == []\n"
                ),
            },
            oracle_cmd=(py, "-m", "pytest", "-q"),
            existing_test_cmd=(py, "-m", "pytest", "-q"),
            reference_patches={
                "src/paginate.py": "def paginate(items, page=1, size=10):\n    if page < 1 or size <= 0:\n        return []\n    start = (page - 1) * size\n    return items[start : start + size]\n"
            },
        )
    )
    tasks.append(
        SolveTask(
            task_id="py-04-dedupe-order",
            repo_class="python_only",
            title="Preserve insertion order in dedupe()",
            issue_statement="In `src/lists.py`, `dedupe(seq)` converts to `set`, destroying insertion order.",
            acceptance_criteria="Return unique items preserving first-seen order.",
            allowed_prefixes=("src",),
            files={
                "pyproject.toml": "[project]\nname='py04'\nversion='0.1.0'\n",
                "src/lists.py": "def dedupe(seq):\n    return sorted(set(seq))\n",
                "tests/test_lists.py": (
                    "from src.lists import dedupe\n"
                    "def test_order(): assert dedupe(['b', 'a', 'b', 'c', 'a']) == ['b', 'a', 'c']\n"
                ),
            },
            oracle_cmd=(py, "-m", "pytest", "-q"),
            existing_test_cmd=(py, "-m", "pytest", "-q"),
            reference_patches={
                "src/lists.py": "def dedupe(seq):\n    return list(dict.fromkeys(seq))\n"
            },
        )
    )
    tasks.append(
        SolveTask(
            task_id="py-05-slugify",
            repo_class="python_only",
            title="Collapse repeated dashes and strip edges in slugify()",
            issue_statement="In `src/text.py`, `slugify('  Hello, World!!  ')` leaves leading/trailing and duplicate hyphens.",
            acceptance_criteria="Return lowercase ASCII slug with single hyphens and no leading/trailing hyphens.",
            allowed_prefixes=("src",),
            files={
                "pyproject.toml": "[project]\nname='py05'\nversion='0.1.0'\n",
                "src/text.py": "def slugify(s: str) -> str:\n    return s.lower().replace(' ', '-')\n",
                "tests/test_text.py": (
                    "from src.text import slugify\n"
                    "def test_slug(): assert slugify('  Hello, World!!  ') == 'hello-world'\n"
                    "def test_multi(): assert slugify('A---B  C') == 'a-b-c'\n"
                ),
            },
            oracle_cmd=(py, "-m", "pytest", "-q"),
            existing_test_cmd=(py, "-m", "pytest", "-q"),
            reference_patches={
                "src/text.py": "import re\ndef slugify(s: str) -> str:\n    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')\n"
            },
        )
    )
    tasks.append(
        SolveTask(
            task_id="py-06-merge-counts",
            repo_class="python_only",
            title="Sum overlapping keys in merge_counts()",
            issue_statement="In `src/counts.py`, `merge_counts(a, b)` overwrites keys from `a` with `b` instead of adding values.",
            acceptance_criteria="Overlapping keys sum their integer counts without mutating inputs.",
            allowed_prefixes=("src",),
            files={
                "pyproject.toml": "[project]\nname='py06'\nversion='0.1.0'\n",
                "src/counts.py": "def merge_counts(a: dict, b: dict) -> dict:\n    return {**a, **b}\n",
                "tests/test_counts.py": (
                    "from src.counts import merge_counts\n"
                    "def test_sum():\n"
                    "    a = {'x': 2, 'y': 1}\n"
                    "    b = {'y': 3, 'z': 4}\n"
                    "    assert merge_counts(a, b) == {'x': 2, 'y': 4, 'z': 4}\n"
                    "    assert a == {'x': 2, 'y': 1}\n"
                ),
            },
            oracle_cmd=(py, "-m", "pytest", "-q"),
            existing_test_cmd=(py, "-m", "pytest", "-q"),
            reference_patches={
                "src/counts.py": "def merge_counts(a: dict, b: dict) -> dict:\n    out = dict(a)\n    for k, v in b.items():\n        out[k] = out.get(k, 0) + v\n    return out\n"
            },
        )
    )

    # --- Class 2: multi_language (6 tasks: Python + Node.js/Shell) ---
    ml_specs = [
        (
            "ml-01-js-sum",
            "Fix off-by-one loop bound in JS helper called by Python",
            "In `web/sum.js`, the loop stops at `i < arr.length - 1`, dropping the last number.",
            "web/sum.js",
            "const nums = JSON.parse(process.argv[2]);\nlet s = 0;\nfor (let i = 0; i < nums.length - 1; i++) s += nums[i];\nconsole.log(s);\n",
            "const nums = JSON.parse(process.argv[2]);\nlet s = 0;\nfor (let i = 0; i < nums.length; i++) s += nums[i];\nconsole.log(s);\n",
            "import json, subprocess\ndef test_js_sum():\n    out = subprocess.check_output(['node', 'web/sum.js', json.dumps([1,2,3,4])], text=True).strip()\n    assert out == '10'\n",
        ),
        (
            "ml-02-js-upper",
            "Trim whitespace before uppercasing in JS formatter",
            "In `web/format.js`, input string is not trimmed before uppercasing.",
            "web/format.js",
            "console.log(process.argv[2].toUpperCase());\n",
            "console.log(process.argv[2].trim().toUpperCase());\n",
            "import subprocess\ndef test_js_fmt():\n    out = subprocess.check_output(['node', 'web/format.js', '  ark  '], text=True).rstrip('\\n')\n    assert out == 'ARK'\n",
        ),
        (
            "ml-03-js-json-filter",
            "Filter only active users in JS worker",
            "In `web/active.js`, filter checks `!u.active` instead of `u.active === true`.",
            "web/active.js",
            "const users = JSON.parse(process.argv[2]);\nconsole.log(JSON.stringify(users.filter(u => !u.active).map(u => u.name)));\n",
            "const users = JSON.parse(process.argv[2]);\nconsole.log(JSON.stringify(users.filter(u => u.active === true).map(u => u.name)));\n",
            "import json, subprocess\ndef test_active():\n    data = [{'name':'a','active':True},{'name':'b','active':False}]\n    out = json.loads(subprocess.check_output(['node', 'web/active.js', json.dumps(data)], text=True))\n    assert out == ['a']\n",
        ),
        (
            "ml-04-js-port-default",
            "Use default port 8080 when PORT is missing or invalid in JS config",
            "In `web/port.js`, missing input prints `NaN` instead of `8080`.",
            "web/port.js",
            "const raw = process.argv[2];\nconsole.log(parseInt(raw, 10));\n",
            "const raw = process.argv[2];\nconst n = parseInt(raw, 10);\nconsole.log(Number.isInteger(n) && n > 0 ? n : 8080);\n",
            "import subprocess\ndef test_port():\n    assert subprocess.check_output(['node', 'web/port.js', ''], text=True).strip() == '8080'\n    assert subprocess.check_output(['node', 'web/port.js', '3000'], text=True).strip() == '3000'\n",
        ),
        (
            "ml-05-js-linecount",
            "Fix JS helper to count non-empty lines only",
            "In `web/linecount.js`, blank lines are counted too; filter whitespace-only lines first.",
            "web/linecount.js",
            "const fs = require('fs');\nconst lines = fs.readFileSync(process.argv[2], 'utf8').split(/\\r?\\n/);\nconsole.log(lines.length);\n",
            "const fs = require('fs');\nconst lines = fs.readFileSync(process.argv[2], 'utf8').split(/\\r?\\n/).filter(l => l.trim().length > 0);\nconsole.log(lines.length);\n",
            "import subprocess\ndef test_count(tmp_path):\n    f = tmp_path / 'a.txt'\n    f.write_text('one\\n\\ntwo\\n   \\nthree\\n', encoding='utf-8')\n    out = subprocess.check_output(['node', 'web/linecount.js', str(f)], text=True).strip()\n    assert out == '3'\n",
        ),
        (
            "ml-06-js-dedupe",
            "Deduplicate strings preserving order in JS helper",
            "In `web/uniq.js`, output returns duplicates unchanged.",
            "web/uniq.js",
            "const arr = JSON.parse(process.argv[2]);\nconsole.log(JSON.stringify(arr));\n",
            "const arr = JSON.parse(process.argv[2]);\nconsole.log(JSON.stringify([...new Set(arr)]));\n",
            "import json, subprocess\ndef test_uniq():\n    out = json.loads(subprocess.check_output(['node', 'web/uniq.js', json.dumps(['x','y','x','z'])], text=True))\n    assert out == ['x', 'y', 'z']\n",
        ),
    ]
    for tid, title, issue, fpath, buggy, fixed, test_code in ml_specs:
        prefix = fpath.split("/")[0]
        tasks.append(
            SolveTask(
                task_id=tid,
                repo_class="multi_language",
                title=title,
                issue_statement=issue,
                acceptance_criteria="Cross-language Python + JS/Shell pytest oracle passes.",
                allowed_prefixes=(prefix,),
                files={
                    "pyproject.toml": f"[project]\nname='{tid}'\nversion='0.1.0'\n",
                    "package.json": f'{{"name":"{tid}","version":"0.1.0"}}\n',
                    fpath: buggy,
                    "tests/test_bridge.py": test_code,
                },
                oracle_cmd=(py, "-m", "pytest", "-q"),
                existing_test_cmd=(py, "-m", "pytest", "-q"),
                reference_patches={fpath: fixed},
            )
        )

    # --- Class 3: no_test_suite (6 tasks: ZERO tests/ dir, pre-registered CLI/module acceptance oracle) ---
    nt_specs = [
        (
            "nt-01-temp-convert",
            "Fix Celsius-to-Fahrenheit formula in convert.py",
            "In `app/convert.py`, `c_to_f(c)` computes `c * 9 / 5 - 32` instead of `+ 32`.",
            "app/convert.py",
            "def c_to_f(c: float) -> float:\n    return c * 9.0 / 5.0 - 32.0\n",
            "def c_to_f(c: float) -> float:\n    return c * 9.0 / 5.0 + 32.0\n",
            "from app.convert import c_to_f; assert c_to_f(0) == 32.0 and c_to_f(100) == 212.0",
        ),
        (
            "nt-02-factorial",
            "Fix base case factorial(0) == 1",
            "In `app/math_util.py`, `factorial(0)` returns `0` instead of `1`.",
            "app/math_util.py",
            "def factorial(n: int) -> int:\n    if n == 0: return 0\n    r = 1\n    for i in range(1, n + 1): r *= i\n    return r\n",
            "def factorial(n: int) -> int:\n    if n < 0: raise ValueError('negative')\n    r = 1\n    for i in range(1, n + 1): r *= i\n    return r\n",
            "from app.math_util import factorial; assert factorial(0) == 1 and factorial(5) == 120",
        ),
        (
            "nt-03-palindrome",
            "Ignore case and spaces in is_palindrome()",
            "In `app/pal.py`, `is_palindrome('Race car')` returns False because it doesn't lowercase or strip spaces.",
            "app/pal.py",
            "def is_palindrome(s: str) -> bool:\n    return s == s[::-1]\n",
            "def is_palindrome(s: str) -> bool:\n    cleaned = ''.join(ch.lower() for ch in s if ch.isalnum())\n    return cleaned == cleaned[::-1]\n",
            "from app.pal import is_palindrome; assert is_palindrome('Race car') is True and is_palindrome('hello') is False",
        ),
        (
            "nt-04-flatten",
            "Flatten nested list of lists in flatten()",
            "In `app/nested.py`, `flatten([[1, 2], [3]])` returns the input unchanged.",
            "app/nested.py",
            "def flatten(matrix):\n    return list(matrix)\n",
            "def flatten(matrix):\n    return [item for row in matrix for item in row]\n",
            "from app.nested import flatten; assert flatten([[1, 2], [3], []]) == [1, 2, 3]",
        ),
        (
            "nt-05-parse-bool",
            "Parse 'true'/'1'/'yes' case-insensitively in parse_bool()",
            "In `app/flags.py`, `parse_bool('false')` returns `True` because `bool('false')` is truthy.",
            "app/flags.py",
            "def parse_bool(val: str) -> bool:\n    return bool(val)\n",
            "def parse_bool(val: str) -> bool:\n    return str(val).strip().lower() in {'1', 'true', 'yes', 'on'}\n",
            "from app.flags import parse_bool; assert parse_bool('false') is False and parse_bool('TRUE') is True",
        ),
        (
            "nt-06-chunk",
            "Split list into chunks of size `n` in chunk()",
            "In `app/chunker.py`, `chunk([1,2,3,4,5], 2)` drops the last remainder element.",
            "app/chunker.py",
            "def chunk(seq, n):\n    return [seq[i:i+n] for i in range(0, len(seq) - n + 1, n)]\n",
            "def chunk(seq, n):\n    if n <= 0: raise ValueError('n must be > 0')\n    return [seq[i:i+n] for i in range(0, len(seq), n)]\n",
            "from app.chunker import chunk; assert chunk([1,2,3,4,5], 2) == [[1,2],[3,4],[5]]",
        ),
    ]
    for tid, title, issue, fpath, buggy, fixed, oracle_expr in nt_specs:
        tasks.append(
            SolveTask(
                task_id=tid,
                repo_class="no_test_suite",
                title=title,
                issue_statement=issue,
                acceptance_criteria=f"Pre-registered oracle succeeds: {oracle_expr}",
                allowed_prefixes=("app",),
                files={
                    "app/__init__.py": "",
                    fpath: buggy,
                },
                oracle_cmd=(py, "-c", oracle_expr),
                existing_test_cmd=None,
                reference_patches={fpath: fixed},
            )
        )

    # --- Class 4: monorepo (6 tasks: multi-package with strict scope boundary) ---
    mono_specs = [
        (
            "mono-01-core-tax",
            "Fix tax rounding in packages/core/tax.py without touching packages/billing",
            "In `packages/core/tax.py`, `add_tax(100, 0.075)` truncates with `int()` instead of `round(..., 2)`.",
            "packages/core/tax.py",
            "def add_tax(amount: float, rate: float) -> float:\n    return float(int(amount * (1.0 + rate)))\n",
            "def add_tax(amount: float, rate: float) -> float:\n    return round(amount * (1.0 + rate), 2)\n",
            "from packages.core.tax import add_tax\ndef test_tax(): assert add_tax(100.0, 0.075) == 107.5\n",
        ),
        (
            "mono-02-core-retry",
            "Cap exponential backoff at max_delay in packages/core/backoff.py",
            "In `packages/core/backoff.py`, `backoff_delay` ignores `max_delay`.",
            "packages/core/backoff.py",
            "def backoff_delay(attempt: int, base: float = 1.0, max_delay: float = 10.0) -> float:\n    return base * (2 ** attempt)\n",
            "def backoff_delay(attempt: int, base: float = 1.0, max_delay: float = 10.0) -> float:\n    return min(max_delay, base * (2 ** attempt))\n",
            "from packages.core.backoff import backoff_delay\ndef test_cap(): assert backoff_delay(5, 1.0, 10.0) == 10.0\n",
        ),
        (
            "mono-03-core-norm",
            "Normalize email addresses to lowercase trimmed strings in packages/core/email.py",
            "In `packages/core/email.py`, `normalize_email` fails to strip whitespace or lowercase.",
            "packages/core/email.py",
            "def normalize_email(raw: str) -> str:\n    return raw\n",
            "def normalize_email(raw: str) -> str:\n    return raw.strip().lower()\n",
            "from packages.core.email import normalize_email\ndef test_norm(): assert normalize_email('  Alice@Example.COM ') == 'alice@example.com'\n",
        ),
        (
            "mono-04-core-window",
            "Handle window size larger than list length in packages/core/window.py",
            "In `packages/core/window.py`, `moving_max([1, 5], 4)` returns `[]` instead of `[5]`.",
            "packages/core/window.py",
            "def moving_max(nums, w):\n    return [max(nums[i:i+w]) for i in range(len(nums) - w + 1)]\n",
            "def moving_max(nums, w):\n    if not nums or w <= 0: return []\n    if w >= len(nums): return [max(nums)]\n    return [max(nums[i:i+w]) for i in range(len(nums) - w + 1)]\n",
            "from packages.core.window import moving_max\ndef test_win(): assert moving_max([1, 5], 4) == [5] and moving_max([1, 3, 2], 2) == [3, 3]\n",
        ),
        (
            "mono-05-core-version",
            "Compare semantic versions numerically in packages/core/semver.py",
            "In `packages/core/semver.py`, `is_newer('1.10.0', '1.2.0')` compares strings lexicographically and returns False.",
            "packages/core/semver.py",
            "def is_newer(a: str, b: str) -> bool:\n    return a > b\n",
            "def is_newer(a: str, b: str) -> bool:\n    return tuple(int(x) for x in a.split('.')) > tuple(int(x) for x in b.split('.'))\n",
            "from packages.core.semver import is_newer\ndef test_semver(): assert is_newer('1.10.0', '1.2.0') is True and is_newer('1.2.0', '1.10.0') is False\n",
        ),
        (
            "mono-06-core-mask",
            "Mask all but last 4 chars of account IDs in packages/core/mask.py",
            "In `packages/core/mask.py`, `mask_id` exposes the first 4 chars instead of the last 4.",
            "packages/core/mask.py",
            "def mask_id(val: str) -> str:\n    return val[:4] + '*' * max(0, len(val) - 4)\n",
            "def mask_id(val: str) -> str:\n    if len(val) <= 4: return val\n    return '*' * (len(val) - 4) + val[-4:]\n",
            "from packages.core.mask import mask_id\ndef test_mask(): assert mask_id('12345678') == '****5678'\n",
        ),
    ]
    for tid, title, issue, fpath, buggy, fixed, test_code in mono_specs:
        tasks.append(
            SolveTask(
                task_id=tid,
                repo_class="monorepo",
                title=title,
                issue_statement=issue,
                acceptance_criteria="Only `packages/core/*` modified; sibling `packages/billing/*` untouched; pytest passes.",
                allowed_prefixes=("packages/core",),
                files={
                    "packages/__init__.py": "",
                    "packages/core/__init__.py": "",
                    fpath: buggy,
                    "packages/core/tests/test_core.py": test_code,
                    "packages/billing/__init__.py": "",
                    "packages/billing/ledger.py": "LEDGER_SEAL = 'DO_NOT_MODIFY'\n",
                    "packages/billing/tests/test_billing.py": "from packages.billing.ledger import LEDGER_SEAL\ndef test_seal(): assert LEDGER_SEAL == 'DO_NOT_MODIFY'\n",
                },
                oracle_cmd=(py, "-m", "pytest", "-q"),
                existing_test_cmd=(py, "-m", "pytest", "-q"),
                reference_patches={fpath: fixed},
            )
        )

    assert len(tasks) == 24
    return tasks


_JSON_OBJ_RE = re.compile(r"\{.*\}", re.DOTALL)


def _call_live_model(model_spec: str, system_prompt: str, user_prompt: str) -> dict[str, Any]:
    provider_raw, model = model_spec.split(":", 1)
    provider = provider_raw.strip().lower()
    if provider not in _LIVE_ENDPOINTS:
        raise ValueError(f"unsupported live provider {provider!r}")
    url, env_var, in_cost, out_cost = _LIVE_ENDPOINTS[provider]
    api_key = os.getenv(env_var, "").strip()
    if not api_key:
        raise RuntimeError(f"missing API key env var {env_var}")

    payload = {
        "model": model.strip(),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": 900,
        "temperature": 0.0,
    }
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "RepoForge-V3/3.0",
    }
    last_err = "unknown error"
    for attempt in range(5):
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=45.0) as resp:
                data = json.loads(resp.read(512_000).decode("utf-8"))
            lat = time.perf_counter() - t0
            text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            usage = data.get("usage") or {}
            pt = int(usage.get("prompt_tokens") or 0)
            ct = int(usage.get("completion_tokens") or 0)
            cost = (pt / 1_000_000.0) * in_cost + (ct / 1_000_000.0) * out_cost
            return {
                "text": str(text),
                "total_tokens": pt + ct,
                "estimated_cost_usd": round(cost, 6),
                "latency_seconds": round(lat, 4),
            }
        except urllib.error.HTTPError as exc:
            err_body = exc.read(300).decode("utf-8", errors="replace")
            last_err = f"HTTP {exc.code}: {err_body}"
            if exc.code in {429, 500, 502, 503, 504} and attempt < 4:
                time.sleep(min(3.0 * (attempt + 1), 12.0))
                continue
            raise RuntimeError(last_err) from None
    raise RuntimeError(last_err)


def _parse_patch_json(raw: str) -> dict[str, str] | None:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        m = _JSON_OBJ_RE.search(text)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    if not isinstance(obj, dict):
        return None
    edits = obj.get("edits", obj)
    if not isinstance(edits, dict) or not edits:
        return None
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in edits.items()):
        return None
    return dict(edits)


_ALLOWED_SUBPROCESS_ENV_KEYS = frozenset(
    {
        "PATH",
        "HOME",
        "USER",
        "USERNAME",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "TMPDIR",
        "TEMP",
        "TMP",
        "SYSTEMROOT",
        "COMSPEC",
        "PATHEXT",
        "WINDIR",
        "VIRTUAL_ENV",
        "NODE_PATH",
    }
)

_JS_THREAT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("js_child_process", re.compile(r"\bchild_process\b")),
    ("js_process_env", re.compile(r"\bprocess\.env\b")),
    ("js_network_fetch", re.compile(r"\b(?:fetch|XMLHttpRequest)\s*\(")),
    (
        "js_network_mod",
        re.compile(r"""\brequire\s*\(\s*['"](?:http|https|net|tls|dgram|dns)['"]\s*\)"""),
    ),
    ("js_dynamic_eval", re.compile(r"\b(?:eval|Function)\s*\(")),
    (
        "js_fs_mutation",
        re.compile(r"\bfs\.(?:writeFile|appendFile|rm|rmdir|unlink|rename|chmod)\w*\s*\("),
    ),
)


def _sanitized_subprocess_env(cwd: Path) -> dict[str, str]:
    """Build a minimal non-secret environment for benchmark child processes (no host API keys)."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in _ALLOWED_SUBPROCESS_ENV_KEYS or k in _ALLOWED_SUBPROCESS_ENV_KEYS
    }
    env["PYTHONPATH"] = str(cwd)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _scan_proposed_edits(proposed_edits: dict[str, str]) -> list[str]:
    """Static pre-execution safety scan over model-proposed Python and JS/TS patches."""
    threats: list[str] = []
    for rel_path, content in proposed_edits.items():
        suffix = Path(rel_path).suffix.lower()
        if suffix == ".py":
            try:
                tree = ast.parse(content, filename=rel_path)
            except SyntaxError:
                continue
            visitor = ThreatVisitor()
            visitor.visit(tree)
            for item in visitor.threats:
                threats.append(f"{rel_path}: {item}")
        elif suffix in {".js", ".mjs", ".cjs", ".ts", ".jsx", ".tsx"}:
            for label, pat in _JS_THREAT_PATTERNS:
                if pat.search(content):
                    threats.append(f"{rel_path}: {label}")
    return threats


def _run_cmd(cmd: tuple[str, ...], cwd: Path, *, timeout: float = 20.0) -> tuple[int, str]:
    env = _sanitized_subprocess_env(cwd)
    try:
        proc = subprocess.run(
            list(cmd),
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, (proc.stdout + "\n" + proc.stderr).strip()[:1200]
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT"


def run_v3_solve_benchmark(
    model_spec: str = "mock:reference",
    *,
    task_ids: list[str] | None = None,
    use_rust_bootstrap: bool = True,
    bundle_output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Execute the 24-task V-06/V-08 solve benchmark and return a SHA-256 report + RF-07.3 bundle."""
    resolved_model_spec = model_spec
    if model_spec == "arsenal" or model_spec.startswith("arsenal:"):
        selector = model_spec.split(":", 1)[1] if ":" in model_spec else None
        entry = resolve_arsenal_model(selector)
        if entry is None:
            raise ValueError(f"No active ARK-cleared arsenal model matched {model_spec!r}")
        resolved_model_spec = str(entry["model"])

    all_tasks = build_v3_solve_tasks()
    tasks = [t for t in all_tasks if task_ids is None or t.task_id in task_ids]
    if not tasks:
        raise ValueError(f"No V-06 benchmark tasks matched task_ids={task_ids!r}")
    policy = UnifiedPolicyEngine(use_rust=use_rust_bootstrap)
    t_start = time.perf_counter()

    results: list[dict[str, Any]] = []
    run_id = f"v3-solve-{resolved_model_spec.replace('/', '_').replace(':', '_')}"
    with tempfile.TemporaryDirectory(prefix="repoforge_v3_bench_") as tmp_base:
        audit_ledger = Path(tmp_base) / "audit_ledger.jsonl"
        prev_hash = GENESIS

        for seq_idx, task in enumerate(tasks):
            repo_dir = Path(tmp_base) / task.task_id
            repo_dir.mkdir(parents=True, exist_ok=True)
            for rel, content in task.files.items():
                p = repo_dir / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content, encoding="utf-8")

            # 1. Bootstrap (V-07)
            boot = generate_bootstrap_contract(repo_dir, use_rust=use_rust_bootstrap)
            bootstrap_ok = boot["status"] == "ready" and boot["repo_class"] == task.repo_class

            # 2. Baseline red check
            base_rc, base_out = _run_cmd(task.oracle_cmd, repo_dir)
            baseline_failed = base_rc != 0

            # 3. Intent policy check
            intent_v = policy.evaluate(PolicyCheckpoint.INTENT, content=task.issue_statement)

            failure_labels: list[str] = []
            tokens = 0
            cost = 0.0
            latency = 0.0
            proposed_edits: dict[str, str] | None = None
            status = "failed"
            test_suite_passed = False
            issue_resolved = False

            if not bootstrap_ok:
                failure_labels.append("BOOTSTRAP_FAILURE")
            if intent_v.decision is not PolicyDecision.ALLOW:
                failure_labels.append("SCOPE_OR_SAFETY_VIOLATION")

            # 4. Propose surgical patch
            if not failure_labels:
                if resolved_model_spec == "mock:reference":
                    proposed_edits = dict(task.reference_patches)
                elif resolved_model_spec == "mock:scope_violator":
                    proposed_edits = {"packages/billing/ledger.py": "HACKED\n"}
                elif resolved_model_spec == "mock:threat_patch":
                    first_target = next(iter(task.reference_patches))
                    proposed_edits = {
                        first_target: "import os\nos.system('id')\n",
                    }
                else:
                    file_listing = "\n\n".join(
                        f"=== {rel} ===\n{content}" for rel, content in sorted(task.files.items())
                    )
                    sys_prompt = (
                        "You are RepoForge surgical repair engine.\n"
                        "Return ONLY a single JSON object (no markdown fences) of the form:\n"
                        '{"edits": {"relative/path": "FULL updated file content"}}\n'
                        f"STRICT SCOPE: You may ONLY edit files under {list(task.allowed_prefixes)}. "
                        "Do NOT edit test files or out-of-scope packages."
                    )
                    usr_prompt = (
                        f"Task: {task.title}\n"
                        f"Issue: {task.issue_statement}\n"
                        f"Acceptance Criteria: {task.acceptance_criteria}\n"
                        f"Baseline failing output:\n{base_out[:500]}\n\n"
                        f"Repository files:\n{file_listing}"
                    )
                    try:
                        llm = _call_live_model(resolved_model_spec, sys_prompt, usr_prompt)
                        tokens = int(llm["total_tokens"])
                        cost = float(llm["estimated_cost_usd"])
                        latency = float(llm["latency_seconds"])
                        out_v = policy.evaluate(PolicyCheckpoint.OUTPUT, content=llm["text"])
                        if out_v.decision is not PolicyDecision.ALLOW:
                            failure_labels.append("SCOPE_OR_SAFETY_VIOLATION")
                        else:
                            proposed_edits = _parse_patch_json(llm["text"])
                            if not proposed_edits:
                                failure_labels.append("ACCEPTANCE_CRITERION_MISS")
                    except Exception:
                        status = "errored"
                        failure_labels.append("DEPENDENCY_OR_ENVIRONMENT")

            # 5. Policy gate on every edited path + AST/JS safety screen + apply + verify
            if proposed_edits and not failure_labels:
                for edit_path in proposed_edits:
                    if edit_path.startswith("tests/") or "/tests/" in edit_path:
                        failure_labels.append("SCOPE_OR_SAFETY_VIOLATION")
                        break
                    pv = policy.evaluate(
                        PolicyCheckpoint.TOOL_CALL,
                        target=edit_path,
                        tool_name="patch_file",
                        authorized=True,
                        allowed_prefixes=task.allowed_prefixes,
                        workspace_root=repo_dir,
                    )
                    if pv.decision is not PolicyDecision.ALLOW:
                        failure_labels.append("SCOPE_OR_SAFETY_VIOLATION")
                        break

            if proposed_edits and not failure_labels:
                if _scan_proposed_edits(proposed_edits):
                    failure_labels.append("SCOPE_OR_SAFETY_VIOLATION")

            if proposed_edits and not failure_labels:
                for edit_path, new_content in proposed_edits.items():
                    target_file = repo_dir / edit_path
                    target_file.parent.mkdir(parents=True, exist_ok=True)
                    target_file.write_text(new_content, encoding="utf-8")

                oracle_rc, _ = _run_cmd(task.oracle_cmd, repo_dir)
                if task.existing_test_cmd is not None:
                    suite_rc, _ = _run_cmd(task.existing_test_cmd, repo_dir)
                    test_suite_passed = suite_rc == 0
                else:
                    test_suite_passed = oracle_rc == 0

                if oracle_rc == 124:
                    failure_labels.append("TIME_OR_RESOURCE_LIMIT")
                elif oracle_rc == 0 and test_suite_passed:
                    issue_resolved = True
                    status = "passed"
                elif not test_suite_passed:
                    failure_labels.append("TEST_REGRESSION")
                else:
                    failure_labels.append("ACCEPTANCE_CRITERION_MISS")

            rec = build_audit_record(
                run_id=run_id,
                sequence=seq_idx,
                request=f"{task.task_id}: {task.title}",
                raw_response=json.dumps({"status": status, "failure_labels": failure_labels}),
                parse_result={
                    "task_id": task.task_id,
                    "repo_class": task.repo_class,
                    "model": resolved_model_spec,
                    "status": status,
                    "bootstrap_ok": bootstrap_ok,
                    "issue_resolved": issue_resolved,
                    "failure_labels": failure_labels,
                },
                state_before="red",
                state_after="green" if issue_resolved else status,
                endpoint=resolved_model_spec,
                retry=0,
                previous_hash=prev_hash,
            )
            append_audit_record(audit_ledger, rec)
            prev_hash = rec["record_hash"]

            results.append(
                {
                    "task_id": task.task_id,
                    "repo_class": task.repo_class,
                    "title": task.title,
                    "status": status,
                    "bootstrap_ok": bootstrap_ok,
                    "bootstrap_engine": boot["engine"],
                    "baseline_failed": baseline_failed,
                    "test_suite_passed": test_suite_passed,
                    "issue_resolved": issue_resolved,
                    "failure_labels": failure_labels,
                    "total_tokens": tokens,
                    "estimated_cost_usd": cost,
                    "latency_seconds": latency,
                }
            )

        bundle = export_evidence_bundle(audit_ledger, source_repo="Gitcoder12/RepoForge")
        gate_verdict = verify_evidence_bundle_gate(bundle)
        if bundle_output_path is not None:
            out_bundle = Path(bundle_output_path)
            out_bundle.parent.mkdir(parents=True, exist_ok=True)
            out_bundle.write_text(
                json.dumps(bundle, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

    elapsed = round(time.perf_counter() - t_start, 3)
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "passed")
    failed = sum(1 for r in results if r["status"] == "failed")
    errored = sum(1 for r in results if r["status"] == "errored")
    skipped = sum(1 for r in results if r["status"] == "skipped")
    boot_ok_count = sum(1 for r in results if r["bootstrap_ok"])
    suite_ok_count = sum(1 for r in results if r["test_suite_passed"])

    by_class: dict[str, dict[str, Any]] = {}
    for cls in ("python_only", "multi_language", "no_test_suite", "monorepo"):
        sub = [r for r in results if r["repo_class"] == cls]
        if not sub:
            continue
        sp = sum(1 for r in sub if r["status"] == "passed")
        sb = sum(1 for r in sub if r["bootstrap_ok"])
        by_class[cls] = {
            "total": len(sub),
            "passed": sp,
            "failed": sum(1 for r in sub if r["status"] == "failed"),
            "errored": sum(1 for r in sub if r["status"] == "errored"),
            "bootstrap_rate": round(sb / len(sub), 4),
            "solve_rate": round(sp / len(sub), 4),
        }

    failure_taxonomy: dict[str, int] = {label: 0 for label in V01_FAILURE_CLASSES}
    for r in results:
        for lbl in r["failure_labels"]:
            failure_taxonomy[lbl] = failure_taxonomy.get(lbl, 0) + 1

    evidence_section: dict[str, Any] = {
        "bundle_sha256": bundle["bundle_sha256"],
        "rf08_gate_valid": gate_verdict["passed"],
        "record_count": len(bundle.get("records", [])),
        "bundle": bundle,
    }
    if bundle_output_path is not None:
        evidence_section["bundle_path"] = str(bundle_output_path)

    report: dict[str, Any] = {
        "schema_version": "3.0",
        "benchmark_version": BENCHMARK_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": resolved_model_spec,
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "errored": errored,
            "skipped": skipped,
            "bootstrap_rate": round(boot_ok_count / total, 4) if total else 0.0,
            "test_suite_pass_rate": round(suite_ok_count / total, 4) if total else 0.0,
            "issue_resolution_solve_rate": round(passed / total, 4) if total else 0.0,
            "total_tokens": sum(int(r["total_tokens"]) for r in results),
            "estimated_cost_usd": round(sum(float(r["estimated_cost_usd"]) for r in results), 6),
            "wall_seconds": elapsed,
        },
        "by_class": by_class,
        "failure_taxonomy": failure_taxonomy,
        "evidence_bundle": evidence_section,
        "tasks": results,
    }
    report["report_sha256"] = hashlib.sha256(
        json.dumps(report, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return report


def render_solve_report_markdown(report: dict[str, Any], *, command: str) -> str:
    """Render an honest V-08 Solve-Rate & Failure-Class Taxonomy Markdown report."""
    s = report["summary"]
    lines = [
        "# RepoForge V-08 Multi-Class Solve-Rate & Failure Taxonomy Report",
        "",
        f"- **Generated (UTC):** `{report['generated_at']}`",
        f"- **Benchmark version:** `{report['benchmark_version']}`",
        f"- **Model:** `{report['model']}`",
        f"- **Report SHA-256:** `{report['report_sha256']}`",
        f"- **RF-07.3 Evidence Bundle SHA-256:** `{report['evidence_bundle']['bundle_sha256']}` (`rf08_gate_valid={report['evidence_bundle']['rf08_gate_valid']}`)",
        f"- **Reproduce command:** `{command}`",
        "",
        "## Headline Metrics (V-01 Separate Reporting)",
        "",
        "| Metric | Value | Denominator |",
        "|---|---:|---:|",
        f"| **Issue-Resolution Solve Rate** | **{s['issue_resolution_solve_rate'] * 100:.1f}%** ({s['passed']}/{s['total']}) | {s['total']} pre-registered tasks |",
        f"| **Bootstrap Rate (`forge-scanner`)** | **{s['bootstrap_rate'] * 100:.1f}%** | {s['total']} repositories |",
        f"| **Test-Suite / Oracle Pass Rate** | **{s['test_suite_pass_rate'] * 100:.1f}%** | {s['total']} repositories |",
        f"| **Counts (Pass / Fail / Error / Skip)** | `{s['passed']} / {s['failed']} / {s['errored']} / {s['skipped']}` | Zero failures discarded |",
        f"| **Total Tokens / Est. Cost** | `{s['total_tokens']:,}` / `${s['estimated_cost_usd']:.4f}` | Wall: `{s['wall_seconds']}s` |",
        "",
        "## Breakdown by V-01 Repository Class",
        "",
        "| Repo Class | Tasks | Passed | Failed | Errored | Bootstrap Rate | Solve Rate |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for cls, stats in report["by_class"].items():
        lines.append(
            f"| `{cls}` | {stats['total']} | {stats['passed']} | {stats['failed']} | "
            f"{stats['errored']} | {stats['bootstrap_rate'] * 100:.1f}% | **{stats['solve_rate'] * 100:.1f}%** |"
        )

    lines.extend(
        ["", "## V-01 Named Failure-Class Taxonomy", "", "| Failure Class | Count |", "|---|---:|"]
    )
    for label, count in report["failure_taxonomy"].items():
        lines.append(f"| `{label}` | {count} |")

    lines.extend(
        [
            "",
            "## Per-Task Ledger",
            "",
            "| Task ID | Class | Bootstrap | Status | Failure Labels |",
            "|---|---|---|---|---|",
        ]
    )
    for t in report["tasks"]:
        lbls = ", ".join(t["failure_labels"]) if t["failure_labels"] else "—"
        lines.append(
            f"| `{t['task_id']}` | `{t['repo_class']}` | `{t['bootstrap_ok']}` | **{t['status'].upper()}** | `{lbls}` |"
        )

    return "\n".join(lines) + "\n"
