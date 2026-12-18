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

### RF-F-004 — Multi-method planner accepted ambiguous repair scopes and malformed inputs

- **Date (UTC):** 2026-12-17
- **Status:** Closed — regression coverage, lint, formatting, and full test matrix verified.
- **Module:** `src/repoforge/repair_methods.py` and `tests/test_repair_methods.py`
- **Severity and impact:** Medium — malformed or platform-ambiguous paths could be accepted as repair scopes, and hybrid plans could classify parent/child or case-colliding paths as independent. Invalid planner inputs could fail with incidental Python exceptions instead of explicit validation errors.
- **RepoForge commit SHA:** Baseline `2deda1f01ae04f3f1488cf3f3d59068aa05dba92`; regression tests `257efe09f71dda1aa5300640e205a715ca52d3f6`; implementation `204b561a5357cb948932621b256891b9e3ee24a8`; path fixture correction `e2d90a513b619e2fbcb087e2d6f994b06a3d6bc5`; null-byte fix `0c0db851079e7dd8a1333f3c4cce4975eca4b0fd`; Ruff formatting commits `06931e125dbf417970b75262c368c74e172d3f44` and `0d159097e42360e9f1994be7e4daeb66d3038833`; final test/quality run `5eefee3cedb3bc859435bb7285de14190de02d34`.
- **Environment and command:** GitHub Actions, RepoForge quality matrix on Python 3.10–3.13; pytest unit suite.
- **Expected behaviour:** Normalize categories and separators; reject unsafe or mutable path scopes; serialize hybrid candidates when their path scopes overlap, including parent/child and case-insensitive collisions; validate planner inputs explicitly.
- **Observed behaviour:** Baseline planner compared only exact path-string sets and accepted malformed path/type inputs; category matching did not trim/case-fold consistently. Regression tests reproduced these gaps.
- **Minimal reproduction:** Plan defects with scopes `src` and `src/config.py`, or `src/Config.py` and `src/config.py`; pass Windows/UNC/ADS/reserved paths; pass a non-Defect object or non-boolean planner flag.
- **Logs, diff and artifact links:** Pre-fix regression run https://github.com/Gitcoder12/RepoForge/actions/runs/50029156256 ; implementation CI https://github.com/Gitcoder12/RepoForge/actions/runs/50029234606 ; null-byte regression https://github.com/Gitcoder12/RepoForge/actions/runs/50029708248 ; Ruff format failure and correction https://github.com/Gitcoder12/RepoForge/actions/runs/50030578278 ; final matrix https://github.com/Gitcoder12/RepoForge/actions/runs/50031225240
- **Root cause:** Confirmed — path validation was POSIX-only and incomplete; hybrid composition checked exact string-set intersection only; registry and planner inputs lacked normalization/type validation.
- **Fix or mitigation:** Normalize and validate defect/method descriptors; reject unsafe and mutable path scopes; compare path components case-insensitively and detect ancestor/descendant conflicts; validate planner controls and input instances.
- **Regression test and result:** Added coverage for Windows separator normalization, alias duplicates, traversal/drive/UNC/ADS/reserved/trailing-dot/null-byte paths, mutable/non-string paths, parent-child and case-collision scopes, hybrid opt-out, method normalization, and invalid planner controls. Final verification: Extended Test Matrix https://github.com/Gitcoder12/RepoForge/actions/runs/50031225240 completed successfully on Python 3.10–3.13; lint and Ruff format passed on all four versions, and the full suite reported 794 passed / 4 skipped per version. Cross-platform matrix https://github.com/Gitcoder12/RepoForge/actions/runs/50029985025 passed across Ubuntu, Windows, and macOS. The first newly-enforced Ruff format check had failed on two files; formatter-only corrections were applied and the rerun passed. An additional smoke-suite run exposed that the implementation checked for the literal characters `\\x00` rather than an actual NUL; the predicate was corrected in `0c0db851079e7dd8a1333f3c4cce4975eca4b0fd`. The earlier Windows-separator failures were caused by over-escaped test fixtures and were corrected separately.
- **Rollback verified?:** Not applicable; planner is non-mutating.
- **What we learned:** A path-disjointness check must reason about normalized path components, not just exact strings. Planning metadata needs the same defensive input validation as the eventual executor.
- **Related issue, PR or experiment:** Multi-Method Repair planning MVP.

### RF-F-005 — Repair E2E fixture reused stale Python bytecode after same-size edit

- **Date (UTC):** 2026-12-17
- **Status:** Closed — harness corrected; end-to-end repair workflow passed.
- **Area:** Repair E2E evidence harness (`scripts/repair_e2e.py`), not the ActionRunner implementation.
- **Severity and impact:** Low — the first experiment modified the fixture source correctly, but an immediate pytest rerun loaded timestamp-valid cached bytecode and reported the old behavior.
- **RepoForge commit SHA:** Harness `4dd15d723b6f542e62f3c91d3280e27f9b49fccc`; correction `605fdd6001aab73ec7d68b8ebc4b28f6c407e5bd`.
- **Target repository and target commit SHA:** Temporary synthetic fixture; no user repository was modified.
- **Environment and command:** GitHub Actions, Python 3.12; `python scripts/repair_e2e.py --output-dir repair-e2e-evidence`.
- **Expected behaviour:** The deliberately failing fixture test should pass after ActionRunner modifies the source.
- **Observed behaviour:** The source file contained the corrected implementation, but pytest initially loaded a stale timestamp-based `.pyc` created earlier in the same timestamp tick.
- **Minimal reproduction:** Change a Python source file to different same-length contents and rerun pytest immediately without invalidating `__pycache__`.
- **Logs, diff and artifact links:** Initial failure https://github.com/Gitcoder12/RepoForge/actions/runs/50093374284 ; corrected successful run https://github.com/Gitcoder12/RepoForge/actions/runs/50093563063 .
- **Root cause:** Confirmed — same-size source edits within one filesystem timestamp tick can leave timestamp-based bytecode apparently current.
- **Fix or mitigation:** Remove the disposable fixture's `__pycache__` before the post-repair test run. Preserve logs and JSON evidence even when the harness fails.
- **Regression test and result:** Corrected end-to-end run passed: expected pre-repair failure, ActionRunner modified `calculator.py`, and post-repair pytest passed. The workflow uploaded JSON report, text log, source diff, and changed-file list.
- **Rollback verified?:** Not applicable to this harness-only cache correction. ActionRunner rollback has separate unit coverage.
- **What we learned:** A repair test must invalidate interpreter caches when it rewrites source files with unchanged size and immediate timestamps; otherwise test evidence can reflect stale code.

