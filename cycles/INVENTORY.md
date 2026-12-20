# RepoForge full tracked-file inventory

- Branch: `cycle`
- Inventory source: GitHub recursive Git tree for `cycle`
- Tracked files enumerated: **284**
- Tree truncated: **no**
- C1 scope: core CLI wiring and iteration primitive exposure.
- Every existing file is assigned TOUCHED, VERIFIED, or DEFER with a cycle/reason. New C1 files are included.

| File | Module | Wired to entrypoint? | Has test? | Cycle | Action |
|---|---|---|---|---|---|
| `.githooks/pre-commit` | .githooks | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `.github/workflows/ark-cross-platform.yml` | CI | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `.github/workflows/ci.yml` | CI | N/A | N/A | C1 core | TOUCHED |
| `.github/workflows/model-radar.yml` | CI | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `.github/workflows/nightly-reliability.yml` | CI | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `.github/workflows/real-repo-readonly-matrix.yml` | CI | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `.github/workflows/rust.yml` | CI | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `.gitignore` | .gitignore | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `AI_WORKLOG.md` | AI_WORKLOG.md | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `Agents.MD` | Agents.MD | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `Cargo.toml` | Cargo.toml | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `LICENSE` | LICENSE | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `MODEL_AUDIT_ROUTER.md` | MODEL_AUDIT_ROUTER.md | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `PROJECT_STATUS.md` | PROJECT_STATUS.md | N/A | N/A | C1 core | TOUCHED |
| `README.md` | README.md | N/A | N/A | C1 core | TOUCHED |
| `START_HERE.md` | START_HERE.md | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `Skills.MD` | Skills.MD | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `__init__.py` | __init__.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `action_parser.py` | action_parser.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `action_runner.py` | action_runner.py | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `agent_memory.py` | agent_memory.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `backup_manager.py` | backup_manager.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `base.py` | base.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `batch_runner.py` | batch_runner.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `benchmark.py` | benchmark.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `blackboard.py` | blackboard.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `build_plugin_manager.py` | build_plugin_manager.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `compatible.py` | compatible.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `configs/model_failover.json` | configs | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `consensus.py` | consensus.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `council.py` | council.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `data/discovered_models.json` | data | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `difficulty_engine.py` | difficulty_engine.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `discussion.py` | discussion.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/ARCHITECTURE_MIND_MAP.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/ARK_REPOFORGE_CROSS_PLATFORM_TEST.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/BLACKSMITH_MEGazords.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/CUSTOM_PROVIDERS.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/DEMOS.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/DEVELOPMENT_LOG.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/DISCIPLINE.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/ENGINEERING_CONSTITUTION.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/EXAMPLE_CATALOGUE.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/EXTENSIONS_AND_INTEGRATIONS.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/FAVORITES.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/FORGE_WORKFLOW.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/INTERVIEW_DEMO.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/LASER_ENGINE.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/MAINTAINER_STATUS_2026-11-22.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/MODEL_LAB.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/MODEL_ROUTING.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/OUTPUT_STYLE.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/PORTFOLIO_BENCHMARKS.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/RAG_FASTMCP.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/README_REFERENCE_2026-12-14.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/REPOFORGE_BENCHMARKS.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/REPOSITORY_ORGANIZATION.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/RESOURCES_INTELLIGENCE_HUB.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/REVIEWER_REQUEST_PERSISTENCE.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/REVIEWER_REQUEST_WORKFLOW.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/RUNTIME_RESOURCE_GOVERNOR.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/SAFETY_ALIGNMENT_CHARTER.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/SARVAM_TOKEN_FACTORY.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/TOWER_FOUNDATION.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/TRUTHSTREAM_INTEGRATION.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/UNIVERSAL_REPOSITORY_MODEL_BOX.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/audit.py` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/docs.py` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/engineering-constitution.json` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/guides/SYSTEM_HEALTH.md` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/markdown_report.py` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/readme.py` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `docs/reporter.py` | docs | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `doctor.py` | doctor.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `env.example` | env.example | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `execution_plan.py` | execution_plan.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `executive_summary.py` | executive_summary.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `factory.py` | factory.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `features` | features | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `git_manager.py` | git_manager.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `ideas/.gitkeep` | ideas | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `improvement_selector.py` | improvement_selector.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `init_repo.py` | init_repo.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `integrations/ark-x-repoforge/README.md` | integrations | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `integrations/ark-x-repoforge/repair-manifest.schema.json` | integrations | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `leaderboard.py` | leaderboard.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `merger.py` | merger.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `mock.py` | mock.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `models.py` | models.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `pipeline.py` | pipeline.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `plan_finalizer.py` | plan_finalizer.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `planning_engine.py` | planning_engine.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `playground/.gitkeep` | playground | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `plugin_manager.py` | plugin_manager.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `policy_engine.py` | policy_engine.py | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `priority_engine.py` | priority_engine.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `progress.py` | progress.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `project_manager.py` | project_manager.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `project_registry.py` | project_registry.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `pyproject.toml` | pyproject.toml | Y | UNKNOWN | C1 core | TOUCHED |
| `python_parser.py` | python_parser.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `quality_score.py` | quality_score.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `recommendations.py` | recommendations.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `registry.py` | registry.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `repo_benchmark.py` | repo_benchmark.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `requirements.txt` | requirements.txt | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `reviewer.py` | reviewer.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `risk_assessor.py` | risk_assessor.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `rollback_manager.py` | rollback_manager.py | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `router.py` | router.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `rust/README.md` | rust | N/A | N/A | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `rust/crates/forge-scanner/Cargo.toml` | rust | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `rust/crates/forge-scanner/src/lib.rs` | rust | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `score_engine.py` | score_engine.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `scripts/auto_organize.py` | scripts | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `scripts/cross_platform_ark_repoforge_smoke.py` | scripts | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `scripts/integration/deepseek_openai_smoke.py` | scripts | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `scripts/integration/ollama_smoke.py` | scripts | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `scripts/integration/openai_smoke.py` | scripts | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `scripts/integration/openrouter_env_smoke.py` | scripts | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `scripts/integration/openrouter_smoke.py` | scripts | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `scripts/integration/orchestrator_mock_demo.py` | scripts | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `scripts/integration/patch_engine_demo.py` | scripts | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `setup_project.py` | setup_project.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `spare.py` | spare.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/agents/architect_agent.py` | src/agents | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/agents/base_agent.py` | src/agents | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/agents/ci_cd_agent.py` | src/agents | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/agents/dependency_agent.py` | src/agents | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/agents/documentation_agent.py` | src/agents | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/agents/linting_agent.py` | src/agents | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/agents/performance_agent.py` | src/agents | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/agents/review_agent.py` | src/agents | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/agents/security_agent.py` | src/agents | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `src/agents/testing_agent.py` | src/agents | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `src/analysis/analyzer.py` | src/analysis | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/analysis/dependency_graph.py` | src/analysis | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/analysis/intelligence_engine.py` | src/analysis | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/analysis/issue_detector.py` | src/analysis | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/analysis/repository_health.py` | src/analysis | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/analysis/repository_map.py` | src/analysis | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/analysis/scan.py` | src/analysis | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/analysis/scanner.py` | src/analysis | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/cli/__main__.py` | src/cli | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/cli/chat.py` | src/cli | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/cli/cli.py` | src/cli | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/cli/display.py` | src/cli | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/core/agent_orchestrator.py` | src/core | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/core/coordinator.py` | src/core | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/core/engine.py` | src/core | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/core/executor.py` | src/core | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/core/forge.py` | src/core | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/core/forge_engine.py` | src/core | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/core/orchestrator.py` | src/core | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/core/planner.py` | src/core | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/core/runner.py` | src/core | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/core/workflow_engine.py` | src/core | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/fix/fix_files.py` | src/fix | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/fix/fix_generator.py` | src/fix | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/fix/fix_modules.py` | src/fix | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/fix/fix_routing.py` | src/fix | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/fix/patch_engine.py` | src/fix | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/fix/refiner.py` | src/fix | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/providers/anthropic.py` | src/providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/providers/deepseek.py` | src/providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/providers/ollama.py` | src/providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/providers/openai.py` | src/providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/providers/openrouter.py` | src/providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/providers/providers.py` | src/providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/repoforge/__init__.py` | repoforge/__init__.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/__main__.py` | repoforge/__main__.py | Y | UNKNOWN | C1 core | TOUCHED |
| `src/repoforge/action_runner.py` | repoforge/action_runner.py | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `src/repoforge/base.py` | repoforge/base.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/blacksmith.py` | repoforge/blacksmith.py | Y (verified import/CLI path) | Y (tests/test_blacksmith_megazord.py) | C1 core | TOUCHED |
| `src/repoforge/cli.py` | repoforge/cli.py | Y | Y (tests/test_package.py) | C1 core | TOUCHED |
| `src/repoforge/credentials.py` | repoforge/credentials.py | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/repoforge/cycle_cli.py` | repoforge/cycle_cli.py | UNKNOWN | Y (tests/test_cycle_cli.py) | C1 core | TOUCHED |
| `src/repoforge/dictionary.py` | repoforge/dictionary.py | Y (verified import/CLI path) | Y (tests/test_dictionary.py) | C1 core | TOUCHED |
| `src/repoforge/discipline.py` | repoforge/discipline.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/favorites.py` | repoforge/favorites.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/forge.py` | repoforge/forge.py | Y (verified import/CLI path) | Y (tests/test_forge.py) | C1 core | TOUCHED |
| `src/repoforge/git_manager.py` | repoforge/git_manager.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/iteration.py` | repoforge/iteration.py | Y (verified import/CLI path) | Y (tests/test_iteration.py) | C1 core | TOUCHED |
| `src/repoforge/laser.py` | repoforge/laser.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/logger.py` | repoforge/logger.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/megazord.py` | repoforge/megazord.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/memory.py` | repoforge/memory.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/model_discovery.py` | repoforge/model_discovery.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/model_lab.py` | repoforge/model_lab.py | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/repoforge/model_routing.py` | repoforge/model_routing.py | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/repoforge/models.py` | repoforge/models.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/orchestrator.py` | repoforge/orchestrator.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/performance.py` | repoforge/performance.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/policy.py` | repoforge/policy.py | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `src/repoforge/providers/__init__.py` | providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/repoforge/providers/base.py` | providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/repoforge/providers/compatible.py` | providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/repoforge/providers/errors.py` | providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/repoforge/providers/factory.py` | providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/repoforge/providers/failover.py` | providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/repoforge/providers/mock.py` | providers | UNKNOWN | UNKNOWN | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `src/repoforge/rag/__init__.py` | rag | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/rag/server.py` | rag | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/rag/store.py` | rag | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/random_audit.py` | repoforge/random_audit.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/repo_inventory.py` | repoforge/repo_inventory.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/resource_governor.py` | repoforge/resource_governor.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/resources.py` | repoforge/resources.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/reviewer_intake.py` | repoforge/reviewer_intake.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/reviewer_store.py` | repoforge/reviewer_store.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/safe_rsi.py` | repoforge/safe_rsi.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/scan_modes.py` | repoforge/scan_modes.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/security/__init__.py` | security | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `src/repoforge/security/crucible.py` | security | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `src/repoforge/security/warden.py` | security | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `src/repoforge/stream.py` | repoforge/stream.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/target_workspace.py` | repoforge/target_workspace.py | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `src/repoforge/testing.py` | repoforge/testing.py | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `src/repoforge/truthstream_bridge.py` | repoforge/truthstream_bridge.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/truthstream_client.py` | repoforge/truthstream_client.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/upgrades.py` | repoforge/upgrades.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/repoforge/validator.py` | repoforge/validator.py | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `src/security` | src/security | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `src/utils/__init__.py` | src/utils | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/utils/config.py` | src/utils | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/utils/logger.py` | src/utils | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/utils/memory.py` | src/utils | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/utils/metrics.py` | src/utils | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/utils/retry.py` | src/utils | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/utils/system_health.py` | src/utils | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/utils/utils.py` | src/utils | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `src/utils/validator.py` | src/utils | UNKNOWN | UNKNOWN | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `strategist.py` | strategist.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `stream.py` | stream.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_action_runner_policy.py` | tests | N/A | N/A (test file) | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `tests/test_action_runner_rollback.py` | tests | N/A | N/A (test file) | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `tests/test_action_runner_security.py` | tests | N/A | N/A (test file) | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `tests/test_ark_repoforge_contract.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_blacksmith_cross_type_matrix.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_blacksmith_megazord.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_credentials.py` | tests | N/A | N/A (test file) | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `tests/test_custom_provider_config.py` | tests | N/A | N/A (test file) | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `tests/test_cycle_cli.py` | tests | N/A | N/A (test file) | C1 core | TOUCHED |
| `tests/test_dictionary.py` | tests | N/A | N/A (test file) | C1 core | TOUCHED |
| `tests/test_dictionary_universal.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_discipline.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_favorites.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_flat_quality_report.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_forge.py` | tests | N/A | N/A (test file) | C1 core | TOUCHED |
| `tests/test_git_manager_safety.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_iteration.py` | tests | N/A | N/A (test file) | C1 core | TOUCHED |
| `tests/test_laser.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_logger.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_memory_random_audit.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_model_discovery.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_model_lab.py` | tests | N/A | N/A (test file) | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `tests/test_model_lab_provider_compat.py` | tests | N/A | N/A (test file) | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `tests/test_model_routing.py` | tests | N/A | N/A (test file) | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `tests/test_package.py` | tests | N/A | N/A (test file) | C1 core | TOUCHED |
| `tests/test_performance.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_policy_engine.py` | tests | N/A | N/A (test file) | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `tests/test_policy_sensitive_paths.py` | tests | N/A | N/A (test file) | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `tests/test_provider_failover.py` | tests | N/A | N/A (test file) | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `tests/test_rag_store.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_real_providers.py` | tests | N/A | N/A (test file) | C2 providers | DEFER: assigned to C2 providers; outside C1 domain |
| `tests/test_repo_inventory.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_resource_governor.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_resources.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_reviewer_intake.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_reviewer_store.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_safe_rsi.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_scan_modes.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_security.py` | tests | N/A | N/A (test file) | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `tests/test_stream.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_system_health.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_target_workspace.py` | tests | N/A | N/A (test file) | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `tests/test_testing.py` | tests | N/A | N/A (test file) | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `tests/test_truthstream_bridge.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_truthstream_client.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_upgrades.py` | tests | N/A | N/A (test file) | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `tests/test_validator_security.py` | tests | N/A | N/A (test file) | C3 safety | DEFER: assigned to C3 safety; outside C1 domain |
| `timeline.py` | timeline.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `usage` | usage | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
| `use.py` | use.py | UNKNOWN | UNKNOWN | C4 tests/docs/remaining | DEFER: assigned to C4 tests/docs/remaining; outside C1 domain |
