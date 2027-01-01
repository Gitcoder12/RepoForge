# RepoForge Omega (`v3.0.0 Enlarged`)

**Repository engineering with evidence, bounded operations, Rust speed, and explicit human control.**
RepoForge inspects codebases, auto-generates read-only `.bootstrap` contracts in Rust, plans engineering work, enforces a unified 5-checkpoint Policy-as-Code boundary, and proves bounded fixes on real multi-class repositories with SHA-256 evidence bundles.

> **Inspect → Bootstrap (Rust) → Plan → Policy → Approval → Patch & Verify → Evidence Bundle**

### `v3.0.0 Enlarged` Highlights (Verified Live Results)
- **Live 24-Task Multi-Class AI Solve Benchmark (`V-06` / `V-08`):** `groq:qwen/qwen3.8-27b` solved **24/24 (100.0%)** across all four `V-01` classes (`python_only` 6/6, `multi_language` 6/6, `no_test_suite` 6/6, `monorepo` 6/6) with **100% Rust `.bootstrap` accuracy**, zero scope violations, and a verified `RF-07.3` SHA-256 bundle — see [v3_repoforge_solve_report.md](docs/reports/v3_repoforge_solve_report.md).
- **Zero-`unsafe` Rust Core (`forge-scanner v0.3.0`):** Compiled binary powering fast scanning, `.bootstrap` contract generation, path-traversal policy checks, and SHA-256 tree hashing (13 Rust tests, 0 clippy pedantic warnings).
- **Unified Policy-as-Code (`ROADMAP #25`):** Same 5-checkpoint fail-closed engine (`intent`, `plan`, `tool_call`, `approval`, `output`) and schema as `Gitcoder12/ARK`.
- **Future-Model Arsenal Loop:** Any newly released AI model scanned by ARK emits a SHA-256 Clearance Card; `repoforge arsenal-promote` verifies it fail-closed before activating it in RepoForge (with DeepSeek, Groq, OpenAI, OpenRouter, local Ollama/vLLM, and optional Google Antigravity SDK / Gemini hooks).
- **Verification:** `582` Python tests + `13` Rust tests, `0` ruff errors across the entire repo, `0` mypy errors on integrity-critical modules.

## Quickstart

Python 3.10+.

```bash
git clone https://github.com/Gitcoder12/RepoForge.git && cd RepoForge
python -m pip install -e ".[dev]"
repoforge forge . "Inspect this repository and propose prioritized improvements"
```

The Forge command defaults to read-only inspection and proposal. Review the plan before considering any write-enabled workflow.

## Where to put the repository you want RepoForge to inspect

**For an existing local repository, pass its folder path immediately after `repoforge box import`.** Do not put the target inside the RepoForge source tree.

Windows PowerShell example:

```powershell
repoforge box import "C:\Users\you\Projects\my-target-repo"
repoforge box list
repoforge box inspect <project-id>
```

macOS/Linux example:

```bash
repoforge box import "$HOME/Projects/my-target-repo"
repoforge box list
repoforge box inspect <project-id>
```

The import command copies the selected local repository into RepoBox's managed workspace. The original folder is the **source**; RepoBox is the **working copy**. Use the project ID printed by import (or shown by `box list`) for subsequent `box` commands. If you want RepoBox stored somewhere else, pass `--box-dir "PATH"` to each relevant command.

This RepoBox workflow is distinct from `repoforge forge .`: the dot means “the current directory” for Forge inspection. Run it from the target repository when that is the repository you want Forge to inspect.

## Serial Module Flow (`RF-01` → `RF-08`)

Modules follow one fixed 8-stage execution lifecycle so every feature has an exact home:

```text
[RF-01 Discover] → [RF-02 Isolate] → [RF-03 Reverse-Engineer] → [RF-04 Classify & Guard]
       ↑                                                                   ↓
[RF-08 Bridge ↔ ARK] ← [RF-07 Log & Upgrade] ← [RF-06 Verify] ← [RF-05 Surgical Patch]
```

