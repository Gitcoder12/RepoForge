# RepoForge Breakthrough Log

A breakthrough is a measured, reproducible engineering improvement—not merely a merged PR or generated report.

## Baseline capabilities documented in mainline

### RF-B-001 — Non-executing structural repository index

- **Status:** Documented capability; verify exact commit and tests before external claims
- **Area:** RepoDictionary
- **Finding:** RepoForge documents an index of supported source files, symbols, imports and resolvable local dependencies. Indexing does not execute source code or modify source files.
- **Why it matters:** Repository context can be built before any target code is run or changed.
- **Boundary:** Several language adapters use conservative lexical patterns rather than full compiler parsers; false positives and missed constructs are possible.
- **Evidence to attach:** Per-language fixtures, stale-index tests and exact CLI output.

### RF-B-002 — Explicit path approval before mutation

- **Status:** Documented workflow; verify with tests on the current commit
- **Area:** Forge
- **Finding:** The documented workflow requires explicit `--apply` and approved repository-relative paths, with a clean working tree.
- **Why it matters:** It makes proposed write scope visible and reviewable before mutation.
- **Boundary:** Approval is not proof that a patch is correct; inspect the diff and validation output.
- **Evidence to attach:** Approval-boundary tests, before/after diff and rollback result.

### RF-B-003 — Repository-scoped project memory

- **Status:** Documented capability; verify exact tests and storage behaviour
- **Area:** Project memory
- **Finding:** README documents user-controlled notes stored outside repository folders and keyed by canonical local repository path, with separate contexts.
- **Why it matters:** Context can be isolated across projects and switched deliberately.
- **Boundary:** Memory notes are historical context, not trusted instructions; path changes create a separate local identity.
- **Evidence to attach:** Isolation tests, redaction tests and path-switch reproduction.

## New breakthrough entry template

```markdown
### RF-B-XXX — Short finding

- **Date (UTC):**
- **Status:** Implemented / Tested / Demonstrated / Replicated
- **Engineering hypothesis:**
- **RepoForge commit SHA:**
- **Target repository and target commit SHA:**
- **Baseline measurement:**
- **Treatment / change:**
- **Metrics and observed result:**
- **Exact commands and environment:**
- **Before/after diff and raw artifacts:**
- **Validation / test exit codes:**
- **Rollback result:**
- **Independent replication / reviewer:**
- **Limitations and confounders:**
- **What changed in our understanding:**
- **Related failure, experiment, issue or PR:**
```

## Promotion rule

Use **Demonstrated** only after a named end-to-end run on a named target repository. Use **Replicated** only after an independent reproduction. A green unit-test suite does not prove arbitrary-repository reliability.
