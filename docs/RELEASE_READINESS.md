# RepoForge Omega 1.0 — Release Readiness

**Release branch:** release/omega-1.0  
**Current package version:** 0.6.0  
**Status:** stabilization work in progress; no Omega 1.0 release or tag has been published.

## Release policy

This branch is limited to correctness, safety, packaging, regression coverage, documentation, CI, and release evidence. Do not add new autonomous capabilities during stabilization.

RepoForge must be described accurately. Blacksmith and Megazords are bounded repository-analysis workflows. ActionRunner has application-level batch rollback, not filesystem transactionality. TestForge --execute, Validator --run-tests, and Forge --run-tests remain blocked until OS isolation is implemented and verified.

## Acceptance gates

- [ ] Fresh install from the published repository succeeds on Windows, macOS, and Linux.
- [ ] Supported Python matrix (3.10–3.13) passes on the exact release commit.
- [ ] Ruff lint, formatting, and full pytest suite pass.
- [ ] Installed CLI help, version, provider status, and core command help work.
- [ ] Blacksmith scans actual ARK and RepoForge checkouts read-only.
- [ ] Blacksmith's create-only repair is exercised only in a disposable fixture.
- [ ] Megazords compares the actual repositories without modifying either.
- [ ] ActionRunner path traversal, symlink, protected-path, approval, duplicate-target, and rollback tests pass.
- [ ] Rollback failure is surfaced explicitly; no all-or-nothing or power-loss guarantee is claimed.
- [ ] Provider credential isolation, custom-provider environment names, endpoint restrictions, proxy/TLS isolation, and HTTP 402/429 handling pass regression tests.
- [ ] Model Lab manual workflow is tested only with explicitly selected providers and bounded target counts; no automatic paid calls.
- [ ] Usage Meter output contains no API keys, authorization headers, or raw provider error bodies.
- [ ] README, user guide, scope, package metadata, and release notes agree.
- [ ] Package version, changelog, license, and release artifacts are verified before tagging.
- [ ] At least one developer unfamiliar with the repository completes installation and a basic workflow.

## Verified capabilities and limitations

| Area | Current claim |
|---|---|
| Blacksmith | Read-only scan by default; one bounded missing-.gitignore repair |
| Megazords | Heuristic local repository comparison; no integration or merge |
| ActionRunner | Dry-run default, exact-path approvals, repair-branch gate, preflight, snapshot rollback |
| Rollback | Restores bytes and file permissions when target paths remain safe; reports rollback failure |
| TestForge | Discovery is metadata-only; target-code execution is blocked pending OS isolation |
| Providers | Explicit routing, credential isolation, no automatic retry/fallback |
| Model Lab | Small deterministic response-contract suite; not a leaderboard |
| Usage Meter | Aggregate OpenRouter key-budget snapshot and sanitized evaluation summary |

## Verification record

Record the exact commit SHA, CI run IDs, cross-platform matrix, functional-smoke artifact, and any manual checks here after the release branch's final CI completes. Do not reuse evidence from an earlier commit as proof for a later release candidate.

**No release tag is authorized by this document.**