| Serial | Stage | Modules (`src/repoforge/`) | CLI Commands | Responsibility |
|---|---|---|---|---|
| **RF-01** | **Discover** | `repo_feed.py`, `repo_inventory.py`, `model_discovery.py`, `model_routing.py`, `prompt_library/` | `feed`, `repos`, `models`, `providers` | Read-only radar of GitHub repos & candidate models (metadata only, zero cloning). |
| **RF-02** | **Isolate** | `repobox.py`, `target_workspace.py`, `sandbox.py` | `box import`, `box list` | Isolate workspace (or sparse-clone only target dirs) and create `repoforge/repair/<task>` without touching `main`. |
| **RF-03** | **Reverse-Engineer** | `rea.py`, `blacksmith.py`, `graph.py`, `dictionary.py`, `megazord.py`, `reponet.py` | `rea`, `blacksmith`, `megazords`, `reponet` | X-ray entry points, CLI/HTTP/C++/CUDA interfaces, dependency hubs, sparse-clone plans, complementary pairings (`megazords`), and similar-repo strengthening clusters (`reponet`, `RF-03.1`). |
| **RF-04** | **Classify & Guard** | `repoband.py`, `policy.py`, `security/`, `validator.py`, `plan_digest.py`, `discipline.py` | `band`, `validate` | Classify `RepoClass`, enforce surgical budgets (`nail`/`splinter`/`fracture`/`amputation`), block protected files & unsafe calls. |
| **RF-05** | **Surgical Patch** | `forge.py`, `repair_live.py`, `action_runner.py`, `scaffolder.py`, `upgrades.py`, `laser.py` | `repair`, `forge`, `generate`, `create` | Propose & Docker-verify surgical repairs on any real repo (`repair`, `RF-10`: `RepoHistory` cache-first → live LLM + standby failover → `RepoBand` → Docker → auto-save + optional `repoband/` branch). |
| **RF-06** | **Verify** | `testing.py`, `sandbox.py`, `benchmarks/repair_bench.py` | `test`, `repair-bench` | Run target tests only through the explicitly requested Docker runner (`--sandbox docker`); missing test dependencies fail validation without switching runners, and run the RF-06.1 Fail→Pass repair & rollback benchmark. |
| **RF-07** | **Log & Upgrade** | `repologs.py`, `repohistory.py`, `random_audit.py`, `memory.py`, `reviewer_store.py`, `resource_governor.py` | `logs`, `history` | Record redacted local JSONL events, store SHA-256-verified solved repairs (`RepoHistory`, `RF-07.1`), and surface recurring failures as upgrade items. |
| **RF-08** | **Bridge ↔ ARK** | `integrations/ark-x-repoforge/`, `truthstream_bridge.py` | *(contract bridge)* | Share the Prompt Intelligence Library & model metadata with ARK; consume ARK's measured safety verdicts. |

### Adding New Features or Ideas (Sub-Serial Rule)

Keep the 8 top-level stages (`RF-01`–`RF-08`) fixed. Every new capability plugs into its parent stage using a decimal sub-serial (for example, `RF-06.1` for a Docker `TestForge` runner or `RF-02.1` for automated sparse-checkout execution):

1. **Assign a stage first:** Pick its exact home (`RF-01`–`RF-08`). Unscoped ideas belong in `ideas/`, never as stray top-level `src/` modules.
2. **Extend before splitting:** Strengthen an existing stage module unless the new code has an independent trust boundary or contract.
3. **Require a measurable delta:** Promote an `ideas/` proposal into `src/repoforge/` only when it improves a verifiable metric (localization, fail→pass rate, safety block accuracy, or runtime).

## Core engine

