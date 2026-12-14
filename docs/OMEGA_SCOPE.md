# RepoForge Omega 1.0 — Stabilization Scope

**Status:** stabilization target; not a published release.  
**Current package version:** 0.6.0.

## Purpose

Omega 1.0 is a reliability and usability milestone for the existing RepoForge product. The goal is a clean installation, understandable CLI, safe bounded repository workflows, reproducible tests, and honest documentation.

## In scope

- Canonical src/repoforge package and reproducible installation.
- Blacksmith repository inspection and its single bounded .gitignore repair.
- Megazords local repository comparison and heuristic integration-risk report.
- Provider credential isolation, endpoint validation, explicit model selection, and quota/error reporting.
- Model Lab contract tests with explicit targets and no hidden model fallback.
- ActionRunner path safety, exact-path approvals, batch preflight, and application-level rollback.
- Regression tests, Windows/macOS/Linux compatibility, CI, usage reports, and release documentation.

## Safety and execution boundaries

- Blacksmith is read-only by default. Its only automatic repair creates a missing generic .gitignore; it does not overwrite or delete existing files.
- ActionRunner is dry-run by default. Real writes require explicit approval and a clean repair branch named repoforge/repair/<task>.
- A batch is preflighted before writes. Duplicate targets are rejected before mutation. If a later write fails, original file bytes and permissions are restored where the rollback path remains safe.
- Rollback revalidates target paths. If a path changes or restoration cannot be completed, the result is rollback_failed; RepoForge does not claim a filesystem transaction or power-loss guarantee.
- TestForge --execute, Validator --run-tests, and Forge --run-tests remain blocked until a verified OS-isolation backend exists. Do not run arbitrary tests or build commands from untrusted repositories.
- Provider clients do not inherit ambient proxy/TLS environment settings. Built-in credentials may use the OS keyring; custom providers use their dedicated environment variables.
- Model Lab is a deterministic response-contract smoke suite, not a general model leaderboard, model certification, or safety evaluation.
- RepoRank and Megazords scores are heuristics, not proof of software quality or integration safety.
- Usage Meter reports aggregate provider budget metadata and per-model evaluation errors. It does not predict direct-provider balances.

## Out of scope

- Autonomous arbitrary code repair or unrestricted repository mutation.
- Running untrusted target-repository tests without OS isolation.
- Automatic provider fallback, hidden retries, or silent model substitution.
- Automatic multi-repository merging or source integration.
- Claims of production-grade autonomous engineering, security certification, or real-world safety.

## Release rule

No Omega 1.0 tag or production-ready claim until every release gate has evidence on the exact release commit and fresh-environment installation has been tested independently.
