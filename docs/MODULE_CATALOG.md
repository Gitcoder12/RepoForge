# RepoForge Module Catalog

**Status:** Baseline map based on current project documentation. A documented feature is not automatically an end-to-end verified capability.

## Status vocabulary

- **Documented / implemented:** code is described as present in mainline.
- **Experimental:** partial, heuristic, provider-dependent or research-only.
- **Proposed / PR-only:** not a mainline capability until merged and verified.
- **Needs verification:** evidence is insufficient for broader claims.

## Module map

| Module / area | Responsibility | Baseline status | Evidence to maintain |
|---|---|---|---|
| Repository scanner / analyzer | Inventory files and derive repository signals | Documented / implemented | Fixture coverage, large-repo tests, false-positive examples |
| RepoDictionary | Structural index of files, symbols, imports and local dependencies | Documented / implemented; parsers vary by language | Per-language fixtures, stale-index tests, unsupported syntax |
| TestForge | Discover candidate test commands and optionally run them | Discovery documented; execution is not OS-sandboxed | Command provenance, safe fixtures, explicit execution warning |
| Blacksmith | Bounded create-only hygiene repair workflow | Documented / implemented | Exact allowed paths, before/after diff, idempotency tests |
| Forge pipeline | Plan, orchestrate, request approval, apply and validate changes | Documented workflow; arbitrary end-to-end reliability needs verification | Approval tests, path-boundary tests, rollback evidence |
| Megazords | Compare repositories and identify complementary capabilities | Documented / implemented per README; validate on named examples | Reproducible inputs, comparison rationale, false matches |
| Providers / Model Lab | Explicit model endpoint integrations and comparisons | Opt-in and provider-dependent | Immutable model IDs, cost, latency, errors, privacy handling |
| Project memory | User-controlled, repository-scoped notes | Documented / implemented | Isolation tests, redaction tests, path identity behaviour |
| RAG / MCP and Resource Governor | Retrieval/context and resource-control extensions | PR/branch status varies; verify live GitHub state | Merge status, CI, permissions and resource-limit tests |
| Reports / Git checkpoints | Capture findings, changes and validation state | Documented workflow | Report schema, checkpoint integrity, rollback test |

## Functional module groups

Use these groups for navigation and observability. One module may have a primary category plus secondary tags; do not duplicate the module just to place it in multiple views.

| Functional group | Modules / responsibilities | Required evidence streams |
|---|---|---|
| Repository intelligence | Scanner, RepoDictionary, repository catalog, structure analysis | scan manifests, file/symbol counts, parser coverage, skipped paths |
| Security & trust | IronBox policy, RepoBox, Sentinel/Warden controls, secret and permission checks | policy decisions, denied actions, boundary tests, threat findings |
| Quality & testing | TestForge, lint/type checks, test discovery and execution | commands discovered, environment, exit codes, pass/fail/skip counts, artifacts |
| Repair & change management | Blacksmith, Forge planner, Action Runner, patch validation, checkpoints | proposed diff, approvals, changed paths, validation, rollback evidence |
| Dependencies & supply chain | Dependency analysis, package health, license and vulnerability checks | package manifests, advisories, versions, provenance, exceptions |
| Model & provider intelligence | Model Lab, provider catalog, routing and adapters | provider/model revision, latency, cost, errors, data-handling mode |
| Collaboration & issue operations | Universal issue intake, triage, campaign planning, PR workflows | issue snapshots, dedup decisions, assignee/claim state, repair outcomes |
| Persistence & observability | Logger, repository store, reports, failure register, event export | append-only events, run IDs, evidence links, retention/export status |
| Release & operations | Build, packaging, CI, deployment and release gates | workflow IDs, commit SHAs, artifacts, release checklist |

## Module documentation requirements

For each substantial module, add `docs/modules/<module>.md` containing:

1. Purpose and non-goals
2. Public API / CLI entry points
3. Inputs, outputs and filesystem/network side effects
4. Trust boundaries and approval requirements
5. Failure modes and recovery/rollback behaviour
6. Test commands and exact verification status
7. Known limitations and unsupported cases
8. Related failure, breakthrough and experiment IDs
9. Last verified commit SHA

## Safety boundary

RepoForge is not a security scanner certification or a guarantee that AI-generated patches are correct. Test execution against target repositories is not OS-sandboxed. Never run untrusted repository tests or apply unreviewed patches to important working trees. Keep provider selection explicit and disclose that remote model calls may incur cost and transmit prompt context to the selected provider.
