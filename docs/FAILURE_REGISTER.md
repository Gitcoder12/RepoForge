# RepoForge Failure Register

Append new entries; do not erase failed attempts. Distinguish defects reproduced in mainline from known limitations and historical PR/CI failures.

## Entry status

- **Open:** unresolved.
- **Investigating:** reproduction/root cause work active.
- **Mitigated:** risk reduced; regression coverage remains.
- **Closed:** verified fix on a recorded commit.
- **Known limitation:** documented boundary, not necessarily a defect.
- **Historical / PR-only:** occurred on a non-mainline branch or PR and must not be attributed to current mainline without re-verification.

## Baseline entries

### RF-F-001 — Test execution is not OS-sandboxed

- **Status:** Known limitation
- **Area:** TestForge / Forge test runner
- **Observation:** Current README warns that discovered test commands may execute target-repository code and execution is not OS-sandboxed.
- **Impact:** Untrusted test code can access resources available to the current user/process.
- **Mitigation:** Discover commands without executing by default; only execute in a disposable, trusted environment with explicit approval.
- **Next step:** Design a separate hardened execution boundary before advertising safe execution of untrusted repositories.
- **Evidence source:** Current mainline README documentation.

### RF-F-002 — Blacksmith repair scope is bounded

- **Status:** Known limitation
- **Area:** Blacksmith
- **Observation:** Current documentation describes a bounded create-only hygiene repair workflow, not arbitrary semantic code repair.
- **Impact:** Users must not expect broad automatic bug fixing or semantic refactoring.
- **Next step:** Document supported repair classes and add positive/negative fixtures for each class.
- **Evidence source:** Current mainline README documentation.

### RF-F-003 — Arbitrary-repository end-to-end reliability is unproven

- **Status:** Known limitation / needs verification
- **Area:** Integrated Forge pipeline
- **Observation:** A documented pipeline or example output does not establish successful operation on arbitrary repositories.
- **Impact:** Claims must be limited to named repositories, exact commits and recorded runs.
- **Next step:** Maintain a public, reproducible compatibility matrix with repository type, command, result and limitations.
- **Evidence source:** Current mainline README documentation.

## Historical PR/CI observations

The 2026-11-22 maintainer snapshot recorded lint/test failures on several then-open PR branches (including Resources Hub, Resource Governor and Global Repository Intelligence). Those are historical branch observations, not confirmed defects in current mainline. Re-check the live PR and CI state before carrying any such item forward.

## New failure entry template

```markdown
### RF-F-XXX — Short descriptive title

- **Date (UTC):**
- **Status:** Open / Investigating / Mitigated / Closed / Historical
- **Module:**
- **Severity and impact:**
- **RepoForge commit SHA:**
- **Target repository and target commit SHA:**
- **Environment and command:**
- **Expected behaviour:**
- **Observed behaviour:**
- **Minimal reproduction:**
- **Logs, diff and artifact links:**
- **Root cause:** Confirmed / suspected / unknown
- **Fix or mitigation:**
- **Regression test and result:**
- **Rollback verified?:**
- **What we learned:**
- **Related issue, PR or experiment:**
```

## Rules

1. Never store secrets or private target source in a public failure report.
2. Preserve the before/after diff and target commit.
3. Label provider/network failures separately from RepoForge defects.
4. Do not claim a rollback works until it has been exercised.
5. Close only with recorded verification.
