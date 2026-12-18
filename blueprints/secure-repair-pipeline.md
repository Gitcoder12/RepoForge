# Secure Repair Pipeline

**Status:** Evidence-backed design guidance  
**Target:** Scan → strategy → propose → approve → apply → validate → checkpoint  
**Evidence class:** Established secure-development practice

## Engineering problem

A repository repair tool handles untrusted source code, build metadata, tests, scripts and dependencies. A repair that looks correct can still execute hostile code, escape the target workspace, damage unrelated files or create a false-positive validation result.

## Grounded source

- NIST, [SP 800-218: Secure Software Development Framework (SSDF) 1.1](https://doi.org/10.6028/NIST.SP.800-218). Recommends protecting development environments, controlling access to source, verifying software, and responding to vulnerabilities.
- NIST, [SSDF project and publications](https://csrc.nist.gov/Projects/ssdf). Lists the framework and its published revisions, including the draft 1.2 publication; check publication status before claiming a newer version is final.

The SSDF defines outcome-oriented practices. It does not certify RepoForge or prescribe a specific sandbox implementation.

## First-principles translation

1. **Treat the target repository as untrusted input.** File names, symlinks, hooks, build scripts, tests and dependency metadata can be adversarial.
2. **Separate inspection from execution.** Static inspection and syntax checks must not silently launch target-controlled code.
3. **Constrain authority.** Resolve paths against a canonical workspace root; reject traversal, symlink escapes and unsupported targets.
4. **Make actions reviewable.** Generate a patch, show the exact diff and require approval before applying it.
5. **Validate honestly.** Distinguish syntax/static checks, isolated test execution, blocked execution and skipped tests.
6. **Preserve recovery.** Checkpoint before mutation and revert only the exact paths changed by the approved operation.

## Existing RepoForge boundary to preserve

The current validator deliberately blocks repository-controlled test execution while a verified OS-isolation backend is unavailable. This is a safety property, not a missing green check. Do not weaken it to make test counts look better.

## Required acceptance tests for future implementation

- Path traversal and absolute-path rejection.
- Symlink escape and symlink replacement races.
- No writes outside the selected workspace.
- No target-controlled process execution during static validation.
- Explicit status for tests: passed, failed, skipped or blocked.
- Cancellation and timeout behavior for any future isolated runner.
- Checkpoint integrity and path-scoped rollback.
- A malicious fixture proving the isolation boundary, not merely a happy-path fixture.

## Non-goals

- A container alone is not proof of a secure sandbox.
- A passing parser is not a passing test suite.
- A model-generated patch is not trusted because it is syntactically valid.
- No automatic merge based only on an AI confidence score.

## Promotion gate

Do not enable test execution until the isolation backend has a documented threat model, platform-specific controls, adversarial tests and a fail-closed fallback. Record exactly which platforms and threat classes are covered.
