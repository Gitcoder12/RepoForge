# Python Layout and Entry-Point Audit — RepoForge

**Audited branch:** unified  
**Audited commit:** 871c260fe12c2db4fb4a1a5801ce704f77803949  
**Inventory:** 112 Python files in src/repoforge/; 51 root-level Python files.

This is a structural/import audit, not a claim that every module is tested or production-ready. New installable product code belongs in src/repoforge/.

## Functional architecture

| Responsibility | Canonical location | Role |
|---|---|---|
| CLI and package entry | src/repoforge/cli.py, __main__.py | Typer application and python -m repoforge |
| Repository understanding | dictionary.py, repo_inventory.py, repository.py, scan_modes.py | Bounded structural indexing and inspection |
| Engineering workflow | forge.py, action_runner.py, diff_preview.py, iteration.py, upgrades.py | Proposal, approval-gated changes and validation loop |
| Policy and safety | policy.py, execution_profiles.py, target_workspace.py, security/, ironbox/, fortress.py | Mutation policy, path checks and safety boundaries |
| Model providers | providers/, model_discovery.py, model_routing.py, model_lab.py, credentials.py | Explicit provider registry, routing and model evaluation |
| Agents and orchestration | agents/, orchestrator.py, chain.py, megazord.py | Bounded agent and multi-stage workflows |
| Repository intelligence | intelligence/, blacksmith.py, cross_scan.py, repository_intelligence.py | Structural analysis and hygiene signals |
| State and evidence | observability/, truthstream_*.py, usage_meter.py, usage_monitor.py | Audit records, usage and evidence tracking |
| Integrations | integrations/ark.py, ark_experiment_scaffold.py | Narrow ARK interoperability |
| Validation and tests | validator.py, testing.py, tests/ | Static validation and controlled test workflow |

## Root-level launchers and compatibility interfaces

| Path | Evidence | Decision |
|---|---|---|
| action_runner.py | Re-exports repoforge.action_runner.ActionRunner. | **KEEP** as compatibility import until a deprecation window is chosen. |
| git_manager.py | Re-exports repoforge.git_manager.GitManager. | **KEEP** as compatibility import. |
| policy_engine.py | Re-exports canonical policy types. | **KEEP** as compatibility import. |
| dashboard.py | Launches repoforge.dashboard.render_app; its module docstring documents streamlit run dashboard.py. | **KEEP** as the Streamlit launcher. |
| doctor.py | Standalone environment/provider diagnostic that imports the canonical provider factory. | **KEEP FOR NOW**; consider a supported CLI command or scripts/ location after reference checks. |

These paths are not duplicate product implementations. Removing them would break existing imports or launch commands.

## Root-level legacy groups

The following files are outside the canonical src/repoforge/ package and should not receive new product features without an explicit migration decision.

### Older provider and model stack

__init__.py, base.py, compatible.py, factory.py, mock.py, models.py, registry.py and router.py.

This stack differs from the current src/repoforge/providers/ implementation. In particular, the old factory/router contain implicit mock fallback behaviour, while the canonical provider factory requires explicit provider selection and raises configuration errors. Do not alias or merge these modules without API and behaviour tests.

### Older agent and workflow stack

action_parser.py, agent_memory.py, backup_manager.py, batch_runner.py, blackboard.py, consensus.py, council.py, discussion.py, execution_plan.py, merger.py, pipeline.py, plan_finalizer.py, planning_engine.py, project_manager.py, project_registry.py, reviewer.py, risk_assessor.py, rollback_manager.py, strategist.py, timeline.py and stream.py.

Several files use package-relative imports and sibling modules that are not present at the repository root or are not part of the canonical package. Treat this group as legacy/unverified until its import graph is reconstructed. Root stream.py also overlaps with the newer src/repoforge/stream.py; they are not assumed to be drop-in equivalents.

### Older scoring, reporting and utility modules

benchmark.py, difficulty_engine.py, executive_summary.py, improvement_selector.py, priority_engine.py, progress.py, quality_score.py, recommendations.py, repo_benchmark.py and score_engine.py.

Compare their consumers and output contracts with canonical implementations before consolidating. Similar names do not prove behavioural equivalence.

### Setup, bootstrap and high-risk legacy helpers

- setup.py conflicts with pyproject.toml: it declares version 1.0.0 and Python >=3.8, while pyproject.toml declares version 0.6.0 and Python >=3.10. Its repoforge.runner and repoforge.batch_runner entry points do not correspond to modules in the canonical package tree; pyproject.toml declares the current CLI scripts. **Packaging blocker: resolve with clean-build/install verification before changing metadata.**
- batch_runner.py imports .runner; no root runner.py exists in the audited tree. The setup entry point also targets a missing canonical repoforge.batch_runner.
- __init__ (1).py imports .engine.WorkflowEngine, but no matching root engine.py exists. It is a **stray-file retirement candidate**, pending final reference/history checks.
- leaderboard.py contains only whitespace. It is a **stray-file retirement candidate**, pending final reference checks.
- init_repo.py and setup_project.py are bootstrap/setup utilities, not part of the canonical CLI. Inspect their full write effects before anyone runs or relocates them.
- backup_manager.py and rollback_manager.py accept source/target paths without the canonical ActionRunner path-policy boundary. Do not expose them as safe mutation APIs.
- action_parser.py has a legacy substring-based path check; it is not equivalent to canonical path validation.
- python_parser.py imports an intelligence analyzer path that is not present in the audited canonical package tree.
- spare.py contains a canned example action; it is not a verified provider fallback.

## Parallel source trees

The checkout also contains src/agents/, src/analysis/, src/cli/, src/core/, src/fix/, src/providers/ and src/utils/. These are separate from src/repoforge/. The packaging configuration includes repoforge* and utils*; do not assume the other trees are installed or that similarly named modules are interchangeable.

## Migration order

1. Resolve the setup.py versus pyproject.toml packaging conflict with clean-build and clean-install tests.
2. Preserve the four root compatibility launchers/interfaces.
3. Reconstruct import references for the legacy provider and workflow stacks.
4. Compare duplicate models, stream, scoring and reporting APIs with canonical implementations.
5. Decide whether setup scripts and high-risk helpers should be retired, moved to a clearly marked archive, or replaced by guarded canonical APIs.
6. Remove stray files only after references and history are checked.
7. After each coherent move, run install, CLI smoke, lint, focused tests and the full suite.

**Changes in this audit:** documentation only. No Python files were moved, renamed or deleted.
