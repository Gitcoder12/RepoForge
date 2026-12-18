# RepoForge File Catalogue — tracked source snapshot

**Snapshot commit:** `6935d493a9da1e26a8c63aa2430255812232d963`  
**Tracked files:** 257 (Git tree was complete; not truncated).  
**Purpose:** map actual repository paths and distinguish the installable package from legacy source.

## Canonical installable package

All new product code belongs under `src/repoforge/`.

| Path | Responsibility |
|---|---|
| `src/repoforge/cli.py`, `__main__.py` | CLI entry points |
| `src/repoforge/dictionary.py` | repository structural inventory |
| `src/repoforge/blacksmith.py` | repository hygiene inspection |
| `src/repoforge/forge.py`, `action_runner.py` | proposal and guarded action execution |
| `src/repoforge/policy.py`, `security/` | policy and security gates |
| `src/repoforge/providers/` | model provider interfaces and failover |
| `src/repoforge/model_routing.py`, `model_lab.py` | model routing and provider evaluation |
| `src/repoforge/swap.py` | model/operation swap handling |
| `src/repoforge/testing.py` | test discovery and controlled invocation |
| `src/repoforge/megazord.py` | cross-project composition |
| `src/repoforge/truthstream_*.py` | evidence bridge/client |
| `src/repoforge/resource_governor.py` | resource governance |
| `src/repoforge/validator.py` | validation |
| `src/repoforge/rag/` | retrieval integration |

## Other tracked areas

- `tests/` — package, policy, provider, dictionary, validation and regression tests.
- `tests/hyper_stress_lab/` — massive-repository and swap-engine stress tests.
- `docs/` — architecture, maintainer status, safety, integrations and reports.
- `docs/LANGFIX_INTEGRATION.md` — LangFix adapter and guarded repair contract.
- `schemas/repokit-v1.schema.json` — shared kit manifest contract.
- `configs/`, `data/` — non-secret examples and metadata.
- `scripts/` — maintenance, stress and provider integration scripts.
- `rust/` — Rust scanner workspace.
- `.github/workflows/` — CI, benchmark, model radar and beginner smoke workflows.

## Legacy and parallel source (not canonical package)

The snapshot also contains root-level modules (for example `action_runner.py`,
`pipeline.py`, `router.py`) and parallel trees such as `src/agents/`,
`src/core/`, `src/providers/`, `src/fix/` and `src/utils/`.

These are retained until imports, scripts, tests and external usage are audited.
Do not treat them as equivalent to `src/repoforge/`, and do not delete or move
them based on directory names alone.

## Safety boundaries

- TestForge execution runs repository-controlled code; it is not an OS sandbox.
- LangFix emits reviewable proposals and must not write files directly.
- Mutation, command execution, provider network use and kit import require explicit policy checks.
- This catalogue maps files; it does not certify code correctness or security.

## Refresh

Rebuild from the Git tree at the target commit, preserve the exact commit SHA and
tracked-file count, and review canonical-versus-legacy classification.