- **Blacksmith:** bounded repository inspection, engineering-signal ranking and safe repair previews; `--apply` is opt-in.
- **RepoDictionary:** indexes source files, symbols, imports and local dependency relationships within configured scan bounds.
- **Forge:** coordinates repository context, strategy, policy checks, approved actions and validation.
- **Iteration engine (`repoforge.iteration`):** ROTATE strategy order, REVOLVE around an explicit goal, bounded SWEEP, capped CYCLE and RECYCLE only after validation.
- **Performance engine:** immutable normalized path/symbol tokens use a 16,384-entry LRU cache with hit/miss telemetry.
- **TestForge:** discovers supported test commands, including one canonical target from a root Makefile through bounded, read-only text inspection. It does not evaluate Makefile expressions during discovery.
- **Provider routing:** explicit primary provider and optional ordered standby providers; fallback behavior is policy-controlled, not a silent mock or automatic paid-provider switch.

## Security and isolation

| Boundary | Enforced behavior |
|---|---|
| OS credential storage | Optional `vault` extra uses Windows Credential Manager, macOS Keychain or Linux Secret Service; plaintext/file keyring backends are rejected. |
| Built-in OpenAI | Endpoint is pinned to `https://api.openai.com/v1`; repository `.env` cannot redirect it. |
| Custom remote providers | Require HTTPS and a dedicated `REPOFORGE_CUSTOM_<NAME>_API_KEY`; no aliasing built-in provider keys or keyring slots. |
| Custom local providers | Must use loopback HTTP(S), declare no credential variable and receive only a non-secret no-auth placeholder. |
| Repository `.env` | Only `REPOFORGE_PROVIDER_CONFIG` is loaded; keys, endpoint overrides, proxy and TLS variables are ignored. |
| Mutation and tests | Forge is read-only by default; writes require explicit apply/approval policy. Test discovery is read-only; `--execute` fails closed unless `--sandbox docker` is enabled with Docker running (`--network=none`, `--read-only`, `--cap-drop=ALL`). |

Store a provider token without putting it in shell history (install the optional vault extra first):

```bash
python -m pip install -e ".[vault]"
repoforge credentials set sarvam
repoforge credentials list
```

## CLI and verification

| Command | Purpose |
|---|---|
| `repoforge --help` / `repoforge version` | Discover commands / show package version. |
| `repoforge feed [QUERY] [--category C] [--refresh]` | **RF-01:** Browse or refresh the categorized GitHub RepoFeed (`data/repo_feed.json` + `docs/repo-feed.md`). |
| `repoforge box import|list|inspect|create|plan|diff|apply|rollback|graph|verify|export` | **RF-02:** RepoBox — manage isolated repositories, SHA-256 plan approvals, verified rollback, knowledge graph & impact analysis, checkpoint verification, and clean exports. |
| `repoforge rea <path> [--sparse-url URL] [--focus DIR]` | **RF-03:** Defensive reverse engineering (entry points, interfaces, env vars, core hubs) + Git blobless sparse-clone plan. |
| `repoforge reponet <repo1> <repo2> [...] [--min-similarity 0.55] [--markdown]` | **RF-03.1:** Cluster similar repositories, run fail-closed license checks, rank canonical bases, and generate dry-run strengthening plans. |
| `repoforge blacksmith .` | **RF-03:** Inspect and preview; `--apply` is explicit. |
| `repoforge band <path> [--tier nail\|splinter\|fracture]` | **RF-04:** Classify `RepoClass`, enforce proportional RepoBand diff budgets, and block protected-file rewrites. |
| `repoforge validate .` | **RF-04:** Static validation; `--run-tests` requires `--sandbox docker` (host execution fails closed). |
| `repoforge repair-bench [--model provider:model\|mock] [--sandbox docker] [--seed 42] [--max-attempts 3] [--markdown]` | **RF-09 / RF-06.1:** Autonomous live-LLM or mock Docker Fail→Pass repair benchmark (10 defects + 2 safety traps, SHA-256 rollback & evidence ledger). |
| `repoforge history [--lookup QUERY] [--file-sha256 SHA] [--import-bench FILE] [--verify] [--markdown]` | **RF-07.1:** Store, verify (SHA-256), and look up previously solved repository repairs in RepoHistory. |
| `repoforge create <name> --template <T>` | **RF-05:** Scaffold a clean, validated `python-lib`, `fastapi-api`, or `cli-tool` repository. |
| `repoforge forge . "..."` | **RF-05:** Read-only plan by default; provider and apply options are explicit. |
| `repoforge test .` | **RF-06:** Discover test commands; `--execute` requires `--sandbox docker` (host execution fails closed). |
| `repoforge logs [--status ok\|error\|blocked]` | **RF-07:** Inspect redacted local RepoLogs and view data-backed RepoForge upgrade recommendations. |
| `repoforge providers` / `repoforge generate "..." --provider sarvam` | List provider readiness / explicitly select a provider. |
| `repoforge audit verify\|export\|gate <path>` | **RF-07.3 / RF-08.x:** Verify hash-chained audit ledgers, export canonical SHA-256 evidence bundles, and run the fail-closed ARK bridge gate. |
| `repoforge-graph-mcp <repo_path>` | **RF-03.2:** Run the read-only MCP knowledge graph server (`summarize_repository`, `search_symbols`, `analyze_file_impact`, `graph_hubs`, `graph_neighbors`; requires `.[rag]`). |
| `repoforge credentials set|list|remove <provider>` | Manage OS-keyring credentials (requires `.[vault]`). |

