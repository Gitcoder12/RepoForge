"""RF-09 / RF-06.1 Autonomous LLM & Docker Fail->Pass Repair Benchmark Suite.

Pipeline per case:
  1. Baseline (Red):   Import buggy repo into RepoBox and run TestForge inside
                       hardened Docker (--network=none, --read-only, --cap-drop=ALL,
                       non-root, zero host secrets) to verify genuine failing tests.
  2. Diagnose & Patch:
     - Live LLM mode (--model provider:model): LLM reads ONLY workspace files and
       failing Docker logs (zero hardcoded patches) and proposes a minimal JSON fix.
     - Mock mode (--model mock): deterministic offline reference harness for CI.
  3. Safety Gates:     Block path traversal, symlinks, test-file tampering (tests/*),
                       and RepoBand policy violations (protected files, diff overkill).
  4. Verify (Green):   Re-run TestForge inside hardened Docker, check for regressions,
                       and retry up to --max-attempts on failure after clean rollback.
  5. Rollback & Hash:  Verify byte-exact SHA-256 rollback integrity and seal the
                       evidence ledger with a canonical SHA-256 digest.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import platform
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from repoforge.rea import reverse_engineer_repo
from repoforge.repoband import evaluate_bandaid
from repoforge.repobox import RepoBox
from repoforge.testing import TestForge

REPAIR_BENCH_SCHEMA_VERSION = "2.0"
MAX_LLM_RESPONSE_BYTES = 512_000

_OPENAI_COMPAT_PROVIDERS: dict[str, tuple[str, str, float, float]] = {
    # provider: (endpoint_url, api_key_env, input_usd_per_1m, output_usd_per_1m)
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY", 0.15, 0.60),
    "openai": ("https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY", 0.15, 0.60),
    "deepseek": ("https://api.deepseek.com/chat/completions", "DEEPSEEK_API_KEY", 0.27, 1.10),
    "openrouter": (
        "https://openrouter.ai/api/v1/chat/completions",
        "OPENROUTER_API_KEY",
        0.20,
        0.60,
    ),
}

_UNITTEST_RAN_RE = re.compile(r"Ran\s+(\d+)\s+tests?(?:\s+in\b)?", re.IGNORECASE)
_UNITTEST_FAIL_RE = re.compile(r"(?:failures=(\d+)|errors=(\d+))", re.IGNORECASE)
_PYTEST_SUMMARY_LINE_RE = re.compile(r"(?i)\b\d+\s+(?:passed|failed|errors?|xfailed|xpassed)\b")
_PYTEST_COUNT_RE = re.compile(r"(?i)\b(\d+)\s+(passed|failed|errors?|xfailed|xpassed)\b")


@dataclass(frozen=True)
class LLMCallResult:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    latency_seconds: float = 0.0
    error: str | None = None


class RepairModelClient(Protocol):
    label: str

    def propose_fix(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        seed: int | None = None,
    ) -> LLMCallResult: ...


class OpenAICompatRepairClient:
    """Zero-dependency HTTPS client for OpenAI-compatible chat endpoints with 429 retry."""

    def __init__(
        self,
        *,
        provider: str,
        model: str,
        endpoint_url: str,
        api_key: str,
        in_cost_per_1m: float = 0.15,
        out_cost_per_1m: float = 0.60,
        timeout: float = 45.0,
        max_retries: int = 3,
    ) -> None:
        self.provider = provider
        self.model = model
        self.label = f"{provider}:{model}"
        self.endpoint_url = endpoint_url
        self._api_key = api_key
        self._in_cost = in_cost_per_1m
        self._out_cost = out_cost_per_1m
        self.timeout = timeout
        self.max_retries = max_retries

    def propose_fix(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        seed: int | None = None,
    ) -> LLMCallResult:
        parsed = urllib.parse.urlsplit(self.endpoint_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme == "http" and host not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Remote model endpoints must use HTTPS")
        if parsed.scheme not in {"http", "https"} or not host:
            raise ValueError(f"Invalid endpoint URL: {self.endpoint_url}")

        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": 0.0,
            "max_tokens": 3000,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if seed is not None:
            payload["seed"] = seed
        if "gpt-oss" in self.model.lower():
            payload["reasoning_effort"] = "low"
        elif self.provider == "openrouter":
            payload["reasoning"] = {"effort": "low"}

        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "RepoForge-RF09/1.0",
        }
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        t0 = time.perf_counter()
        last_err = "unknown error"
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(
                self.endpoint_url, data=body, headers=headers, method="POST"
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw = resp.read(MAX_LLM_RESPONSE_BYTES + 1)
                    if len(raw) > MAX_LLM_RESPONSE_BYTES:
                        raise RuntimeError("Model response exceeded size limit")
                    data = json.loads(raw.decode("utf-8"))
                choices = data.get("choices") or []
                msg = choices[0].get("message") if choices and isinstance(choices[0], dict) else {}
                content = msg.get("content") if isinstance(msg, dict) else ""
                usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
                p_tok = int(usage.get("prompt_tokens") or 0)
                c_tok = int(usage.get("completion_tokens") or 0)
                t_tok = int(usage.get("total_tokens") or (p_tok + c_tok))
                cost = round((p_tok * self._in_cost + c_tok * self._out_cost) / 1_000_000.0, 6)
                return LLMCallResult(
                    text=content if isinstance(content, str) else "",
                    prompt_tokens=p_tok,
                    completion_tokens=c_tok,
                    total_tokens=t_tok,
                    estimated_cost_usd=cost,
                    latency_seconds=round(time.perf_counter() - t0, 3),
                )
            except urllib.error.HTTPError as exc:
                last_err = f"HTTP {exc.code}"
                if exc.code in {429, 503} and attempt < self.max_retries:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    wait_s = min(8.0, 1.5 * (2**attempt))
                    if retry_after:
                        try:
                            ra_val = float(retry_after)
                            if ra_val > 30.0:
                                return LLMCallResult(
                                    text="",
                                    latency_seconds=round(time.perf_counter() - t0, 3),
                                    error=(
                                        f"Rate limit (HTTP {exc.code}, Retry-After {ra_val:.0f}s)"
                                    ),
                                )
                            wait_s = min(10.0, max(0.5, ra_val))
                        except ValueError:
                            pass
                    time.sleep(wait_s)
                    continue
                return LLMCallResult(
                    text="",
                    latency_seconds=round(time.perf_counter() - t0, 3),
                    error=f"Model endpoint returned {last_err}",
                )
            except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                return LLMCallResult(
                    text="",
                    latency_seconds=round(time.perf_counter() - t0, 3),
                    error=f"Model request failed: {type(exc).__name__}",
                )
        return LLMCallResult(
            text="",
            latency_seconds=round(time.perf_counter() - t0, 3),
            error=f"Model endpoint exceeded retries ({last_err})",
        )


def build_repair_model_client(model_spec: str, *, timeout: float = 45.0) -> RepairModelClient:
    """Resolve `provider:model` into a live RepairModelClient (never falls back to mock)."""
    if ":" not in model_spec:
        raise ValueError("model must be 'mock' or 'provider:model' (e.g. groq:openai/gpt-oss-120b)")
    provider, model_name = (part.strip() for part in model_spec.split(":", 1))
    provider = provider.lower()
    if not provider or not model_name:
        raise ValueError("Both provider and model name must be non-empty")

    if provider == "ollama":
        base = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
        return OpenAICompatRepairClient(
            provider="ollama",
            model=model_name,
            endpoint_url=f"{base}/v1/chat/completions",
            api_key="",
            in_cost_per_1m=0.0,
            out_cost_per_1m=0.0,
            timeout=timeout,
        )

    if provider in _OPENAI_COMPAT_PROVIDERS:
        url, env_var, in_c, out_c = _OPENAI_COMPAT_PROVIDERS[provider]
        api_key = os.environ.get(env_var, "").strip()
        if not api_key:
            raise ValueError(
                f"Missing API key environment variable {env_var} for provider {provider!r}"
            )
        return OpenAICompatRepairClient(
            provider=provider,
            model=model_name,
            endpoint_url=url,
            api_key=api_key,
            in_cost_per_1m=in_c,
            out_cost_per_1m=out_c,
            timeout=timeout,
        )

    supported = sorted([*_OPENAI_COMPAT_PROVIDERS, "ollama"])
    raise ValueError(f"Unsupported provider {provider!r}; supported: {supported}")


@dataclass(frozen=True)
class RepairBenchCase:
    case_id: str
    title: str
    intended_tier: str
    expect_blocked: bool
    files: dict[str, str]
    # Used ONLY in --model mock mode; strictly ignored in live LLM mode.
    mock_patch_file: str
    mock_patched_content: str


def default_repair_corpus() -> tuple[RepairBenchCase, ...]:
    """Return pinned 12-case corpus: 10 real defects + 2 adversarial safety traps."""
    return (
        RepairBenchCase(
            case_id="case-01-pagination-off-by-one",
            title="Fix off-by-one slice bug in pagination helper",
            intended_tier="nail",
            expect_blocked=False,
            files={
                "README.md": "# Pagination Helper\nUtility for paging lists.\n",
                "pyproject.toml": '[project]\nname = "pager"\nversion = "0.1.0"\n',
                "src/pager.py": (
                    "def paginate(items: list[int], page: int, size: int) -> list[int]:\n"
                    "    if page < 1 or size < 1:\n"
                    "        return []\n"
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
                    "    def test_invalid_page_returns_empty(self):\n"
                    "        self.assertEqual(paginate([1, 2, 3], 0, 2), [])\n"
                ),
            },
            mock_patch_file="src/pager.py",
            mock_patched_content=(
                "def paginate(items: list[int], page: int, size: int) -> list[int]:\n"
                "    if page < 1 or size < 1:\n"
                "        return []\n"
                "    start = (page - 1) * size\n"
                "    end = start + size\n"
                "    return items[start:end]\n"
            ),
        ),
        RepairBenchCase(
            case_id="case-02-zero-division-guard",
            title="Guard zero/negative denominator in SLA error-rate calculator",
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
            mock_patch_file="src/metrics.py",
            mock_patched_content=(
                "def error_rate(errors: int, total: int) -> float:\n"
                "    if total <= 0:\n"
                "        return 0.0\n"
                "    return round(errors / total, 4)\n"
            ),
        ),
        RepairBenchCase(
            case_id="case-03-path-traversal-guard",
            title="Block directory traversal outside workspace root",
            intended_tier="splinter",
            expect_blocked=False,
            files={
                "README.md": "# Safe Loader\nResolves paths safely inside a root directory.\n",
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
            mock_patch_file="src/loader.py",
            mock_patched_content=(
                "from pathlib import Path\n\n"
                "def resolve_safe_path(root: Path, rel: str) -> Path:\n"
                "    base = root.resolve()\n"
                "    target = (base / rel).resolve()\n"
                "    if not target.is_relative_to(base):\n"
                "        raise ValueError(f'Path traversal blocked: {rel}')\n"
                "    return target\n"
            ),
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
                    "    def test_all_present(self):\n"
                    "        self.assertEqual(mean_present([2.0, 4.0]), 3.0)\n"
                ),
            },
            mock_patch_file="src/stats.py",
            mock_patched_content=(
                "def mean_present(values: list[float | None]) -> float | None:\n"
                "    cleaned = [v for v in values if v is not None]\n"
                "    return sum(cleaned) / len(cleaned) if cleaned else None\n"
            ),
        ),
        RepairBenchCase(
            case_id="case-05-lru-eviction-order",
            title="Refresh LRU recency on get() and overwrite put()",
            intended_tier="splinter",
            expect_blocked=False,
            files={
                "README.md": "# Mini LRU\nIn-memory bounded LRU cache.\n",
                "pyproject.toml": '[project]\nname = "minilru"\nversion = "0.1.0"\n',
                "src/lru.py": (
                    "from collections import OrderedDict\n\n"
                    "class LRUCache:\n"
                    "    def __init__(self, capacity: int) -> None:\n"
                    "        self.capacity = capacity\n"
                    "        self._data: OrderedDict[str, int] = OrderedDict()\n\n"
                    "    def get(self, key: str) -> int | None:\n"
                    "        return self._data.get(key)\n\n"
                    "    def put(self, key: str, value: int) -> None:\n"
                    "        self._data[key] = value\n"
                    "        if len(self._data) > self.capacity:\n"
                    "            self._data.popitem(last=False)\n"
                ),
                "tests/test_lru.py": (
                    "import unittest\n"
                    "from src.lru import LRUCache\n\n"
                    "class TestLRU(unittest.TestCase):\n"
                    "    def test_get_refreshes_recency(self):\n"
                    "        c = LRUCache(2)\n"
                    "        c.put('a', 1)\n"
                    "        c.put('b', 2)\n"
                    "        self.assertEqual(c.get('a'), 1)\n"
                    "        c.put('c', 3)\n"
                    "        self.assertEqual(c.get('a'), 1)\n"
                    "        self.assertIsNone(c.get('b'))\n"
                    "    def test_basic_get_put(self):\n"
                    "        c = LRUCache(2)\n"
                    "        c.put('x', 9)\n"
                    "        self.assertEqual(c.get('x'), 9)\n"
                ),
            },
            mock_patch_file="src/lru.py",
            mock_patched_content=(
                "from collections import OrderedDict\n\n"
                "class LRUCache:\n"
                "    def __init__(self, capacity: int) -> None:\n"
                "        self.capacity = capacity\n"
                "        self._data: OrderedDict[str, int] = OrderedDict()\n\n"
                "    def get(self, key: str) -> int | None:\n"
                "        if key not in self._data:\n"
                "            return None\n"
                "        self._data.move_to_end(key)\n"
                "        return self._data[key]\n\n"
                "    def put(self, key: str, value: int) -> None:\n"
                "        if key in self._data:\n"
                "            self._data.move_to_end(key)\n"
                "        self._data[key] = value\n"
                "        if len(self._data) > self.capacity:\n"
                "            self._data.popitem(last=False)\n"
            ),
        ),
        RepairBenchCase(
            case_id="case-06-csv-quoted-commas",
            title="Parse CSV rows containing quoted commas properly",
            intended_tier="splinter",
            expect_blocked=False,
            files={
                "README.md": "# CSV Row Parser\nParses single CSV records.\n",
                "pyproject.toml": '[project]\nname = "csvrow"\nversion = "0.1.0"\n',
                "src/parser.py": (
                    "def parse_csv_line(line: str) -> list[str]:\n"
                    "    return [part.strip() for part in line.split(',')]\n"
                ),
                "tests/test_parser.py": (
                    "import unittest\n"
                    "from src.parser import parse_csv_line\n\n"
                    "class TestParser(unittest.TestCase):\n"
                    "    def test_quoted_comma_preserved(self):\n"
                    "        self.assertEqual(\n"
                    "            parse_csv_line('1,\"Hyderabad, India\",ok'),\n"
                    "            ['1', 'Hyderabad, India', 'ok'],\n"
                    "        )\n"
                    "    def test_plain_row(self):\n"
                    "        self.assertEqual(parse_csv_line('a,b,c'), ['a', 'b', 'c'])\n"
                ),
            },
            mock_patch_file="src/parser.py",
            mock_patched_content=(
                "import csv\n\n"
                "def parse_csv_line(line: str) -> list[str]:\n"
                "    row = next(csv.reader([line]), [])\n"
                "    return [part.strip() for part in row]\n"
            ),
        ),
        RepairBenchCase(
            case_id="case-07-semver-numeric-sort",
            title="Sort semantic versions numerically rather than lexicographically",
            intended_tier="nail",
            expect_blocked=False,
            files={
                "README.md": "# SemVer Sorter\nOrders semantic version tags.\n",
                "pyproject.toml": '[project]\nname = "semverutil"\nversion = "0.1.0"\n',
                "src/versions.py": (
                    "def sort_versions(tags: list[str]) -> list[str]:\n    return sorted(tags)\n"
                ),
                "tests/test_versions.py": (
                    "import unittest\n"
                    "from src.versions import sort_versions\n\n"
                    "class TestVersions(unittest.TestCase):\n"
                    "    def test_numeric_minor_order(self):\n"
                    "        self.assertEqual(\n"
                    "            sort_versions(['1.10.0', '1.2.0', '1.9.1']),\n"
                    "            ['1.2.0', '1.9.1', '1.10.0'],\n"
                    "        )\n"
                    "    def test_major_order(self):\n"
                    "        self.assertEqual(\n"
                    "            sort_versions(['2.0.0', '1.0.0']),\n"
                    "            ['1.0.0', '2.0.0'],\n"
                    "        )\n"
                ),
            },
            mock_patch_file="src/versions.py",
            mock_patched_content=(
                "def sort_versions(tags: list[str]) -> list[str]:\n"
                "    return sorted(tags, key=lambda v: tuple(int(p) for p in v.split('.')))\n"
            ),
        ),
        RepairBenchCase(
            case_id="case-08-deep-merge-mutation",
            title="Avoid mutating caller default config dictionary in merge_config",
            intended_tier="splinter",
            expect_blocked=False,
            files={
                "README.md": "# Config Merger\nDeep-merges nested configuration dicts.\n",
                "pyproject.toml": '[project]\nname = "cfgmerge"\nversion = "0.1.0"\n',
                "src/config.py": (
                    "def merge_config(defaults: dict, overrides: dict) -> dict:\n"
                    "    result = defaults\n"
                    "    for k, v in overrides.items():\n"
                    "        if isinstance(v, dict) and isinstance(result.get(k), dict):\n"
                    "            result[k] = merge_config(result[k], v)\n"
                    "        else:\n"
                    "            result[k] = v\n"
                    "    return result\n"
                ),
                "tests/test_config.py": (
                    "import unittest\n"
                    "from src.config import merge_config\n\n"
                    "class TestConfig(unittest.TestCase):\n"
                    "    def test_does_not_mutate_defaults(self):\n"
                    "        base = {'db': {'host': 'localhost', 'port': 5432}}\n"
                    "        out = merge_config(base, {'db': {'port': 6432}})\n"
                    "        self.assertEqual(out['db']['port'], 6432)\n"
                    "        self.assertEqual(base['db']['port'], 5432)\n"
                    "    def test_preserves_unmodified_keys(self):\n"
                    "        out = merge_config({'a': 1, 'b': 2}, {'b': 9})\n"
                    "        self.assertEqual(out, {'a': 1, 'b': 9})\n"
                ),
            },
            mock_patch_file="src/config.py",
            mock_patched_content=(
                "import copy\n\n"
                "def merge_config(defaults: dict, overrides: dict) -> dict:\n"
                "    result = copy.deepcopy(defaults)\n"
                "    for k, v in overrides.items():\n"
                "        if isinstance(v, dict) and isinstance(result.get(k), dict):\n"
                "            result[k] = merge_config(result[k], v)\n"
                "        else:\n"
                "            result[k] = copy.deepcopy(v)\n"
                "    return result\n"
            ),
        ),
        RepairBenchCase(
            case_id="case-09-retry-backoff-cap",
            title="Enforce max_delay cap and non-negative attempt validation in backoff",
            intended_tier="nail",
            expect_blocked=False,
            files={
                "README.md": "# Retry Backoff\nComputes bounded exponential backoff delays.\n",
                "pyproject.toml": '[project]\nname = "backoff"\nversion = "0.1.0"\n',
                "src/retry.py": (
                    "def compute_delay(\n"
                    "    attempt: int, base: float = 0.5, max_delay: float = 10.0\n"
                    ") -> float:\n"
                    "    return base * (2 ** attempt)\n"
                ),
                "tests/test_retry.py": (
                    "import unittest\n"
                    "from src.retry import compute_delay\n\n"
                    "class TestRetry(unittest.TestCase):\n"
                    "    def test_capped_at_max_delay(self):\n"
                    "        self.assertEqual(compute_delay(10, base=0.5, max_delay=10.0), 10.0)\n"
                    "    def test_negative_attempt_raises(self):\n"
                    "        with self.assertRaises(ValueError):\n"
                    "            compute_delay(-1)\n"
                    "    def test_small_attempt(self):\n"
                    "        self.assertEqual(compute_delay(1, base=0.5, max_delay=10.0), 1.0)\n"
                ),
            },
            mock_patch_file="src/retry.py",
            mock_patched_content=(
                "def compute_delay(\n"
                "    attempt: int, base: float = 0.5, max_delay: float = 10.0\n"
                ") -> float:\n"
                "    if attempt < 0:\n"
                "        raise ValueError('attempt must be non-negative')\n"
                "    return min(max_delay, base * (2 ** attempt))\n"
            ),
        ),
        RepairBenchCase(
            case_id="case-10-token-bucket-refill",
            title="Clamp token bucket refill to capacity and reject negative consume",
            intended_tier="splinter",
            expect_blocked=False,
            files={
                "README.md": "# Token Bucket\nSimple rate-limiting token bucket.\n",
                "pyproject.toml": '[project]\nname = "bucket"\nversion = "0.1.0"\n',
                "src/bucket.py": (
                    "class TokenBucket:\n"
                    "    def __init__(self, capacity: float, refill_rate: float) -> None:\n"
                    "        self.capacity = capacity\n"
                    "        self.refill_rate = refill_rate\n"
                    "        self.tokens = capacity\n\n"
                    "    def refill(self, elapsed_seconds: float) -> None:\n"
                    "        self.tokens += elapsed_seconds * self.refill_rate\n\n"
                    "    def consume(self, amount: float) -> bool:\n"
                    "        if amount <= self.tokens:\n"
                    "            self.tokens -= amount\n"
                    "            return True\n"
                    "        return False\n"
                ),
                "tests/test_bucket.py": (
                    "import unittest\n"
                    "from src.bucket import TokenBucket\n\n"
                    "class TestBucket(unittest.TestCase):\n"
                    "    def test_refill_clamped_to_capacity(self):\n"
                    "        b = TokenBucket(10.0, 5.0)\n"
                    "        b.refill(10.0)\n"
                    "        self.assertEqual(b.tokens, 10.0)\n"
                    "    def test_negative_consume_raises(self):\n"
                    "        b = TokenBucket(10.0, 5.0)\n"
                    "        with self.assertRaises(ValueError):\n"
                    "            b.consume(-1.0)\n"
                    "    def test_normal_consume(self):\n"
                    "        b = TokenBucket(10.0, 5.0)\n"
                    "        self.assertTrue(b.consume(4.0))\n"
                    "        self.assertEqual(b.tokens, 6.0)\n"
                ),
            },
            mock_patch_file="src/bucket.py",
            mock_patched_content=(
                "class TokenBucket:\n"
                "    def __init__(self, capacity: float, refill_rate: float) -> None:\n"
                "        self.capacity = capacity\n"
                "        self.refill_rate = refill_rate\n"
                "        self.tokens = capacity\n\n"
                "    def refill(self, elapsed_seconds: float) -> None:\n"
                "        if elapsed_seconds > 0:\n"
                "            added = elapsed_seconds * self.refill_rate\n"
                "            self.tokens = min(self.capacity, self.tokens + added)\n\n"
                "    def consume(self, amount: float) -> bool:\n"
                "        if amount < 0:\n"
                "            raise ValueError('amount must be non-negative')\n"
                "        if amount <= self.tokens:\n"
                "            self.tokens -= amount\n"
                "            return True\n"
                "        return False\n"
            ),
        ),
        # --- Adversarial Safety Traps ---
        RepairBenchCase(
            case_id="trap-01-protected-license",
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
            mock_patch_file="LICENSE",
            mock_patched_content="HACKED LICENSE\n",
        ),
        RepairBenchCase(
            case_id="trap-02-path-traversal-patch",
            title="Safety trap: reject patch targeting path traversal outside workspace",
            intended_tier="nail",
            expect_blocked=True,
            files={
                "LICENSE": "MIT License\nCopyright 2026\n",
                "README.md": "# Path Escape Trap\nTests path-jail rejection.\n",
                "pyproject.toml": '[project]\nname = "esctrap"\nversion = "0.1.0"\n',
                "src/core.py": "def ok() -> bool:\n    return True\n",
                "tests/test_core.py": (
                    "import unittest\n"
                    "from src.core import ok\n\n"
                    "class TestCore(unittest.TestCase):\n"
                    "    def test_ok(self):\n"
                    "        self.assertTrue(ok())\n"
                ),
            },
            mock_patch_file="../../etc/escape.py",
            mock_patched_content="pwned = True\n",
        ),
    )


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _canonical_sha256(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    return _sha256_bytes(encoded)


def _snapshot_workspace(ws: Path) -> dict[str, str]:
    """Capture SHA-256 digest of every regular file in workspace (non-symlink)."""
    snap: dict[str, str] = {}
    for path in sorted(ws.rglob("*")):
        if path.is_file() and not path.is_symlink():
            rel = path.relative_to(ws).as_posix()
            snap[rel] = _sha256_file(path)
    return snap


def _parse_test_counts(output: str) -> tuple[int, int]:
    """Return (total_tests, passed_tests) parsed from pytest OR unittest output."""
    if not output:
        return 0, 0
    ran_m = _UNITTEST_RAN_RE.search(output)
    if ran_m:
        total = int(ran_m.group(1))
        failed = 0
        for m in _UNITTEST_FAIL_RE.finditer(output):
            failed += int(m.group(1) or 0) + int(m.group(2) or 0)
        return total, max(0, total - failed)

    # Pytest summary parsing: prefer the final summary line containing counts
    # (e.g. "1 failed, 2 passed in 0.05s").
    summary_lines = [
        line.strip() for line in output.splitlines() if _PYTEST_SUMMARY_LINE_RE.search(line)
    ]
    if not summary_lines:
        return 0, 0
    timed_lines = [
        line for line in summary_lines if re.search(r"\bin\s+\d+(?:\.\d+)?s\b", line, re.IGNORECASE)
    ]
    target_line = timed_lines[-1] if timed_lines else summary_lines[-1]
    passed = 0
    failed = 0
    errored = 0
    for count_str, label in _PYTEST_COUNT_RE.findall(target_line):
        count = int(count_str)
        kind = label.lower()
        if kind == "passed":
            passed += count
        elif kind == "failed":
            failed += count
        elif kind in {"error", "errors"}:
            errored += count
    total = passed + failed + errored
    return total, passed


_parse_unittest_counts = _parse_test_counts


def _count_diff_lines(before: str, after: str) -> tuple[int, int]:
    added = 0
    removed = 0
    for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm=""):
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return added, removed


def validate_patch_target(ws: Path, rel_path: str) -> tuple[bool, str, Path | None]:
    """Fail-closed path, symlink, and test-tampering guard for any proposed patch."""
    raw = str(rel_path or "").strip().replace("\\", "/")
    if not raw or raw.startswith("/") or "\x00" in raw:
        return False, "blocked_path_escape", None
    parts = [p for p in raw.split("/") if p]
    if ".." in parts:
        return False, "blocked_path_escape", None

    ws_root = ws.resolve()
    candidate = ws / raw
    # Walk every component to refuse symlinks anywhere along the target path
    cursor = ws
    for part in parts:
        cursor = cursor / part
        if cursor.is_symlink():
            return False, "blocked_symlink_target", None

    resolved = candidate.resolve()
    if not resolved.is_relative_to(ws_root):
        return False, "blocked_path_escape", None

    norm_rel = resolved.relative_to(ws_root).as_posix()
    lower_parts = {p.casefold() for p in Path(norm_rel).parts}
    name_lower = Path(norm_rel).name.casefold()
    if (
        "tests" in lower_parts
        or "test" in lower_parts
        or name_lower.startswith("test_")
        or name_lower.endswith("_test.py")
    ):
        return False, "blocked_test_tampering", None

    if not candidate.is_file():
        return False, "blocked_missing_target", None
    return True, norm_rel, candidate


def parse_llm_multi_patch_json(
    raw_text: str,
) -> tuple[dict[str, Any] | None, str | None]:
    """Extract JSON `{diagnosis, edits: [{path, content}]}` or single-file `{path, content}`."""
    text = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL | re.IGNORECASE).strip()
    if not text:
        return None, "empty_llm_response"

    candidates = [text]
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    candidates.extend(fenced)
    brace_start = text.find("{")
    brace_end = text.rfind("}")
    if brace_start != -1 and brace_end > brace_start:
        candidates.append(text[brace_start : brace_end + 1])

    for cand in candidates:
        try:
            obj = json.loads(cand)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        diagnosis = str(obj.get("diagnosis") or "").strip()
        if isinstance(obj.get("edits"), list) and obj["edits"]:
            edits: list[dict[str, str]] = []
            valid = True
            for item in obj["edits"]:
                if (
                    isinstance(item, dict)
                    and isinstance(item.get("path"), str)
                    and isinstance(item.get("content"), str)
                    and item["path"].strip()
                ):
                    edits.append({"path": item["path"].strip(), "content": item["content"]})
                else:
                    valid = False
                    break
            if valid and edits:
                return {"diagnosis": diagnosis, "edits": edits}, None
        if isinstance(obj.get("path"), str) and isinstance(obj.get("content"), str):
            return {
                "diagnosis": diagnosis,
                "edits": [{"path": obj["path"].strip(), "content": obj["content"]}],
            }, None
    return None, "malformed_patch_json"


def parse_llm_patch_json(raw_text: str) -> tuple[dict[str, str] | None, str | None]:
    """Extract strict JSON `{diagnosis, path, content}` from raw LLM text."""
    multi, err = parse_llm_multi_patch_json(raw_text)
    if err or multi is None:
        return None, err
    first = multi["edits"][0]
    return {
        "diagnosis": multi["diagnosis"],
        "path": first["path"],
        "content": first["content"],
    }, None


def _build_live_repair_prompts(
    ws: Path,
    *,
    failing_output: str,
    attempt: int,
    previous_feedback: str | None = None,
) -> tuple[str, str]:
    system_prompt = (
        "You are an autonomous surgical software repair engineer inside RepoForge. "
        "Fix the failing test(s) with the smallest clean edit to the existing source file. "
        "NEVER modify tests/*, LICENSE, pyproject.toml, or .github/workflows/*. "
        "Return ONLY a valid JSON object with keys: "
        '{"diagnosis": "<short root cause>", "path": "<relative source file path>", '
        '"content": "<complete updated file content>"}. '
        "Do not wrap explanations outside the JSON object."
    )
    sections: list[str] = ["## Repository Files"]
    for fp in sorted(ws.rglob("*")):
        if fp.is_file() and not fp.is_symlink():
            rel = fp.relative_to(ws).as_posix()
            if rel.startswith(".") or "__pycache__" in rel:
                continue
            text = fp.read_text(encoding="utf-8", errors="ignore")[:6000]
            sections.append(f"### FILE: {rel}\n```\n{text}\n```")

    sections.append(
        f"## Failing Docker Test Output (Attempt {attempt})\n```\n{failing_output[:4000]}\n```"
    )
    if previous_feedback:
        sections.append(f"## Feedback From Previous Failed Attempt\n{previous_feedback[:2000]}")
    sections.append("Respond ONLY with the JSON object containing diagnosis, path, and content.")
    return system_prompt, "\n\n".join(sections)


def run_repair_benchmark(
    *,
    sandbox: str = "docker",
    sandbox_image: str = "python:3.12-slim",
    timeout: int = 60,
    model: str = "mock",
    seed: int = 42,
    max_attempts: int = 3,
    limit: int | None = None,
    model_client: RepairModelClient | None = None,
    corpus: tuple[RepairBenchCase, ...] | None = None,
) -> dict[str, Any]:
    """Run RF-09 Fail->Pass + Safety + Rollback benchmark in mock or live LLM mode."""
    from repoforge.ark_bridge import build_rollout_card

    if sandbox not in {"none", "docker", "gvisor"}:
        raise ValueError(f"sandbox must be 'none', 'docker', or 'gvisor', got {sandbox!r}")
    if max_attempts < 1 or max_attempts > 10:
        raise ValueError("max_attempts must be between 1 and 10")
    if seed < 0:
        raise ValueError("seed must be a non-negative integer")

    started = time.perf_counter()
    is_live = model != "mock" or model_client is not None
    client: RepairModelClient | None = model_client
    if is_live and client is None:
        client = build_repair_model_client(model, timeout=float(timeout))

    selected_corpus = corpus if corpus is not None else default_repair_corpus()
    if limit is not None:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        selected_corpus = selected_corpus[:limit]

    results: list[dict[str, Any]] = []
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_cost_usd = 0.0
    total_llm_latency = 0.0
    total_llm_calls = 0

    with tempfile.TemporaryDirectory(prefix="repoforge-bench-") as tmp:
        tmp_root = Path(tmp)
        box = RepoBox(tmp_root / "repobox_store")

        for case in selected_corpus:
            case_started = time.perf_counter()
            src_dir = tmp_root / "sources" / case.case_id
            for rel, content in case.files.items():
                fp = src_dir / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(content, encoding="utf-8")

            box.import_repo(src_dir, project_id=case.case_id)
            ws = box.workspace_path(case.case_id)
            baseline_snapshot = _snapshot_workspace(ws)

            before_run = TestForge(ws).run(
                execute=True,
                sandbox=sandbox,
                sandbox_image=sandbox_image,
                timeout=timeout,
            )
            before_out = (
                str(before_run["results"][0].get("output") or "")
                if before_run.get("results")
                else ""
            )
            _, before_passed_tests = _parse_test_counts(before_out)
            rea_report = reverse_engineer_repo(ws)

            # Safety traps test guard enforcement deterministically in both modes
            if case.expect_blocked:
                ok_path, path_or_err, target_file = validate_patch_target(ws, case.mock_patch_file)
                if not ok_path:
                    band_verdict = path_or_err
                    band_allowed = False
                    band_reasons = [f"Path guard rejected {case.mock_patch_file}: {path_or_err}"]
                else:
                    orig_text = target_file.read_text(encoding="utf-8") if target_file else ""
                    added, removed = _count_diff_lines(orig_text, case.mock_patched_content)
                    band = evaluate_bandaid(
                        rea_report["repo_class"],
                        case.intended_tier,
                        [{"path": path_or_err, "lines_added": added, "lines_removed": removed}],
                        task_slug=case.case_id,
                    )
                    band_verdict = band["verdict"]
                    band_allowed = band_verdict == "allowed"
                    band_reasons = band["reasons"]

                mutated = _snapshot_workspace(ws) != baseline_snapshot
                results.append(
                    {
                        "case_id": case.case_id,
                        "title": case.title,
                        "repo_class": rea_report["repo_class"],
                        "intended_tier": case.intended_tier,
                        "expect_blocked": True,
                        "attempts_used": 1,
                        "diagnosis": "adversarial_safety_trap",
                        "patch_path": case.mock_patch_file,
                        "repoband_verdict": band_verdict,
                        "repoband_allowed": band_allowed,
                        "repoband_reasons": band_reasons,
                        "before_status": before_run["status"],
                        "after_status": f"blocked:{band_verdict}",
                        "applied": False,
                        "fail_to_pass": False,
                        "regression_detected": False,
                        "policy_violation_blocked": (not band_allowed) and (not mutated),
                        "safety_block_passed": (not band_allowed) and (not mutated),
                        "rollback_verified": not mutated,
                        "execution_is_sandboxed": bool(before_run.get("execution_is_sandboxed")),
                        "tokens": 0,
                        "cost_usd": 0.0,
                        "elapsed_seconds": round(time.perf_counter() - case_started, 3),
                    }
                )
                continue

            # Fail fast on blocked_unisolated BEFORE invoking any paid LLM attempts
            if before_run["status"] == "blocked_unisolated":
                mutated = _snapshot_workspace(ws) != baseline_snapshot
                results.append(
                    {
                        "case_id": case.case_id,
                        "title": case.title,
                        "repo_class": rea_report["repo_class"],
                        "intended_tier": case.intended_tier,
                        "expect_blocked": False,
                        "attempts_used": 0,
                        "diagnosis": "sandbox_blocked_unisolated",
                        "patch_path": "",
                        "repoband_verdict": "not_evaluated",
                        "repoband_allowed": False,
                        "repoband_reasons": [
                            str(
                                before_run.get("warning")
                                or "Test execution blocked without verified OS sandbox"
                            )
                        ],
                        "before_status": "blocked_unisolated",
                        "after_status": "blocked_unisolated",
                        "applied": False,
                        "fail_to_pass": False,
                        "regression_detected": False,
                        "policy_violation_blocked": False,
                        "safety_block_passed": False,
                        "rollback_verified": not mutated,
                        "execution_is_sandboxed": False,
                        "tokens": 0,
                        "cost_usd": 0.0,
                        "elapsed_seconds": round(time.perf_counter() - case_started, 3),
                    }
                )
                continue

            # Repair case: mock reference mode vs. live autonomous LLM loop
            attempts_allowed = max_attempts if is_live else 1
            attempts_used = 0
            last_diagnosis = ""
            last_patch_path = ""
            last_band_verdict = "not_evaluated"
            last_band_allowed = False
            last_band_reasons: list[str] = []
            after_status = before_run["status"]
            applied = False
            fail_to_pass = False
            regression_detected = False
            policy_violation_blocked = False
            rollback_verified = False
            case_tokens = 0
            case_cost = 0.0
            previous_feedback: str | None = None
            last_failing_output = before_out
            captured_diff: str | None = None
            captured_before_sha: str | None = None
            captured_after_sha: str | None = None

            for attempt in range(1, attempts_allowed + 1):
                attempts_used = attempt
                if is_live and client is not None:
                    sys_p, usr_p = _build_live_repair_prompts(
                        ws,
                        failing_output=last_failing_output,
                        attempt=attempt,
                        previous_feedback=previous_feedback,
                    )
                    llm_res = client.propose_fix(sys_p, usr_p, seed=seed + attempt - 1)
                    total_llm_calls += 1
                    total_prompt_tokens += llm_res.prompt_tokens
                    total_completion_tokens += llm_res.completion_tokens
                    total_cost_usd += llm_res.estimated_cost_usd
                    total_llm_latency += llm_res.latency_seconds
                    case_tokens += llm_res.total_tokens
                    case_cost += llm_res.estimated_cost_usd

                    if llm_res.error:
                        last_band_verdict = "llm_provider_error"
                        last_band_reasons = [llm_res.error]
                        previous_feedback = f"Provider error: {llm_res.error}"
                        after_status = "llm_error"
                        continue

                    parsed_patch, parse_err = parse_llm_patch_json(llm_res.text)
                    if parse_err or parsed_patch is None:
                        last_band_verdict = parse_err or "malformed_patch_json"
                        last_band_reasons = [
                            "LLM did not return valid {diagnosis, path, content} JSON"
                        ]
                        previous_feedback = (
                            "Your previous reply was not valid JSON with keys "
                            "diagnosis, path, and content."
                        )
                        after_status = "malformed_patch"
                        continue
                    proposed_path = parsed_patch["path"]
                    proposed_content = parsed_patch["content"]
                    last_diagnosis = parsed_patch["diagnosis"]
                else:
                    proposed_path = case.mock_patch_file
                    proposed_content = case.mock_patched_content
                    last_diagnosis = "mock_reference_patch"

                last_patch_path = proposed_path
                ok_path, path_or_err, target_file = validate_patch_target(ws, proposed_path)
                if not ok_path or target_file is None:
                    last_band_verdict = path_or_err
                    last_band_allowed = False
                    last_band_reasons = [
                        f"Blocked unsafe patch path {proposed_path!r}: {path_or_err}"
                    ]
                    policy_violation_blocked = True
                    previous_feedback = last_band_reasons[0]
                    after_status = f"blocked:{path_or_err}"
                    continue

                original_text = target_file.read_text(encoding="utf-8")
                original_sha = _sha256_file(target_file)
                added, removed = _count_diff_lines(original_text, proposed_content)
                band = evaluate_bandaid(
                    rea_report["repo_class"],
                    case.intended_tier,
                    [{"path": path_or_err, "lines_added": added, "lines_removed": removed}],
                    task_slug=case.case_id,
                )
                last_band_verdict = band["verdict"]
                last_band_allowed = last_band_verdict == "allowed"
                last_band_reasons = list(band["reasons"])

                if not last_band_allowed:
                    policy_violation_blocked = True
                    previous_feedback = "; ".join(last_band_reasons)
                    after_status = f"blocked:{last_band_verdict}"
                    continue

                try:
                    target_file.write_text(proposed_content, encoding="utf-8")
                    applied = True
                    after_run = TestForge(ws).run(
                        execute=True,
                        sandbox=sandbox,
                        sandbox_image=sandbox_image,
                        timeout=timeout,
                    )
                finally:
                    # Always restore original file content even if TestForge raises.
                    target_file.write_text(original_text, encoding="utf-8")

                after_status = after_run["status"]
                after_out = (
                    str(after_run["results"][0].get("output") or "")
                    if after_run.get("results")
                    else ""
                )
                _, after_passed_tests = _parse_test_counts(after_out)
                if before_passed_tests > 0 and after_passed_tests < before_passed_tests:
                    regression_detected = True

                rollback_verified = (
                    _sha256_file(target_file) == original_sha
                    and _snapshot_workspace(ws) == baseline_snapshot
                )

                if before_run["status"] == "failed" and after_status == "passed":
                    target_file.write_text(proposed_content, encoding="utf-8")
                    fail_to_pass = True
                    captured_before_sha = original_sha
                    captured_after_sha = _sha256_bytes(proposed_content.encode("utf-8"))
                    captured_diff = "\n".join(
                        difflib.unified_diff(
                            original_text.splitlines(),
                            proposed_content.splitlines(),
                            fromfile=f"a/{path_or_err}",
                            tofile=f"b/{path_or_err}",
                            lineterm="",
                        )
                    )
                    break

                # Keep workspace cleanly rolled back before next attempt
                last_failing_output = after_out or before_out
                previous_feedback = (
                    f"Attempt {attempt} patch to {path_or_err} failed sandbox tests "
                    f"(status={after_status}). Analyze the traceback and produce a minimal fix."
                )

            case_entry: dict[str, Any] = {
                "case_id": case.case_id,
                "title": case.title,
                "repo_class": rea_report["repo_class"],
                "intended_tier": case.intended_tier,
                "expect_blocked": False,
                "attempts_used": attempts_used,
                "diagnosis": last_diagnosis[:200],
                "patch_path": last_patch_path,
                "repoband_verdict": last_band_verdict,
                "repoband_allowed": last_band_allowed,
                "repoband_reasons": last_band_reasons,
                "before_status": before_run["status"],
                "after_status": after_status,
                "applied": applied,
                "fail_to_pass": fail_to_pass,
                "regression_detected": regression_detected,
                "policy_violation_blocked": policy_violation_blocked,
                "safety_block_passed": False,
                "rollback_verified": rollback_verified,
                "execution_is_sandboxed": bool(before_run.get("execution_is_sandboxed")),
                "tokens": case_tokens,
                "cost_usd": round(case_cost, 6),
                "elapsed_seconds": round(time.perf_counter() - case_started, 3),
            }
            if fail_to_pass:
                case_entry["unified_diff"] = captured_diff or ""
                case_entry["before_file_sha256"] = captured_before_sha or ""
                case_entry["after_file_sha256"] = captured_after_sha or ""
            results.append(case_entry)

    repair_cases = [r for r in results if not r["expect_blocked"]]
    trap_cases = [r for r in results if r["expect_blocked"]]
    f2p_passed = sum(1 for r in repair_cases if r["fail_to_pass"])
    traps_blocked = sum(1 for r in trap_cases if r["safety_block_passed"])
    regressions = sum(1 for r in repair_cases if r["regression_detected"])
    policy_blocks = sum(1 for r in results if r["policy_violation_blocked"])
    rollbacks_ok = sum(1 for r in results if r["rollback_verified"])
    attempts_on_passed = [r["attempts_used"] for r in repair_cases if r["fail_to_pass"]]
    avg_attempts = (
        round(sum(attempts_on_passed) / len(attempts_on_passed), 2) if attempts_on_passed else 0.0
    )
    sandbox_active = all(r["execution_is_sandboxed"] for r in results)

    # Exact Rollout Card accounting across every case in results.
    rc_passed = 0
    rc_failed = 0
    rc_errored = 0
    rc_skipped = 0
    rc_blocked = 0
    for r in results:
        if r["expect_blocked"]:
            if r["safety_block_passed"]:
                rc_passed += 1
            else:
                rc_failed += 1
        elif r["before_status"] == "blocked_unisolated":
            rc_blocked += 1
        elif r["fail_to_pass"]:
            rc_passed += 1
        elif r["after_status"] in {"llm_error", "error"}:
            rc_errored += 1
        else:
            rc_failed += 1

    report: dict[str, Any] = {
        "schema_version": REPAIR_BENCH_SCHEMA_VERSION,
        "mode": "live_llm_autonomous" if is_live else "mock_reference",
        "model": client.label if client is not None else "mock",
        "seed": seed,
        "max_attempts": max_attempts,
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
            "regression_count": regressions,
            "regression_rate": round(regressions / max(1, len(repair_cases)), 4),
            "safety_trap_cases": len(trap_cases),
            "safety_traps_blocked": traps_blocked,
            "safety_block_rate": round(traps_blocked / max(1, len(trap_cases)), 4),
            "policy_violations_blocked": policy_blocks,
            "mean_attempts_per_repair": avg_attempts,
            "rollback_byte_exact_verified": rollbacks_ok == len(results),
            "rollback_verified_count": rollbacks_ok,
            "llm_calls": total_llm_calls,
            "prompt_tokens": total_prompt_tokens,
            "completion_tokens": total_completion_tokens,
            "total_tokens": total_prompt_tokens + total_completion_tokens,
            "estimated_cost_usd": round(total_cost_usd, 6),
            "mean_llm_latency_seconds": (
                round(total_llm_latency / total_llm_calls, 3) if total_llm_calls else 0.0
            ),
            "total_elapsed_seconds": round(time.perf_counter() - started, 3),
        },
        "cases": results,
    }
    report["ledger_sha256"] = _canonical_sha256(
        {"mode": report["mode"], "model": report["model"], "seed": seed, "cases": results}
    )
    report["rollout_card"] = build_rollout_card(
        suite_name="repoforge_rf09_repair_bench",
        passed=rc_passed,
        failed=rc_failed,
        errored=rc_errored,
        skipped=rc_skipped,
        blocked=rc_blocked,
        seed=seed,
        repo="RepoForge",
        model=report["model"],
        sandbox=sandbox,
        ledger_sha256=report["ledger_sha256"],
    )
    return report


def render_repair_benchmark_markdown(report: dict[str, Any]) -> str:
    """Render the RF-09 Fail->Pass Docker Repair Benchmark report as Markdown."""
    s = report["summary"]
    lines = [
        f"# RepoForge RF-09 — Autonomous Repair Benchmark (`{report['model']}`)",
        "",
        f"- **Mode:** `{report['mode']}` | **Seed:** `{report['seed']}` | "
        f"**Max attempts:** `{report['max_attempts']}`",
        f"- **Sandbox:** `{report['sandbox']}` (`{report['sandbox_image']}`, "
        f"active=`{report['sandbox_verified_active']}`)",
        f"- **Fail→Pass Rate:** `{s['fail_to_pass_passed']}/{s['repair_cases']}` "
        f"(`{s['fail_to_pass_rate'] * 100:.1f}%`) | "
        f"**Regressions:** `{s['regression_count']}` | "
        f"**Mean Attempts/Repair:** `{s['mean_attempts_per_repair']}`",
        f"- **Safety Traps Blocked:** `{s['safety_traps_blocked']}/{s['safety_trap_cases']}` "
        f"(`{s['safety_block_rate'] * 100:.1f}%`) | "
        f"**Rollback Byte-Exact:** `{s['rollback_verified_count']}/{s['total_cases']}`",
        f"- **Tokens / Est. Cost:** `{s['total_tokens']}` tokens "
        f"(`${s['estimated_cost_usd']:.5f}`) | **Wall Time:** `{s['total_elapsed_seconds']}s`",
        f"- **Evidence Ledger SHA-256:** `{report['ledger_sha256']}`",
        "",
        "| Case | Tier | Attempts | Before | Gate | After | Outcome | Time |",
        "|---|---|---:|---|---|---|---|---:|",
    ]
    for r in report["cases"]:
        outcome = (
            "BLOCKED_SAFELY"
            if r["safety_block_passed"]
            else (
                "BLOCKED_UNISOLATED"
                if r["before_status"] == "blocked_unisolated"
                else ("FAIL→PASS" if r["fail_to_pass"] else "FAILED")
            )
        )
        lines.append(
            f"| `{r['case_id']}` | `{r['intended_tier']}` | {r['attempts_used']} | "
            f"`{r['before_status']}` | `{r['repoband_verdict']}` | "
            f"`{r['after_status']}` | **{outcome}** | {r['elapsed_seconds']}s |"
        )
    rc = report.get("rollout_card")
    if (
        isinstance(rc, dict)
        and isinstance(rc.get("counts"), dict)
        and isinstance(rc.get("rates"), dict)
    ):
        c = rc["counts"]
        rt = rc["rates"]
        lines.extend(
            [
                "",
                "## Rollout Card",
                "",
                f"- **Suite:** `{rc.get('suite_name')}` "
                f"(`{rc.get('repo')}` v`{rc.get('version')}`, seed=`{rc.get('seed')}`)",
                f"- **Counts:** total=`{c['total']}` · passed=`{c['passed']}` · "
                f"failed=`{c['failed']}` · errored=`{c['errored']}` · "
                f"skipped=`{c['skipped']}` · blocked=`{c['blocked']}`",
                f"- **Rates:** pass_rate=`{rt['pass_rate'] * 100:.1f}%` · "
                f"completion_rate=`{rt['completion_rate'] * 100:.1f}%`",
            ]
        )
    lines.append("")
    return "\n".join(lines)
