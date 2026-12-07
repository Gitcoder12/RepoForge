# RepoForge — Start Here

RepoForge is a repository-analysis and engineering-assistance platform. Its purpose is to help inspect, understand, test and improve software repositories while keeping changes reviewable and controlled. It is not an unrestricted autonomous code agent.

## Navigation

This is the canonical navigation page. Browse by **module and responsibility**, not by alphabetical file inventory. Links below point to the existing package areas and representative entry points. Add a new navigation page only when a genuinely separate product surface requires it.

| Section | Responsibility | Existing implementation |
|---|---|---|
| **CLI & Workflows** | User commands and workflow entry points | `src/repoforge/cli.py`, `src/repoforge/__main__.py` |
| **Repository Intelligence** | Repository dictionary, structural understanding and analysis | `src/repoforge/dictionary.py`, `src/repoforge/base.py` |
| **Engineering & Mutation** | Planning, orchestration, controlled writes and validation | `src/repoforge/forge.py`, `src/repoforge/orchestrator.py`, `src/repoforge/action_runner.py`, `src/repoforge/validator.py`, `src/repoforge/git_manager.py` |
| **Quality & Maintenance** | Repository hygiene, discipline, upgrades and health signals | `src/repoforge/blacksmith.py`, `src/repoforge/discipline.py`, `src/repoforge/upgrades.py` |
| **Models** | Model catalogue, discovery, task routing, provider adapters and failover | `src/repoforge/models.py`, `src/repoforge/model_discovery.py`, `src/repoforge/model_routing.py`, `src/repoforge/model_lab.py`, `src/repoforge/providers/` |
| **Security & Governance** | Warden, Crucible, policy, security checks and safe-RSI boundaries | `src/repoforge/security/`, `src/repoforge/policy.py`, `src/repoforge/safe_rsi.py` |
| **Testing & Verification** | Test execution adapters, test policy and regression coverage | `src/repoforge/testing.py`, `tests/` |
| **Memory & Knowledge** | Project memory, RAG and favorites | `src/repoforge/memory.py`, `src/repoforge/rag/`, `src/repoforge/favorites.py` |
| **Resources & Observability** | Resource governance, reporting, logs and streams | `src/repoforge/resources.py`, `src/repoforge/resource_governor.py`, `src/repoforge/logger.py`, `src/repoforge/stream.py` |
| **Singularity & Recursive Engineering** | Study of accelerating software-engineering capability, bounded self-improvement and human control | Research scope below; not a claim of autonomous self-improvement |
| **Experiments & Operations** | Integration scripts, example configs, status and operational guidance | `scripts/integration/`, `configs/`, `docs/`, `playground/` |

## First five minutes

1. Read [README.md](README.md) for current scope, commands and limitations.
2. Install with `python -m pip install -e ".[dev]"`.
3. Run `repoforge --help` and `pytest -q`.
4. Read [PROJECT_STATUS.md](PROJECT_STATUS.md) for the current engineering status and known risks.
5. Read [MODEL_AUDIT_ROUTER.md](MODEL_AUDIT_ROUTER.md) and the model lab guidance before sending model API requests.

## Canonical package and legacy paths

New installable product code belongs in `src/repoforge/`. The package currently groups capabilities by modules rather than requiring one Python file per feature.

Older root-level Python modules and parallel `src/agents`, `src/core`, `src/providers`, and `src/utils` trees remain in the repository. Treat `src/repoforge/` as canonical for new development. Do not delete or move older paths until imports, tests, scripts and external usage have been audited.

## Models section

Model discovery, model evaluation, routing and provider integration are separate responsibilities:

- **Catalogue/discovery:** identify available model candidates and retain their source metadata.
- **Evaluation:** test capabilities, quality and reliability under recorded conditions.
- **Routing:** choose by task fit, quality, reliability and latency; report cost separately rather than making it the primary quality signal.
- **Providers/failover:** handle provider-specific request contracts and explicit fallback behavior.

Newly discovered models are candidates, not automatically trusted or enabled. Preserve approval and block state. Never infer that a model is safe, best, or production-ready from catalogue presence alone.

## Singularity & Recursive Engineering — research scope

RepoForge should help measure how far software engineering can be automated, including the possibility of recursive improvement loops. Treat technological singularity as an uncertain scenario, not an inevitable milestone or a marketing claim.

Track evidence across these dimensions:

1. **Engineering capability:** repository comprehension, issue resolution, architecture changes, test quality, debugging and cross-language coverage.
2. **Improvement loops:** whether a system can improve its own tools, tests, prompts or workflows, and whether those improvements survive independent evaluation.
3. **Reliability under scale:** regression rates, escaped defects, rollback success, reproducibility and performance across diverse repositories.
4. **Autonomy boundaries:** which steps are inspect-only, proposal-only, approval-gated or executable; track where human review remains essential.
5. **Resource constraints:** compute, context limits, tool availability, latency, rate limits and recovery from model/provider exhaustion.
6. **Security and control:** prompt injection, malicious repositories, supply-chain risks, secret exposure, privilege boundaries and containment.
7. **Human and ecosystem impact:** maintainability, skill augmentation, concentration of engineering power and distribution of productivity gains.

Every claim needs a reproducible task, exact repository/commit, model/provider/version, configuration, baseline, retained output and independent review. Separate a successful demo from a general capability. Track failed attempts and regressions alongside improvements.

**Non-negotiable boundary:** RepoForge must not recursively modify, approve, test or deploy itself without explicit controls. Plan-only inspection is the default. Writes must remain path-scoped, policy-checked, approval-gated and reviewable. TestForge is not an OS sandbox; do not execute untrusted repository code under the assumption that it is isolated.

ARK's complementary research role is evaluating agent behavior, oversight and safety as capabilities rise. See [ARK's Singularity Observatory research scope](https://github.com/Gitcoder12/ARK/blob/main/START_HERE.md#singularity-observatory--research-scope).

## Safe development path

1. Make one focused change on one short-lived branch.
2. Add a regression test before implementation.
3. Run focused tests, then `ruff check src/repoforge tests`, `ruff format --check src/repoforge tests`, and `pytest -q`.
4. Keep repository-controlled test execution opt-in; TestForge is not an OS sandbox.
5. Open one reviewable PR. Do not stack unrelated features.

## Branch naming and cleanup

- `main` — stable integration baseline.
- `feat/<short-name>` — one feature per PR.
- `fix/<short-name>` — one bug fix per PR.
- `docs/<short-name>` — documentation-only work.
- Keep a branch while an open PR depends on it.
- After merge, verify the merge commit and main CI before deleting its source branch.
- Before deleting an orphan branch, compare it with `main` and preserve unique work.
- Avoid long-lived integration branches, branch-per-file changes and duplicate navigation documents.

## Current boundaries

Model Lab is a provider smoke-evaluation tool, not an autonomous-agent safety benchmark. TestForge execution is not OS-sandboxed. Blacksmith repairs remain bounded; no scan or score is a security certification. Repository-wide success, production readiness and recursive self-improvement must be demonstrated with reproducible evidence, not inferred from feature names or roadmap entries.
