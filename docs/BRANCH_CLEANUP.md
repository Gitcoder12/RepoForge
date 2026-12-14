# RepoForge — Branch Safety and Cleanup Record

**Audit date:** 2026-12-14  
**Default branch:** main  
**Release branch:** release/omega-1.0

## Current policy

- Preserve main and release/omega-1.0.
- Preserve every branch associated with an open pull request.
- Do not delete branches merely because their PR is merged or closed.
- Before pruning, compare the branch with main, check for unique commits, and verify that no open PR uses it as a base.
- Never force-push shared history as part of cleanup.
- Record a branch's final SHA and reason before deleting its reference.

## Recent stabilization merges

The following work was merged after its branch was synchronized with current main and required checks passed:

- PR #95 — CLI scan limits and regression tests.
- PR #59 — mutation foundation, batch preflight, rollback, and path-safety tests.
- PR #124 — provider credential isolation, endpoint hardening, and provider regression tests.

## Release branch

release/omega-1.0 remains open for release preparation. It is not a reason to prune other branches automatically. The release gate is separate from branch cleanup.

## Cleanup performed

No branch deletion or force-push was performed as part of this audit. This document is a safety record, not a claim that every remote branch has been inventoried or proven disposable.
