# ARK + RepoForge — Central Failure & Gap Ledger

**Last updated:** 2026-12-31 (`v2.0.0` hardening pass)  
**Rule:** Keep this ledger synchronized across `Gitcoder12/ARK` and `Gitcoder12/RepoForge`. Never hide a failure or mark a gap closed without a reproducible test, command, or external verification artifact.

---

## 1. Active Gaps (Open — Fighting Together Next)

| ID | Repo | Area | Exact Failure / Gap | Current Evidence | Target |
|---|---|---|---|---|---|
| **F-01** | ARK | Phase 1 PRs | Open PRs `#196` (`ARK-04.1`) and `#197` (`ARK-07.1`) are CI-green awaiting merge approval on `main`; PR `#189` has merge conflicts | GitHub PR check | Before v2.0 merge |
| **F-02** | RepoForge | Legacy Hygiene | Non-package legacy files in `src/providers/` and `src/utils/` still carry 153 `ruff` errors outside canonical `src/repoforge/` | `ruff check src` | v2.1 |
| **F-03** | RepoForge | Real Host Isolation | `GVisorSandbox` (`runsc`) and Sandbox Escape Suite are flag- and unit-verified, **not yet deployment-verified on a real `runsc` Linux runner** (ROADMAP #27) | No `runsc` daemon in CI/VM | v2.1 |
| **F-04** | RepoForge | Vision Benchmark | Defect localization is still a 10-case synthetic fixture; `V-06` (20–50 real-repo tasks), `V-07` (`.bootstrap` contract), and `V-08` (real solve-rate taxonomy) are unbuilt | `ROADMAP.md` Vision Track | v2.1 |
| **F-05** | ARK | Vision Eval & Auth | `V-03` (ARK-owned credential vault + OpenAI/Anthropic/Ollama adapters), `V-04` (100-case real-model multi-turn suite), and `V-05` (2-model `ark compare` published run) are unbuilt | `ROADMAP.md` Vision Track | v2.1 |
| **F-06** | ARK | Open-Weights Interp | `ark interp-demo` validates causal patching on a 2-layer synthetic NumPy transformer; `scripts/run_interp_gpt2_patching.py` still needs external execution on real GPT-2/Pythia weights | `PROJECT_STATUS.md` | v2.1 |
| **F-07** | Both | Policy Unification | Policy engines remain split (`RepoForge` `PolicyEngine` vs. `ARK` `ConstitutionEngine`/`IronBox`) instead of one shared policy-as-code engine (ROADMAP #25) | Architecture audit | v2.1 / v3.0 |
| **F-08** | ARK | Kernel Telemetry | Linux `eBPF` collector (ROADMAP #24) and gated live tool-agent execution (ROADMAP #28) are unbuilt; requires eBPF-capable Linux host | `ROADMAP.md` Phase 5 | v3.0 |
| **F-09** | Both | Rust Crates | `rust/crates/ark-core` and `rust/crates/forge-scanner` remain `v0.1.0` with minimal tests (4 and 3 tests) and no PyO3/FFI bridge | `Cargo.toml` | v2.1 / v3.0 |

---

## 2. Resolved Failures (Caught & Fixed in `v2.0.0`, Verified by Automated Tests)

| ID | Repo | Stage | Failure Found | Fix & Verification |
|---|---|---|---|---|
| **FX-01** | RepoForge | RF-04 | `PolicyEngine._normalize_path()` replaced `\\\\` (double backslash) and checked literal `"\\x00"`, allowing `.git\config` and `foo\..\secret` to bypass policy | Fixed to `"\x00"` and `\\` → `/`; tested in `tests/test_v2_deepening_rf01_to_rf07.py` |
| **FX-02** | RepoForge | RF-04 | `Warden` lowercased prompts then matched uppercase `DROP TABLE` / `subprocess\.Popen` without `re.IGNORECASE` | Added `re.IGNORECASE`; verified in tests |
| **FX-03** | RepoForge | RF-04 | `Validator` `ThreatVisitor` missed import aliases (`from os import system`, `import subprocess as sp`) and `pickle`/`compile`/`yaml.load` | Added alias tracking + unsafe-call checks |
| **FX-04** | RepoForge | RF-04 | `RepoBand._is_protected()` was case-sensitive and used `.lstrip("./")` which stripped leading `.` from `.github/workflows/*` | Fixed prefix stripping + case-insensitive matching |
| **FX-05** | RepoForge | RF-05 | `repair_live.py` sealed `ledger_sha256` *before* mutating `history_fix_id`/`history_fix_ids`, invalidating every saved ledger | Sealed digest after mutation + added `verify_live_repair_ledger()` |
| **FX-06** | RepoForge | RF-05 | `_export_verified_edits()` created `repoband/fix-*` instead of `repoforge/repair/*` without clean-tree checks | Aligned to `repoforge/repair/fix-*` + clean-tree/branch guards |
| **FX-07** | RepoForge | RF-09 | `_parse_unittest_counts()` only matched `unittest` (`Ran N tests`), leaving pytest counts at `0` and regression detection dead | Replaced with `_parse_test_counts()` parsing both `pytest` and `unittest` |
| **FX-08** | RepoForge | RF-07 | `audit_contract.py` ignored `verify_audit_ledger()["valid"]` on append, skipped sanitizing `parse_result`, and lacked file locks | Fail-closed append, recursive sanitization, monotonic sequence, `fcntl.flock` |
| **FX-09** | RepoForge | RF-01 | `PromptTemplate.render()` looped `.replace()` sequentially (chained placeholder injection) | Replaced with single-pass `_VAR_RE.sub(...)` |
| **FX-10** | RepoForge | RF-02 | `RepoBox` copied `.git/hooks/*` and ran `git` without disabling `core.fsmonitor`/`core.hooksPath` | Quarantined `.git/hooks/*` + safe Git `-c` flags + cross-process `flock` |
| **FX-11** | ARK | ARK-02 | `ironbox.py` `_normalize_path()` did not resolve `..`, allowing `src/../../.github/workflows/ci.yml` to bypass `allowed_path_prefixes` and evade `protected_paths`/`honeypot_targets` | Canonical `posixpath.normpath` + NUL/root-escape rejection |
| **FX-12** | ARK | ARK-05 | `learned_benchmark.py` crashed with `TypeError` on `DEFAULT_CONDITIONS` (`noise_std=` / `delay_steps=` wrong kwargs) | Fixed to `std=` / `delay=`; regression tested across all `DEFAULT_CONDITIONS` |
| **FX-13** | ARK | ARK-08 | `evidence_dashboard.py` dropped real `ark eval` reports (wrong keys) and labeled unverified files `"Verified SHA-256"` | Fixed schema parsing + live SHA-256 recomputation (`VERIFIED` vs. `TAMPERED`) |
| **FX-14** | ARK | ARK-09 | `ironbox_triad.py` silently overwrote genuine live-LLM stealth payloads with mock templates; `cli.py` dropped `--registry` under `--seeds` | Preserved live stealth payloads, logged `substituted_attacks`, wired `--registry` |
| **FX-15** | ARK | ARK-06 | `TinyTransformer.forward()` allowed negative token IDs to silently index from the end of `W_E` | Enforced `0 <= tok < vocab_size` + non-bool checks |
| **FX-16** | ARK | ARK-07 | `Paralyzer.sync_from_threat()` restored energy upward even when locked; `run_calibration_benchmark()` never used `s_train` | Monotonic lock/energy + true 3-way `s_train`/`s_cal`/`s_ood` split |
| **FX-17** | Both | Phase 3 | Missing `SECURITY.md`, `CODEOWNERS`, `MAINTAINERS.md`, `docs/PROMPT_LIBRARY_TRUST_BOUNDARY.md`, CI `mypy`, and deprecated `pyproject.toml` license table | Added all Phase 3 docs, wired `mypy` into CI, migrated to SPDX `license` string |
