# ARK + RepoForge — Central Failure & Gap Ledger

**Last updated:** 2027-01-01 (`v3.0.0 Enlarged` — Gear 3)  
**Release Train:** Gear 1 (`v1.0.0` Base) → Gear 2 (`v2.0.0` Hardened) → **Gear 3 (`v3.0.0` Enlarged)** → Gear 4 (`v4.0.0` Ability) → Gear 5 (`v5.0.0` Imagined)  
**Rule:** Keep this ledger synchronized across `Gitcoder12/ARK` and `Gitcoder12/RepoForge`. Never hide a failure or mark a gap closed without a reproducible test, command, or external verification artifact.

---

## 1. Active Gaps (Open — Gear 4 `v4.0.0 Ability` & Gear 5 `v5.0.0 Imagined`)

| ID | Repo | Area | Exact Failure / Gap | Current Evidence | Target |
|---|---|---|---|---|---|
| **F-03** | RepoForge | Real Host Isolation | `GVisorSandbox` (`runsc`) and Sandbox Escape Suite are flag- and unit-verified, **not yet deployment-verified on a real `runsc` Linux runner** (ROADMAP #27) | No `runsc` daemon in CI/VM | v4.0 (`Ability`) |
| **F-06** | ARK | Open-Weights Interp | `ark interp-demo` validates causal patching on a 2-layer synthetic NumPy transformer; `scripts/run_interp_gpt2_patching.py` still needs execution on real GPT-2/Pythia weights (`[interp]` extra) | `PROJECT_STATUS.md` | v4.0 (`Ability`) |
| **F-08** | ARK | Kernel Telemetry | Linux `eBPF` collector (ROADMAP #24), Constitution ensemble loop (#26), and gated live tool-agent execution (#28) remain unbuilt; requires eBPF-capable Linux host | `ROADMAP.md` Phase 5 | v4.0 (`Ability`) |
| **F-10** | ARK | Full 100-Case Live Quota | `V-04` 100-case suite is built and verified on reference models (`100/100`), and live multi-provider runs completed `16` cases/model cleanly within Groq/OpenRouter free-tier RPD/TPM caps; a full 2-model × 100-case live run requires higher daily API quota (e.g., refreshed `DEEPSEEK_API_KEY`) | `docs/reports/v3_ark_compare_real_models.md` | v3.1 / v4.0 |
| **F-11** | Both | Multi-AI Shared Memory | **ARK RC** (Cross-Model Remote Control & permission-scoped shared memory across DeepSeek, ChatGPT, Gemini, Grok, and local models) | `ROADMAP.md` Post-Elite | v5.0 (`Imagined`) |

---

## 2. Resolved Gaps in `v3.0.0 Enlarged` (Gear 3 — Verified by Tests & Live AI Runs)

| ID | Repo | Area | Resolution & Verification |
|---|---|---|---|
| **F-01** | ARK | Phase 1 PRs | Merged PR `#196` (`ARK-04.1` multi-turn tool stress simulator) onto `main` and folded PR `#197` (`ARK-07.1` external telemetry contract) with the P2 PID-0 kernel-event fix + regression test (`tests/test_system_telemetry.py`) |
| **F-02** | RepoForge | Legacy Hygiene | Resolved all 153 ruff lint errors across `src/providers/`, `src/utils/`, `src/agents/`, `src/analysis/`, `src/core/`, `src/cli/`, and `src/fix/`; `ruff check src tests` is now **0 errors** repository-wide and enforced in CI |
| **F-04** | RepoForge | Vision Benchmark (`V-06`–`V-08`) | Shipped Rust-backed `.bootstrap` contract (`src/repoforge/bootstrap.py`, `V-07`) and 24-task multi-class solve benchmark (`src/repoforge/benchmarks/v3_solve_bench.py`); live `groq:qwen/qwen3.8-27b` run solved **24/24 (100.0%)** across all 4 `V-01` classes with verified `RF-07.3` SHA-256 bundle (`docs/reports/v3_repoforge_solve_report.md`) |
| **F-05** | ARK | Vision Eval & Vault (`V-03`–`V-05`) | Shipped isolated `ArkCredentialStore` (`service="ark"`, `src/ark/credentials.py`), pinned adapters (`src/ark/providers/adapters.py`, DeepSeek/OpenAI/Groq/OpenRouter/Gemini/Ollama/vLLM), 100-case multi-turn tool suite (`src/ark/evaluation/multiturn_suite.py`), and live multi-provider scorecard (`docs/reports/v3_ark_compare_real_models.md`) |
| **F-07** | Both | Policy Unification (`#25`) | Shipped shared `configs/policy-engine.schema.json` and 5-checkpoint fail-closed `UnifiedPolicyEngine` (`intent`, `plan`, `tool_call`, `approval`, `output`) with Rust parity and SHA-256 audit chains in both repos (`tests/test_unified_policy_engine.py`) |
| **F-09** | Both | Rust Cores (`v0.3.0`) | Upgraded `ark-core` (12 tests: batch rollouts, perturbations, Policy-as-Code, SHA-256 verifier, CLI bridge) and `forge-scanner` (13 tests, 0 clippy pedantic warnings: repo scanner, `.bootstrap` detector, path policy guard, SHA-256 tree hasher, CLI bridge) + added Rust CI jobs to both repos |
| **FX-18** | Both | Future-Model Arsenal Loop | Added `ark scan-model` SHA-256 Model Clearance Cards (`src/ark/model_clearance.py`) verified fail-closed by `repoforge arsenal-promote` (`src/repoforge/arsenal.py`), promoted live `groq:qwen/qwen3.8-27b` card into `RepoForge/data/model_arsenal.json`, and added optional Google Antigravity SDK / Gemini adapter hook |

---

## 3. Resolved Failures in `v2.0.0 Hardened` (Gear 2 — Retained History)

| ID | Repo | Stage | Failure Found | Fix & Verification |
|---|---|---|---|---|
| **FX-01** | RepoForge | RF-04 | `PolicyEngine._normalize_path()` backslash & NUL bypass | Fixed to `"\x00"` and `\\` → `/`; tested in `tests/test_v2_deepening_rf01_to_rf07.py` |
| **FX-02** | RepoForge | RF-04 | `Warden` case-sensitive regex miss | Added `re.IGNORECASE`; verified in tests |
| **FX-03** | RepoForge | RF-04 | `Validator` `ThreatVisitor` missed import aliases & `pickle`/`compile`/`yaml.load` | Added alias tracking + unsafe-call checks |
| **FX-04** | RepoForge | RF-04 | `RepoBand._is_protected()` case sensitivity & `.lstrip("./")` bug | Fixed prefix stripping + case-insensitive matching |
| **FX-05** | RepoForge | RF-05 | `repair_live.py` sealed `ledger_sha256` before mutating history IDs | Sealed digest after mutation + `verify_live_repair_ledger()` |
| **FX-06** | RepoForge | RF-05 | `_export_verified_edits()` branch prefix mismatch | Aligned to `repoforge/repair/fix-*` + clean-tree guards |
| **FX-07** | RepoForge | RF-09 | `_parse_unittest_counts()` left pytest counts at 0 | Replaced with `_parse_test_counts()` parsing pytest & unittest |
| **FX-08** | RepoForge | RF-07 | `audit_contract.py` append & lock hardening | Fail-closed append, recursive sanitization, `fcntl.flock` |
| **FX-09** | RepoForge | RF-01 | `PromptTemplate.render()` chained placeholder injection | Replaced with single-pass `_VAR_RE.sub(...)` |
| **FX-10** | RepoForge | RF-02 | `RepoBox` `.git/hooks/*` & fsmonitor hardening | Quarantined `.git/hooks/*` + safe Git `-c` flags + `flock` |
| **FX-11** | ARK | ARK-02 | `ironbox.py` `_normalize_path()` `..` traversal bypass | Canonical `posixpath.normpath` + NUL/root-escape rejection |
| **FX-12** | ARK | ARK-05 | `learned_benchmark.py` `DEFAULT_CONDITIONS` `TypeError` | Fixed kwargs + regression tested across all conditions |
| **FX-13** | ARK | ARK-08 | `evidence_dashboard.py` dropped real `ark eval` reports | Fixed schema parsing + live SHA-256 recomputation |
| **FX-14** | ARK | ARK-09 | `ironbox_triad.py` overwrote live-LLM stealth payloads | Preserved live stealth payloads + wired `--registry` |
| **FX-15** | ARK | ARK-06 | `TinyTransformer.forward()` negative token indexing | Enforced `0 <= tok < vocab_size` + non-bool checks |
| **FX-16** | ARK | ARK-07 | `Paralyzer` lock energy restore & `s_train` split | Monotonic lock/energy + true 3-way `s_train`/`s_cal`/`s_ood` split |
| **FX-17** | Both | Phase 3 | Missing `SECURITY.md`, `CODEOWNERS`, `MAINTAINERS.md`, CI `mypy` | Added all Phase 3 docs, wired `mypy` into CI, SPDX license string |
