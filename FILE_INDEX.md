# RepoForge — File Index

A navigation aid for the canonical package and release tooling. This is not an exhaustive inventory and file presence does not imply production readiness.

## Entry points

- README.md — project overview and status
- docs/USER_GUIDE.md — supported workflows and safety boundaries
- docs/OMEGA_SCOPE.md — stabilization scope
- docs/RELEASE_READINESS.md — release acceptance gates
- docs/BRANCH_CLEANUP.md — branch safety policy

## Canonical package

- src/repoforge/cli.py — CLI
- src/repoforge/blacksmith.py — repository inspection and bounded repair
- src/repoforge/megazord.py — repository comparison
- src/repoforge/action_runner.py — approved mutation execution and rollback
- src/repoforge/testing.py — test discovery; target execution blocked pending OS isolation
- src/repoforge/validator.py — static validation; target test execution blocked pending OS isolation
- src/repoforge/policy.py — path and mutation policy
- src/repoforge/providers/ — provider adapters, credentials, and routing
- src/repoforge/model_lab.py — explicit model response-contract evaluation
- src/repoforge/usage_meter.py — aggregate provider budget snapshot

## Release tooling

- scripts/release_functional_smoke.py — read-only real-repository smoke plus disposable repair fixture
- scripts/write_usage_meter.py — sanitized usage report
- .github/workflows/ci.yml — quality matrix and functional demo
- .github/workflows/model-lab.yml — manual, bounded live provider evaluation

## Tests

- tests/test_action_runner_security.py
- tests/test_action_runner_rollback.py
- tests/test_policy_engine.py
- tests/test_validator_security.py
- tests/test_testing.py
- tests/test_model_lab.py
- tests/test_model_lab_provider_compat.py
- tests/test_usage_meter.py
- tests/test_usage_meter_resilience.py
