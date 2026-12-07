# Shadow / Light Engineering Contract

Status: architecture specification; this document does not claim runtime implementation.

## Purpose

Every consequential RepoForge workflow pairs two independent perspectives:

- **Light path:** the visible, approved engineering workflow that inspects a repository, proposes a plan, previews changes, obtains approval, applies bounded changes and validates the result.
- **Shadow path:** a read-only adversarial reviewer that challenges the plan, searches for unsafe assumptions and predicts failure modes before and after mutation.

Shadow is not covert execution. Its inputs, findings, evidence and limitations must be visible to the operator.

## Safety invariants

1. Shadow is read-only. It never edits the target repository, executes target code, changes policy or approves its own findings.
2. Light cannot suppress or rewrite Shadow findings.
3. Only the explicit policy/approval gate can authorize mutation. A Shadow objection may trigger a documented veto; a Shadow pass never grants permission.
4. Dry-run remains the default. Approval is bound to the exact repository identity, base commit, diff hash, path set and policy version.
5. Any changed base commit or diff invalidates prior approval.
6. Missing, malformed, stale or contradictory evidence blocks consequential actions.
7. TestForge is not an OS/container sandbox. Untrusted repository code must not execute without a separately verified isolation boundary.
8. No credentials, hidden network calls, silent provider fallback or unreported model spend.
9. Every result distinguishes observed facts, heuristics, model suggestions and unverified hypotheses.

## Paired module responsibilities

| Combined capability | Light responsibility | Shadow responsibility |
|---|---|---|
| Repository Intelligence / Scanner | Inventory repository structure and derive evidence-linked findings | Detect blind spots, excluded paths, symlink/path tricks, misleading manifests and unsupported conclusions |
| Strategist / Planner | Produce a minimal, reviewable improvement plan | Challenge scope, dependency assumptions, blast radius and simpler alternatives |
| Forge Diff Preview / Action Runner | Render exact changes and apply only approved mutations | Independently inspect diff risk, path boundaries, destructive effects and rollback assumptions |
| Validator / TestForge | Run approved validation and report observed outcomes | Challenge test coverage, detect false confidence, identify untested paths and distinguish sandbox limits |
| Model Intelligence / Router | Recommend or select explicitly configured models | Check model identity, capability evidence, truncation, routing assumptions and fallback transparency |
| RepoBox / Megazords | Isolate workspaces and coordinate repository-level workflows | Verify source immutability, workspace separation, cross-repo contamination and resource limits |
| Results Center / Version Archive | Preserve reports, diffs, commits and release history | Check evidence completeness, provenance, missing failures and inconsistent version claims |

## Standard review envelope

Each paired operation should record:

- `run_id`, repository URL/identity, base commit and working-tree state;
- RepoForge version, module versions and policy version;
- Light plan and exact diff hash (when applicable);
- Shadow findings with severity, rationale and evidence paths;
- approval identity/decision and the exact scope approved;
- validation commands, exit codes, environment and test-result references;
- rollback outcome, including any rollback failures;
- final commit/result identifiers and unresolved limitations.

Never store credentials or raw private model reasoning. Preserve concise decisions, observable evidence and reproducibility metadata.

## Mutation protocol

1. Inspect the repository read-only; do not execute untrusted code.
2. Light proposes a bounded plan.
3. Shadow independently challenges paths, scope, dependencies, destructive effects and verification coverage.
4. Policy gate checks both reports and binds approval to the exact diff and base commit.
5. Preview the complete diff. No write occurs during preview.
6. Apply only approved paths; capture preimages and verify postconditions.
7. On failure, attempt the documented rollback and report every rollback failure explicitly.
8. Validate in a separately verified sandbox when target code must execute.
9. Record the result and preserve the original repository state when the operation was inspection-only.

## Required tests before runtime activation

- Shadow has no write capability and cannot execute target code.
- Approval becomes invalid when the base commit, diff, path set or policy changes.
- Traversal, absolute paths, UNC paths, symlinks, duplicate targets and path case collisions are challenged.
- Partial writes, permission restoration, delete/restore and rollback failure are exercised.
- Light cannot hide Shadow findings; Shadow cannot approve a mutation.
- Tests distinguish read-only inspection from code execution and sandboxed execution.
- Results preserve failed checks and unknowns; no success status is inferred from missing evidence.

## Rollout

Phase 1: documentation and shared interface contract only.

Phase 2: read-only Shadow review for Scanner, Strategist and Diff Preview.

Phase 3: adversarial mutation/rollback regression matrix and paired Results Center reports.

Phase 4: policy-gated veto integration only after exact-head CI and sandbox boundary verification.

Do not describe a Shadow capability as active until its implementation, permissions and regression tests prove it.
