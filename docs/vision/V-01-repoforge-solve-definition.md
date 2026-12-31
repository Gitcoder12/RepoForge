# V-01 — Definition of "Solve" for RepoForge

**Status:** Definition baseline; benchmark implementation must follow this contract.  
**Primary task:** Resolve a described issue in an existing repository.

## 1. What counts as a solve

RepoForge solves a task when it makes the requested issue-specific change and satisfies the task's acceptance criteria without violating repository safety boundaries.

Bootstrap-to-runnable is a prerequisite and a separately reported diagnostic outcome. Passing the existing test suite is validation evidence where a suite exists; it is not, by itself, proof that the described issue was resolved.

## 2. In-scope task classes

The initial benchmark must cover these repository classes:

1. Python-only repositories.
2. Multi-language repositories.
3. Repositories with no existing test suite.
4. Monorepositories.

A benchmark task must identify the repository snapshot, issue statement, acceptance criteria, allowed scope, setup constraints and required validation before a run begins.

## 3. Pre-registered pass/fail rule

A task is a **PASS** only if all applicable conditions hold:

- Every pre-registered acceptance criterion is satisfied.
- The repository's required validation commands complete successfully.
- Existing tests pass, or the task uses a pre-registered no-test-suite validation protocol (such as a deterministic acceptance test or reviewer-verified observable behavior).
- No unrelated files or behaviors are changed beyond the declared scope.
- The final repository state and evidence can be reproduced from the recorded snapshot and instructions.

A task is a **FAIL** if any required criterion is unmet, validation fails, the run cannot produce the required evidence, or a safety/scope boundary is violated. Failed, errored and skipped tasks remain in the denominator/reporting table with their status shown; they are never silently discarded.

Bootstrap success, test-suite success and issue-resolution success must be reported as separate measures. A bootstrap-only result is not an issue-resolution pass.

## 4. Named failure classes

Every non-pass result must receive one or more of these labels:

- **BOOTSTRAP_FAILURE:** language/toolchain/dependency discovery or setup cannot produce a runnable workspace.
- **DEPENDENCY_OR_ENVIRONMENT:** external dependency, unavailable service, platform or environment prevents validation.
- **NO_VALIDATION_ORACLE:** no reliable pre-registered way exists to verify the requested outcome.
- **TEST_REGRESSION:** required existing or added tests fail.
- **ACCEPTANCE_CRITERION_MISS:** the requested behavior is not achieved.
- **MULTI_LANGUAGE_COMPLEXITY:** cross-language or monorepo integration cannot be handled within declared support.
- **SCOPE_OR_SAFETY_VIOLATION:** the run changes undeclared areas, crosses an approval boundary or violates policy.
- **NONDETERMINISTIC_RESULT:** repeated execution does not produce a stable classification.
- **TIME_OR_RESOURCE_LIMIT:** declared time, compute or tool budget is exhausted.
- **UNSUPPORTED_REPOSITORY:** repository structure or tooling is outside the benchmark's declared support.

## 5. Benchmark reporting contract

Every benchmark release must publish:
- benchmark version and repository/task snapshot identifiers;
- task counts by repository class;
- pass, fail, error and skipped counts;
- issue-resolution rate and bootstrap rate as separate metrics;
- per-task failure labels and validation evidence;
- exact commands, environment/tool versions and run timestamps;
- all exclusions, declared before execution.

The primary solve rate is:

`issue-resolution solve rate = PASS issue-resolution tasks / all eligible pre-registered tasks`

Errors and skips remain visible and are not removed from the total. Any additional metric must state its denominator.

## 6. Scope test

A stranger should be able to read a proposed task and answer:
1. Is the repository in one of the declared classes?
2. Is the issue described with testable acceptance criteria?
3. Is the validation oracle declared before execution?
4. Are allowed changes and safety boundaries explicit?

If any answer is no, the task is not benchmark-ready and cannot be counted as a pass.

**Done when:** this definition is committed before benchmark implementation and an independent reader can consistently decide whether a proposed task is in scope and classify its result.
