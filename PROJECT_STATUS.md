# Project Status — RepoForge Omega

**Snapshot date:** 2026-12-26  
**Package version:** `0.6.0`  
**Default branch:** `main`

## Overview

RepoForge Omega is a fail-closed repository intelligence, workspace management (**RepoBox**), and controlled code-engineering CLI (`src/repoforge/`). Its default stance is inspect-first with explicit SHA-256 plan-digest approval, `RF-03` repair-branch isolation, TOCTOU pre-write verification, tamper-evident checkpoint rollbacks, and opt-in Docker OS sandboxing.

## Verified Components

| Component | Status | Notes |
|---|---|---|
| **RepoBox Workspace Manager** (`src/repoforge/repobox.py`, `repoforge box ...`) | Verified | `import`, `create`, `list`, `inspect`, `plan`, `diff`, `apply --digest`, `rollback --checkpoint`, `graph --impact`, `verify`, `export`; per-root `threading.RLock` concurrency safety; original source directory is never mutated |
| **SHA-256 Plan Digest & Checkpoints** (`src/repoforge/plan_digest.py`) | Verified | Binds human approval to base Git SHA, normalized actions, and pre-write file hashes; fails closed on wrong digest, moved `HEAD`, TOCTOU edits, or symlink swaps; atomic `before/` snapshots enable verified rollback with empty-dir pruning |
| **Multi-Language Knowledge Graph** (`src/repoforge/graph.py`) | Verified | Python `ast` (handles Py 3.10 null-byte `ValueError`) + Rust / TS / JS (`tree-sitter` optional with deterministic fallback); SHA-256 incremental cache (`<2s` on 500-file re-index) + cycle-safe reverse BFS impact ranking |
| **Hardened Opt-In Docker Sandbox** (`src/repoforge/sandbox.py`, `testing.py`, `validator.py`) | Verified | Host execution stays strictly fail-closed (`blocked_unisolated`); `--sandbox docker` enforces `--network=none`, `--ipc=none`, `--read-only`, `--cap-drop=ALL`, `no-new-privileges`, `--ulimit nofile=256:256`, bounded PIDs/RAM/CPU, `/workspace:ro`, zero host secrets |
| **Defect-Localization Benchmark** (`src/repoforge/benchmarks/localization.py`, `docs/REPOBOX_BENCHMARKS.md`) | Verified | 10-case fixture: `Recall@1 = 0.80`, `Recall@3 = 0.80`, `Recall@5 = 0.90`, `MRR = 0.835` with explicit negative results on 2-hop indirect & synonym-only queries |
| **Legacy Archive & Security Hygiene** (`legacy/`, `src/fix/`) | Verified | 48 zero-reference legacy root `.py` scripts relocated via `git mv` into `legacy/` (**0 deletions**); `policy_engine.py`, `action_runner.py`, and `git_manager.py` preserved at root; legacy `src/fix/` scripts neutralized (0 `os.system()` calls verified by AST test) |

## Verification Record

| Check | Result |
|---|---|
| Unit, Adversarial & Chaos Test Suite (`pytest -q`) | **442 passed, 0 failed** (live Docker integration test runs when Docker daemon is reachable and skips cleanly otherwise) |
| Lint & Format (`ruff check` + `ruff format --check src/repoforge tests`) | Passing (0 errors, 112/112 formatted) |
| Clean Wheel Build (`pip wheel . --no-deps --no-build-isolation`) | Passing (`Successfully built repoforge`) |
| Cross-Platform GitHub Actions CI | **14/14 jobs PASS** (Python 3.10–3.13 + Ubuntu/macOS/Windows + mutation/path-safety regression) |

## Honest Scope Boundaries & Limitations

- RepoForge is a verified engineering prototype, not an autonomous zero-supervision repair service.
- Docker container isolation depends on the host kernel and container runtime; it does not claim VM-level or hardware isolation.
- Defect-localization metrics come from a 10-case synthetic fixture; evaluation against SWE-bench or production issue trackers remains future work.
