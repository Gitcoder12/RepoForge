# Legacy and Compatibility Inventory — RepoForge

**Branch:** `unified`  
**Canonical package:** `src/repoforge/`

New installable product code belongs in the canonical package. The repository still contains root-level Python modules and parallel source trees. Their current import, packaging, workflow, and external-use status must be established before any move or deletion.

## Root-level Python candidates

The current root inventory includes:

`__init__.py`, `__init__ (1).py`, `action_parser.py`, `action_runner.py`, `agent_memory.py`, `backup_manager.py`, `base.py`, `batch_runner.py`, `benchmark.py`, `blackboard.py`, `build_plugin_manager.py`, `compatible.py`, `consensus.py`, `council.py`, `difficulty_engine.py`, `discussion.py`, `doctor.py`, `execution_plan.py`, `executive_summary.py`, `factory.py`, `git_manager.py`, `improvement_selector.py`, `init_repo.py`, `leaderboard.py`, `merger.py`, `mock.py`, `models.py`, `pipeline.py`, `plan_finalizer.py`, `planning_engine.py`, `plugin_manager.py`, `policy_engine.py`, `priority_engine.py`, `progress.py`, `project_manager.py`, `project_registry.py`, `python_parser.py`, `quality_score.py`, `recommendations.py`, `registry.py`, `repo_benchmark.py`, `reviewer.py`, `risk_assessor.py`, `rollback_manager.py`, `router.py`, `score_engine.py`, `setup.py`, `setup_project.py`, `spare.py`, `strategist.py`, `stream.py`, `timeline.py`, and `use.py`.

This is a path inventory, not a claim that every file is obsolete. Some may be historical implementations, scripts, compatibility modules, or duplicate implementations. Their status is unresolved until the migration audit is complete.

## Parallel source trees

The checkout also contains older or parallel trees including:

- `src/agents/`
- `src/analysis/`
- `src/cli/`
- `src/core/`
- `src/fix/`
- `src/providers/`
- `src/utils/`

The canonical installable package is `src/repoforge/`. Do not assume that similarly named modules in parallel trees are equivalent to canonical modules.

## Known caution areas

- Root-level backup/rollback helpers and `src/fix/patch_engine.py` require a separate safety and reference audit before they are exposed as supported workflows.
- `setup.py` must not silently compete with the package metadata in `pyproject.toml`.
- Duplicate or case-only filenames must be checked on case-insensitive filesystems before renaming.
- Generated metadata and archived copies must not become a second source of truth.

## Migration policy

See [MIGRATION.md](MIGRATION.md) for the staged migration plan. No path listed here is approved for deletion by this document. Preserve compatibility where users or scripts may rely on an import path, and remove a path only after references, tests, packaging, and documentation have been checked.


## README filename collision

The older lowercase root `readme.md` conflicted with `README.md` on case-insensitive filesystems and contained outdated claims. Its full content is preserved at `README_LEGACY_2026-12-06.md` with an explicit historical/non-authoritative warning. `README.md` remains the sole canonical project README.


## Consolidated root documentation

The canonical copies of planning, project-history, architecture, and archived README documents live under `docs/`. Former root paths that were duplicates are retained as short compatibility links. Use `FILE_INDEX.md` to navigate to the canonical documents.


## Functional Python layout audit

See [Python Layout and Entry-Point Audit](architecture/PYTHON_LAYOUT.md) for current root-module classifications, canonical package responsibilities, known conflicts and evidence-backed migration order.