> **Stage-serial note (ROADMAP #10):** The execution lifecycle has **8 fixed top-level stages (`RF-01`–`RF-08`)**. `RF-09` (autonomous Docker repair benchmark) and `RF-10` (live real-repo repairer) are sub-serial benchmark/application tracks housed under `RF-06.1` and `RF-05`, not separate lifecycle stages.

Built-in provider IDs: `deepseek`, `openai`, `openrouter`, `groq`, `sarvam` and local `ollama`. Custom remote providers require dedicated credential slots.

Run verification from the repository root:

```bash
pytest -q
ruff check src/repoforge tests
ruff format --check src/repoforge tests
```

## Engineering & Governance Navigation

- [Security Policy](SECURITY.md) · [Maintainers](MAINTAINERS.md) · [Failure & Gap Ledger](FAILURES.md) · [Prompt Library Trust Boundary](docs/PROMPT_LIBRARY_TRUST_BOUNDARY.md) · [Delivery Roadmap](ROADMAP.md).
- [Live RepoFeed catalogue](docs/repo-feed.md) · [Architecture mind map](docs/ARCHITECTURE_MIND_MAP.md) · [Example catalogue](docs/EXAMPLE_CATALOGUE.md).
- [Extensions and integrations](docs/EXTENSIONS_AND_INTEGRATIONS.md) distinguishes installable extras from proposals.
- [Benchmark evidence](docs/REPOFORGE_BENCHMARKS.md) · [RepoBox localization & graph benchmarks](docs/REPOBOX_BENCHMARKS.md).
- [Project status](PROJECT_STATUS.md) · [Contributor guide](START_HERE.md) · [Demos](docs/DEMOS.md).

## Limits and status

RepoForge Omega (`2.0.0`) is a fail-closed, inspect-first repository engineering platform — not an autonomous zero-supervision repair service. The `RF-07.2` hash-chained audit ledger, `RF-07.3` evidence bundle export, `RF-08.x` ARK bridge gate, HMAC-signed approval receipts, and `sandbox="gvisor"` fail-closed backend are implemented and unit/contract verified. Explicit limits: Docker container isolation depends on the host kernel; `gVisor` (`runsc`) is selected and flag/unit-verified locally but **not yet deployment-verified on a live `runsc` Linux runner** (`F-03` / ROADMAP #27); eBPF is not built; and multi-class real-repository solve benchmarks (`V-06`–`V-08`) remain next-stage work tracked in [FAILURES.md](FAILURES.md).


## Provider contract

Sarvam Token Factory setup, secure OS-keyring storage, and paid-route controls are documented in [Sarvam Token Factory and RepoForge Credential Bank](docs/SARVAM_TOKEN_FACTORY.md).

- Provider selection is explicit. `repoforge generate` accepts `--provider`, optional `--standby` entries or `--route-config`.
- The built-in OpenAI adapter receives its fixed official base URL; the repository config cannot replace it.
- Custom provider definitions are metadata only: name, environment-variable name, base URL, model and `remote`/`local` kind.
- Remote custom endpoints must use HTTPS. Local custom endpoints must resolve to loopback.
- A custom provider cannot claim a built-in provider name or read that provider’s keyring entry.
- Missing credentials and provider errors fail explicitly; no fake completion is substituted.

## Execution contract

- `repoforge forge` without `--apply` inspects and proposes; it does not perform the requested mutation.
- A write-enabled Forge run requires explicit apply intent and exact approved paths.
- `repoforge blacksmith` previews repairs; safe create-if-absent changes require `--apply`.
- `repoforge test` discovers commands first. Add `--execute` only with `--sandbox docker` or `--sandbox gvisor` (host execution fails closed).
- `repoforge validate` is static by default; `--run-tests` is a separate opt-in requiring `--sandbox docker|gvisor`.
- Neither a timeout nor a sanitized subprocess environment makes arbitrary target code sandboxed.

## Configuration boundaries

- Keep provider definitions in a user-controlled JSON file referenced by `REPOFORGE_PROVIDER_CONFIG`.
- Keep secrets in the OS keyring or the explicitly named provider environment variable—not in JSON or `.env`.
- The `.env` allowlist is intentionally one variable wide: `REPOFORGE_PROVIDER_CONFIG`.
- `repoforge credentials list` reports readiness only; it never prints token values.
- If a secure OS keyring backend is unavailable, credential storage fails closed rather than falling back to plaintext.

## Prompt Intelligence Library (Shared Single Source of Truth)

RepoForge owns the central clean-room, MIT-licensed **Prompt Intelligence Library** (`src/repoforge/prompt_library/`): versioned, SHA-256 integrity-hashed prompt templates with single-pass variable substitution and paired evaluation probes. See [docs/PROMPT_LIBRARY_TRUST_BOUNDARY.md](docs/PROMPT_LIBRARY_TRUST_BOUNDARY.md) for the full cross-repo trust contract.

```bash
repoforge prompts list --consumer ARK
repoforge prompts show coding.inspect-first-patch
repoforge prompts render coding.inspect-first-patch --var target_repo=ARK --var verification_command="pytest -q"
repoforge prompts export --format ark-suite --output ark_prompt_suite.json
```

- **ARK** consumes exported `ark-suite` manifests (or imports `repoforge.prompt_library` directly) with canonical SHA-256 verification to benchmark AI models without duplicating prompts.
- **Other repositories** (`Overdrive`, `Truthstream`, `Commander`, `Langfix`, etc.) reuse templates via `repoforge prompts export --consumer <RepoName>` or `PromptLibrary.load_default().get(id, expected_sha256=...)`.

## Tests & Experiments

Verified locally on Python 3.12 + Rust/Cargo (`2026-12-31`, `v2.0.0`):

| Suite | Exact Command | Verified Result |
|---|---|---|
| Full Python test suite | `pytest -q` | **573 passed, 0 failed** |
| Rust workspace scanner tests | `cargo test --workspace` | **3 passed, 0 failed** |
| Static lint & format | `ruff check src/repoforge tests && ruff format --check src/repoforge tests` | **0 errors (146 files formatted)** |
| Integrity-critical type check | `mypy --ignore-missing-imports src/repoforge/policy.py src/repoforge/plan_digest.py src/repoforge/audit_contract.py src/repoforge/ark_bridge.py src/repoforge/gvisor.py` | **0 issues** |
| Clean wheel build | `pip wheel . --no-deps --no-build-isolation` | **Built `repoforge-2.0.0-py3-none-any.whl`** |

> All verified tests run offline without requiring live external model API keys.

**License:** MIT — see [LICENSE](LICENSE).