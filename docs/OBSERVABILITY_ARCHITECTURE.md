# Universal Repository Observability

**Goal:** one RepoForge installation can track any number of unrelated repositories. This is not a hardcoded ARK / RepoForge / Pipe-Web list and does not require targets to share a codebase.

## Architecture

- Repository registry: provider-qualified IDs from owner/repo names, GitHub/GitLab URLs, or explicit local project IDs.
- Functional module catalogue: modules grouped by responsibility, with extensible categories.
- Append-only event history: scans, issue intake, failures, repairs, tests, approvals, commits, releases, experiments and decisions.
- Repository isolation: every module and event belongs to one repository; fleet-wide queries are possible without mixing ownership.
- Evidence-first status: fixed_unverified and fixed_verified remain distinct; failed attempts are retained.
- Local-first storage: default SQLite database at ~/.repoforge/observability.sqlite3, outside all checkouts.
- JSONL export/import: portable event history for audits, sharing and migration; imports are idempotent by event ID and can optionally register unseen repositories.

## Functional module categories

| Key | Functional group | Examples |
|---|---|---|
| architecture | Architecture & Design | dependency graph, module map, ADR |
| security | Security & Trust | secret scan, permissions, threat findings |
| quality | Code Quality | lint, type checks, complexity |
| testing | Testing & Verification | test discovery, execution, coverage |
| repair | Repair & Maintenance | patch proposal, apply, rollback |
| performance | Performance & Reliability | benchmarks, profiling, regressions |
| dependencies | Dependencies & Supply Chain | SBOM, outdated packages, vulnerabilities |
| research | Research & Experiments | hypotheses, experiment results |
| models | Models & Evaluation | model identity, benchmark, behavior drift |
| governance | Governance & Policy | approvals, policy decisions, audit |
| data | Data & Knowledge | datasets, provenance, retrieval |
| geospatial | Geospatial & Infrastructure | source points, routes, map layers |
| operations | Operations & Observability | runs, alerts, health checks |
| release | Build & Release | builds, packages, deployments |
| documentation | Documentation & Learning | catalogues, runbooks, tutorials |
| integration | Integrations & APIs | providers, connectors, API contracts |
| product | Product & User Experience | UI workflows, accessibility |
| collaboration | Issues & Collaboration | issue intake, triage, PRs, reviews |

Custom categories are allowed; this vocabulary is a starting taxonomy, not a closed allowlist.

## Event record

Each event stores repository ID, UTC timestamp, category, event type, severity, module ID, title, status, RepoForge commit, target commit, structured details and evidence references.

Do not store secrets, personal data, or private source contents in public logs. Store redacted summaries and access-controlled artifact references.

## Module record

Each module has a stable module ID, name, functional category, description, lifecycle status, tags, entry points and evidence references. The same module ID may appear in many repositories; records remain repository-scoped.

## Status vocabulary

recorded, not_started, triaged, in_progress, fixed_unverified, fixed_verified, blocked, duplicate, needs_maintainer, mitigated, closed, reopened, unknown.

A status is a claim, not proof. Verification events should include exact commands, exit codes, commit SHAs and artifact references.

## Quick start

    from repoforge.observability import ModuleDescriptor, RepositoryStore

    store = RepositoryStore()  # ~/.repoforge/observability.sqlite3
    store.register_repository("https://github.com/owner/repository", default_branch="main")
    store.register_module("github.com/owner/repository", ModuleDescriptor(
        module_id="testforge", name="TestForge", category="testing",
        description="Discovers and runs project test suites."))
    store.append_event("github.com/owner/repository", category="testing", event_type="test_run",
        title="Unit suite completed", details={"passed": 120, "failed": 0, "exit_code": 0})
    store.export_jsonl("artifacts/repository-events.jsonl")
    store.ingest_jsonl("artifacts/other-repository-events.jsonl", register_missing=True)

## Current boundary

The reusable SQLite registry, category catalogue, module records, append-only events, JSONL export and idempotent JSONL ingestion are implemented. Existing repository-specific loggers and Markdown registers are not automatically migrated or connected yet. CLI commands, adapters for ARK and Pipe-Web, retention/rotation and dashboards remain later milestones. Registering a repository does not scan or modify it.
