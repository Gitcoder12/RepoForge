# External Repository Benchmark Lab

## Purpose

Validate RepoForge against independent, real-world repositories rather than relying only on its own test suite. The lab measures compatibility, analysis quality, test discovery, execution safety, repair correctness, and runtime cost.

This is a benchmark plan, not a claim that these repositories have already been cloned or tested.

## Operating rules

1. Default to read-only repository acquisition and analysis.
2. Pin every run to an immutable commit SHA; never benchmark a moving branch as the only record.
3. Do not execute repository code until a trusted IronBox runtime is implemented and independently tested.
4. Disable network access during untrusted test execution by default. Dependency acquisition must be a separate, explicit preparation stage with hashes and provenance.
5. Never push branches, open pull requests, create issues, or modify upstream repositories during a benchmark.
6. Preserve raw logs, exit codes, discovered test commands, skipped tests, timeouts, and environment metadata.
7. Distinguish tool failure, dependency/setup failure, test failure, timeout, unsupported project, and security block. Never report a blocked test as passed.
8. Keep a clean baseline worktree and a separate disposable worktree for every repair experiment.

## Initial public benchmark corpus

The following repositories provide language and scale diversity. They are candidates, not completed benchmark runs.

| Repository | Primary language | Benchmark purpose |
|---|---|---|
| django/django | Python | Large mature application, broad test suite, packaging and compatibility |
| scikit-learn/scikit-learn | Python | Scientific Python, compiled dependencies, numerical and estimator tests |
| microsoft/vscode | TypeScript | Very large multi-package application and build/test orchestration |
| kubernetes/kubernetes | Go | Large modular codebase, generated code and extensive integration tests |
| BurntSushi/ripgrep | Rust | Smaller mature Rust project, fast baseline and compiler/test compatibility |
| home-assistant/core | Python | Large integration-heavy project and dependency/test discovery |

Select and pin exact commit SHAs when each benchmark is scheduled. Re-check license, repository availability, and setup instructions at acquisition time.

## Controlled failure corpus

Real repositories alone are not a reproducible repair benchmark. Maintain small, locally owned fixtures with known expected outcomes:

- syntax and import failures;
- failing unit tests with deterministic expected assertions;
- dependency version conflicts and missing optional extras;
- malformed project/test configuration;
- broken CI workflow syntax and incorrect test commands;
- type-check and lint failures;
- path traversal, symlink escape, and unsafe build-script fixtures;
- flaky/time-dependent tests, explicitly labeled as nondeterministic;
- multi-package repositories with partial test discovery.

Every fixture must include a clean baseline, one or more seeded defects, expected detection, and a regression test proving the repair.

## Required benchmark metrics

- Repository acquisition and indexing time.
- Files and languages detected; unsupported files clearly counted.
- Test frameworks and commands discovered, with confidence and evidence.
- Tests passed, failed, skipped, blocked, and timed out.
- Dependency/setup failures separately from test failures.
- Security policy violations and sandbox escape attempts.
- Patch acceptance, regression rate, and recovery success.
- CPU, memory, process count, disk use, and wall-clock time.
- Reproducibility across repeated runs at the same pinned commit.

Do not collapse these into one opaque score. Publish per-dimension results and raw evidence.

## Release gates

**Gate A — Read-only intelligence:** reliably acquire, inventory, detect languages/frameworks, and produce a useful report without executing project code.

**Gate B — Safe test execution:** run the controlled fixture corpus inside an independently verified sandbox; demonstrate network isolation, mount restrictions, resource limits, timeout/kill behavior, and cleanup.

**Gate C — Real repository compatibility:** run the pinned public corpus with transparent setup and test outcomes.

**Gate D — Repair validation:** apply repairs only in disposable worktrees; require regression tests, full relevant test reruns, and verified rollback on failure.

## First execution sequence

1. Complete and independently validate the IronBox runtime before running untrusted build/test commands.
2. Run read-only inventory on ripgrep, Django, and scikit-learn.
3. Execute the controlled failure corpus inside IronBox.
4. Expand to VS Code, Kubernetes, and Home Assistant after resource and timeout behavior is measured.
5. Publish a versioned benchmark report with commit SHAs, environment, commands, durations, and raw logs.

## Non-goals

- Do not use public repositories as disposable repair targets.
- Do not infer code quality from repository size, stars, or a single aggregate score.
- Do not claim a repository is broken merely because a dependency service, external API, or CI provider is unavailable.
- Do not use a benchmark score as a substitute for security review.
