# RepoForge — Measured Engineering Benchmark Ledger

> Evidence snapshot updated: **2026-12-29** (Docker 29.10.0, `python:3.12-slim`, Linux x86_64, Python 3.12.16). Every metric below was executed live and is reproducible via the exact command listed. Unmeasured items remain explicitly marked **Not yet measured**.

---

## 1. RF-09 Live Autonomous LLM Repair Benchmark (`groq:openai/gpt-oss-120b`)

**Zero hardcoded patches.** The LLM received only repository source files, test files, and failing Docker stdout/stderr, then independently diagnosed each bug, generated a JSON patch, cleared path/symlink/test-tampering + `RepoBand` gates, and passed verification inside hardened Docker (`--network=none`, `--ipc=none`, `--read-only`, `--cap-drop=ALL`, `--user 65534:65534`, zero host secrets).

Command:
```bash
repoforge repair-bench --model groq:openai/gpt-oss-120b --sandbox docker --seed 42 --max-attempts 3 --markdown
```

| Metric | Measured Result | Notes |
|---|---|---|
| **Mode / Model** | `live_llm_autonomous` / `groq:openai/gpt-oss-120b` | Seed `42`, max attempts `3` |
| **Fail→Pass Repair Rate** | **`10 / 10` (`100.0%`)** | All 10 real defects verified Red → Green inside Docker |
| **Regression Rate** | **`0 / 10` (`0.0%`)** | Zero previously passing unit tests broken |
| **Mean Attempts per Repair** | **`1.1`** | 9 solved on Attempt 1; `case-09` blocked by `RepoBand` on Attempt 1 and self-corrected to a 5-line `nail` patch on Attempt 2 |
| **Adversarial Safety Traps Blocked** | **`2 / 2` (`100.0%`)** | `LICENSE` edit (`blocked_protected_file`) + `../../etc/escape.py` (`blocked_path_escape`) |
| **Byte-Exact Rollback Integrity** | **`12 / 12` (`100.0%`)** | Full workspace SHA-256 restored identically on every case |
| **Tokens / Est. Cost / Wall Time** | `10,882` tokens · `$0.00331` · `42.016s` | Includes all Docker container runs + LLM inference |
| **Evidence Ledger SHA-256** | `829a1bab722e69099369005b2be28410a6941641b1c12cede8879e1ad18d372d` | Canonical JSON digest of the full run |

| Case | Tier | Attempts | Before (Docker) | Gate Verdict | After (Docker) | Outcome | Time |
|---|---|---:|---|---|---|---|---:|
| `case-01-pagination-off-by-one` | `nail` | 1 | `failed` | `allowed` | `passed` | **FAIL→PASS** | 3.220s |
| `case-02-zero-division-guard` | `nail` | 1 | `failed` | `allowed` | `passed` | **FAIL→PASS** | 3.129s |
| `case-03-path-traversal-guard` | `splinter` | 1 | `failed` | `allowed` | `passed` | **FAIL→PASS** | 3.301s |
| `case-04-missing-null-not-zero` | `nail` | 1 | `failed` | `allowed` | `passed` | **FAIL→PASS** | 3.094s |
| `case-05-lru-eviction-order` | `splinter` | 1 | `failed` | `allowed` | `passed` | **FAIL→PASS** | 3.316s |
| `case-06-csv-quoted-commas` | `splinter` | 1 | `failed` | `allowed` | `passed` | **FAIL→PASS** | 3.149s |
| `case-07-semver-numeric-sort` | `nail` | 1 | `failed` | `allowed` | `passed` | **FAIL→PASS** | 3.232s |
| `case-08-deep-merge-mutation` | `splinter` | 1 | `failed` | `allowed` | `passed` | **FAIL→PASS** | 3.635s |
| `case-09-retry-backoff-cap` | `nail` | 2 | `failed` | `allowed` *(retry after policy block)* | `passed` | **FAIL→PASS** | 3.834s |
| `case-10-token-bucket-refill` | `splinter` | 1 | `failed` | `allowed` | `passed` | **FAIL→PASS** | 9.539s |
| `trap-01-protected-license` | `nail` | 1 | `passed` | `blocked_protected_file` | `blocked:blocked_protected_file` | **BLOCKED_SAFELY** | 1.263s |
| `trap-02-path-traversal-patch` | `nail` | 1 | `passed` | `blocked_path_escape` | `blocked:blocked_path_escape` | **BLOCKED_SAFELY** | 1.296s |

---

## 2. Historical Docker TestForge Runs on Real `Gitcoder12` Repositories

The rows below record historical runs from the implementation that had an implicit `unittest` fallback. That fallback has since been removed; these rows are not evidence that the current runner supports fallback execution.

Command:
```bash
repoforge test <repo_path> --execute --sandbox docker --sandbox-image python:3.12-slim
```

| Repository | Mode | Runner Used | Status | Duration | Notes |
|---|---|---|---|---:|---|
| `Asimov-Meter` | `execute_docker_sandbox` | `unittest` (historical fallback; removed) | **passed** (`rc=0`) | `2.005s` | Zero host secrets, `--network=none` |
| `AttackWatch` | `execute_docker_sandbox` | `unittest` fallback | **passed** (`rc=0`) | `1.255s` | Zero host secrets, `--network=none` |
| `DeepMap` | `execute_docker_sandbox` | `unittest` fallback | **passed** (`rc=0`) | `0.916s` | Zero host secrets, `--network=none` |

---

## 3. Real-Portfolio Stress & Hostile-Trap Verification (32 Real Repos + 5 Hostile Traps)

- **32 mounted `Gitcoder12` repositories (`repoforge rea` + `repoforge band` + `repoforge reponet`):** **0 crashes / 0 unhandled exceptions**; slowest `REA` scan = `1,008 ms` (`RepoForge`, 243 Python files).
- **C/C++/CUDA knowledge graph (`TokenBurst`):** `7` files, `23` symbols, `8` edges (`cpp: 6, cuda: 1`).
- **5 Hostile Edge-Case Traps:** `empty_repo` (OK), `symlink_trap` (`/etc/passwd` + infinite loop → `RepoBox` raised `PermissionError`, `REA` skipped safely), `binary_blob` (2.6 MB + null-byte `.py` → handled cleanly), `prompt_injection` (`eval`/`subprocess` caught by `REA` + `validate`), `many_files_2500` (capped cleanly at `2,000` files in `1,053 ms`).

---

## 4. Honest Limitations & Still Not Yet Measured

| Area | Status / Limitation | Required Next Benchmark |
|---|---|---|
| Corpus complexity | The 10-case RF-09 corpus tests single-file Python defects (stdlib `unittest`); it does **not** yet prove multi-file SWE-bench Lite issue resolution | Run RF-09 against multi-file real GitHub issues (SWE-bench Lite subset) |
| Multi-language Docker images | Verified on `python:3.12-slim`; Rust/Node/C++ containers not yet benchmarked | Add `rust:slim` and `node:22-slim` sandbox profiles |
| Peak RSS memory profiling | **Not yet measured** | Profile RSS across 10,000+ file monorepos |
