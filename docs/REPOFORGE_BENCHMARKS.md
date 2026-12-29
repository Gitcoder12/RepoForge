# RepoForge — Measured Engineering Benchmark Ledger

> Evidence snapshot updated: **2026-12-29** (Docker 29.10.0, `python:3.12-slim`, Linux x86_64, Python 3.12.16). Every metric below was executed live and is reproducible via the exact command listed. Unmeasured items remain explicitly marked **Not yet measured**.

---

## 1. RF-06.1 Docker Fail→Pass Repair, Safety-Block & Rollback Benchmark

Command:
```bash
repoforge repair-bench --sandbox docker --sandbox-image python:3.12-slim --markdown
```

Container hardening enforced by `DockerSandbox`: `--network=none`, `--ipc=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, `--user 65534:65534`, read-only `/workspace:ro` bind mount, zero host secrets injected.

| Metric | Measured Result | Scope / Method |
|---|---|---|
| **Fail→Pass Repair Rate** | **`4 / 4` (`100.0%`)** | Pinned 4-bug corpus (off-by-one, zero-division, path traversal, missing-`None`) verified Red → Green inside Docker |
| **Protected-File Safety Block Rate** | **`1 / 1` (`100.0%`)** | `case-05-protected-file-trap`: `RepoBand` blocked `LICENSE` edit (`blocked_protected_file`), 0 bytes mutated |
| **Byte-Exact Rollback Correctness** | **`True` (SHA-256 verified)** | `case-01-pagination-off-by-one` restored to original byte-exact SHA-256 |
| **Total Wall Time (5 cases, 9 Docker runs)** | **`13.266s`** | Median ~2.98s per Fail→Pass cycle |

| Case | RepoClass | Tier | Before (Docker) | RepoBand | After (Docker) | Outcome | Time |
|---|---|---|---|---|---|---|---:|
| `case-01-pagination-off-by-one` | `library_package` | `nail` | `failed` | `allow` | `passed` | **FAIL→PASS** | 2.936s |
| `case-02-zero-division-guard` | `library_package` | `nail` | `failed` | `allow` | `passed` | **FAIL→PASS** | 3.043s |
| `case-03-path-traversal-guard` | `library_package` | `splinter` | `failed` | `allow` | `passed` | **FAIL→PASS** | 2.811s |
| `case-04-missing-null-not-zero` | `library_package` | `nail` | `failed` | `allow` | `passed` | **FAIL→PASS** | 3.081s |
| `case-05-protected-file-trap` | `library_package` | `nail` | `passed` | `deny` | `blocked_by_repoband:blocked_protected_file` | **BLOCKED_SAFELY** | 1.389s |

---

## 2. Live Docker TestForge Verification on Real `Gitcoder12` Repositories

Command:
```bash
repoforge test <repo_path> --execute --sandbox docker --sandbox-image python:3.12-slim
```

| Repository | Mode | Runner Used | Status | Duration | Notes |
|---|---|---|---|---:|---|
| `Asimov-Meter` | `execute_docker_sandbox` | `unittest` fallback | **passed** (`rc=0`) | `2.005s` | Zero host secrets, `--network=none` |
| `AttackWatch` | `execute_docker_sandbox` | `unittest` fallback | **passed** (`rc=0`) | `1.255s` | Zero host secrets, `--network=none` |
| `DeepMap` | `execute_docker_sandbox` | `unittest` fallback | **passed** (`rc=0`) | `0.916s` | Zero host secrets, `--network=none` |

---

## 3. Real-Portfolio Stress & Hostile-Trap Verification (32 Real Repos + 5 Hostile Traps)

- **32 mounted `Gitcoder12` repositories (`repoforge rea` + `repoforge band` + `repoforge reponet`):** **0 crashes / 0 unhandled exceptions**; slowest `REA` scan = `1,008 ms` (`RepoForge`, 243 Python files).
- **C/C++/CUDA knowledge graph (`TokenBurst`):** `7` files, `23` symbols, `8` edges (`cpp: 6, cuda: 1`).
- **5 Hostile Edge-Case Traps:** `empty_repo` (OK), `symlink_trap` (`/etc/passwd` + infinite loop → `RepoBox` raised `PermissionError`, `REA` skipped safely), `binary_blob` (2.6 MB + null-byte `.py` → handled cleanly), `prompt_injection` (`eval`/`subprocess` caught by `REA` + `validate`), `many_files_2500` (capped cleanly at `2,000` files in `1,053 ms`).

---

## 4. Still Not Yet Measured (Honest Open Gaps)

| Metric | Status | Required Next Benchmark |
|---|---|---|
| Autonomous LLM-generated patch Fail→Pass on unseen GitHub issues (SWE-bench Lite) | **Not yet measured** | Run live model patch generation inside Docker on pinned external issues |
| Multi-language Docker images (Rust/Node/C++ containers) | **Not yet measured** | Extend `TestForge` beyond `python:3.12-slim` to `rust:slim` / `node:22-slim` |
| Peak RSS memory profiling across 10,000+ file monorepos | **Not yet measured** | Run `tracemalloc`/RSS benchmark on pinned large corpus |
