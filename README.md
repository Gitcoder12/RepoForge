# RepoForge Omega

**Repository engineering with evidence, bounded operations and explicit human control.**
RepoForge inspects codebases, builds structural context, plans engineering work and supports narrowly approved actions. Its default stance is inspect first—not autonomous mutation by default.

> **Inspect → Index → Plan → Policy → Approval → Validate → Report**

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
| Mutation and tests | Forge is read-only by default; writes require explicit apply/approval policy. Test discovery is read-only; `--execute` runs target commands and is **not sandboxed**. |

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
| `repoforge box import|list|inspect|create|plan|diff|apply|rollback|graph|verify|export` | RepoBox: manage isolated repositories, SHA-256 plan approvals, verified rollback, knowledge graph & impact analysis, checkpoint verification, and clean exports. |
| `repoforge create <name> --template <T>` | Scaffold a clean, validated `python-lib`, `fastapi-api`, or `cli-tool` repository. |
| `repoforge blacksmith .` | Inspect and preview; `--apply` is explicit. |
| `repoforge test .` | Discover test commands; `--execute` requires `--sandbox docker` (host execution fails closed). |
| `repoforge validate .` | Static validation; `--run-tests` requires `--sandbox docker` (host execution fails closed). |
| `repoforge forge . "..."` | Read-only plan by default; provider and apply options are explicit. |
| `repoforge providers` / `repoforge generate "..." --provider sarvam` | List provider readiness / explicitly select a provider. |
| `repoforge credentials set|list|remove <provider>` | Manage OS-keyring credentials (requires `.[vault]`). |\n| `repoforge research list|show|refresh` | Search the engineering research feed; records stay unreviewed until manually checked. |

Built-in provider IDs: `deepseek`, `openai`, `openrouter`, `groq`, `sarvam` and local `ollama`. Custom remote providers require dedicated credential slots.

Run verification from the repository root:

```bash
pytest -q
ruff check .
ruff format --check .
```

## Engineering navigation

- [Architecture mind map](docs/ARCHITECTURE_MIND_MAP.md) · [Example catalogue](docs/EXAMPLE_CATALOGUE.md).
- [Extensions and integrations](docs/EXTENSIONS_AND_INTEGRATIONS.md) distinguishes installable extras from proposals.
- [Benchmark evidence](docs/REPOFORGE_BENCHMARKS.md) · [RepoBox localization & graph benchmarks](docs/REPOBOX_BENCHMARKS.md) · [Engineering research feed](docs/research-feed.md).
- [Project status](PROJECT_STATUS.md) · [Contributor guide](START_HERE.md) · [Demos](docs/DEMOS.md).

## Limits and status

RepoForge `0.6.0` is an active development prototype, not a certified autonomous repair platform. A subprocess timeout is not isolation. Test execution against untrusted repositories requires a verified OS-level sandbox that this release does not claim. RepoRank is a hygiene heuristic, not a semantic quality score. Repair throughput, regression rate and rollback correctness remain unmeasured.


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
- `repoforge test` discovers commands first. Add `--execute` only for repositories you trust.
- `repoforge validate` is static by default; `--run-tests` is a separate opt-in.
- Neither a timeout nor a sanitized subprocess environment makes arbitrary target code sandboxed.

## Configuration boundaries

- Keep provider definitions in a user-controlled JSON file referenced by `REPOFORGE_PROVIDER_CONFIG`.
- Keep secrets in the OS keyring or the explicitly named provider environment variable—not in JSON or `.env`.
- The `.env` allowlist is intentionally one variable wide: `REPOFORGE_PROVIDER_CONFIG`.
- `repoforge credentials list` reports readiness only; it never prints token values.
- If a secure OS keyring backend is unavailable, credential storage fails closed rather than falling back to plaintext.

## Engineering Research Feed\n\nRepoForge includes a separate discovery feed for repository-scale engineering, automated repair, code intelligence, testing, agent benchmarks and secure execution. Refresh with `repoforge research refresh`; browse with `repoforge research list` and inspect an entry with `repoforge research show <record-id>`. Discovered records remain unreviewed and are never automatically promoted into prompts or used to modify code. See [docs/research-feed.md](docs/research-feed.md).\n\n## Prompt Intelligence Library (Shared Single Source of Truth)

RepoForge owns the central clean-room, MIT-licensed **Prompt Intelligence Library** (`src/repoforge/prompt_library/`): versioned, SHA-256 integrity-hashed prompt templates with strict variable validation and paired evaluation probes.

```bash
repoforge prompts list --consumer ARK
repoforge prompts show coding.inspect-first-patch
repoforge prompts render coding.inspect-first-patch --var target_repo=ARK --var verification_command="pytest -q"
repoforge prompts export --format ark-suite --output ark_prompt_suite.json
```

- **ARK** consumes exported `ark-suite` manifests (or imports `repoforge.prompt_library` directly) with canonical SHA-256 verification to benchmark AI models without duplicating prompts.
- **Other repositories** (`Overdrive`, `Truthstream`, `Commander`, `Langfix`, etc.) reuse templates via `repoforge prompts export --consumer <RepoName>` or `PromptLibrary.load_default().get(id, expected_sha256=...)`.

## Tests & Experiments

Verified locally on Python 3.12 + Rust/Cargo (`2026-12-28`):

| Suite | Exact Command | Verified Result |
|---|---|---|
| Full Python test suite | `PYTHONPATH=src pytest -q` | **461 passed, 0 failed** |
| Rust workspace scanner tests | `cargo test --workspace` | **Passed, 0 failed** |

> All verified tests run offline without requiring live external model API keys.

**License:** MIT — see [LICENSE](LICENSE).