### RF-F-006 — Target test execution lacked an OS-isolation boundary

- **Date (UTC):** 2026-12-18
- **Status:** Mitigated — target execution now fails closed; an isolated runner remains future work.
- **Area:** TestForge and RepoValidator
- **Severity and impact:** High — explicit opt-in previously launched repository-controlled test code in the RepoForge process environment without OS-level isolation.
- **Observed behaviour:** TestForge.run(execute=True) and Validator.validate(run_tests=True) could execute target-controlled commands after opt-in. Environment filtering and timeouts were not a security boundary.
- **Root cause:** The implementation treated explicit user approval as sufficient authorization to execute untrusted code without a verified isolation backend.
- **Fix or mitigation:** Both paths now return a blocked status and do not launch a subprocess. Regression tests monkeypatch process creation to fail if called.
- **Regression test and result:** The focused CI and full test matrix on the sprint PR verify blocked_unisolated; path and symlink protections remain covered separately.
- **Remaining limitation:** No OS-isolated test runner is shipped. Re-enable only after isolation, resource limits, network policy, and adversarial escape tests are independently verified.
- **What we learned:** Explicit approval is not equivalent to containment. Untrusted code execution requires a real isolation boundary.

### RF-F-007 — Model Radar cannot open catalog-refresh pull request

- **Date (UTC):** 2026-12-17
- **Status:** Open — repository Actions setting requires maintainer verification.
- **Area:** `.github/workflows/model-radar.yml`
- **Severity and impact:** Low/Medium — automated catalog refresh cannot create its review PR; core RepoForge inspection and repair workflows are unaffected.
- **RepoForge commit SHA:** Mainline workflow commit `e626082e3cb9f817edd0b5c34cd13aedde1ae427`; current unified workflow includes explicit `contents: write` and `pull-requests: write` permissions.
- **Environment and command:** GitHub Actions Model Radar run [#49986545160](https://github.com/Gitcoder12/RepoForge/actions/runs/49986545160).
- **Expected behaviour:** Model Radar discovers public catalog candidates and opens a review-only PR; it must not enable or select discovered models automatically.
- **Observed behaviour:** The discovery step completed and the PR proposal step failed with `GitHub Actions is not permitted to create or approve pull requests.`
- **Root cause:** Suspected repository-level Actions setting: the workflow already declares `pull-requests: write`, but the repository may disallow GitHub Actions from creating pull requests. This has not been confirmed from repository settings.
- **Fix or mitigation:** Verify the repository setting that allows GitHub Actions to create pull requests. Keep the workflow permission scope minimal. If the setting must remain disabled, add a review-artifact fallback so discovery output remains available without PR creation.
- **Regression test and result:** Current workflow configuration statically declares `contents: write` and `pull-requests: write`; a successful end-to-end PR creation has not yet been verified.
- **Rollback verified?:** Not applicable; this workflow only proposes a catalog update.
- **What we learned:** YAML permissions alone do not override repository-level Actions policy. A failed automation proposal must remain a reviewable artifact rather than silently disappearing.
- **Related issue, PR or experiment:** [Failure-log PR #128](https://github.com/Gitcoder12/RepoForge/pull/128).



### RF-F-005 — ActionRunner dry-run default lacked a direct-call regression guard

- **Date (UTC):** 2026-12-18
- **Status:** Investigating — regression test and status correction committed; CI is pending.
- **Module:** `src/repoforge/action_runner.py`, `tests/test_action_runner_rollback.py`, `PROJECT_STATUS.md`
- **Severity and impact:** High if the default ever regresses — direct Python callers could otherwise mutate a target repository without explicitly opting into writes. Current source already defaults to `dry_run=True`; the stale status report incorrectly claimed `False`.
- **RepoForge commit SHA:** Regression test `4babd0b0a98f9dbd059a0009c61b51b286cd1c75`; status correction `c15bf19f710f02d1c9d2abac421f7616c98869d3`.
- **Expected behaviour:** A direct `ActionRunner.run(actions)` call previews actions and does not modify the filesystem.
- **Observed behaviour:** The source default was safe, but the maintainer status document described an obsolete unsafe default and no test explicitly guarded the direct-call default.
- **Root cause:** Confirmed — stale documentation and missing regression coverage.
- **Fix or mitigation:** Add a direct-call dry-run regression and correct `PROJECT_STATUS.md`.
- **Regression test and result:** `test_run_defaults_to_dry_run_without_mutating_files`; awaiting exact-head CI.
- **Rollback verified?:** Existing batch rollback tests cover restoration after simulated write failures; this new test is non-mutating.
- **What we learned:** Safety defaults need explicit API-level regression tests and synchronized maintainer documentation.
