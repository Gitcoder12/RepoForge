# Changelog

All notable changes to RepoForge are recorded here. Entries describe the current working branch and do not imply a published package release.

## [Unreleased] — RepoForge Omega stabilization

### Added
- Bounded repository inspection and structural indexing through RepoDictionary.
- Blacksmith hygiene scans and a narrowly scoped create-only `.gitignore` repair path.
- Forge scan, strategy, proposal, approval, apply, validation, and checkpoint workflow.
- Explicit model/provider selection and manual-only Model Lab experiments.
- Regression coverage for path traversal, symlink escapes, protected paths, duplicate targets, and malformed repair scopes.
- Evidence-based release-readiness and failure registers.

### Safety and reliability
- `ActionRunner.run()` defaults to `dry_run=True`.
- Real writes require explicit opt-in, exact approved paths, and a clean Git worktree; deletion requires separate approval.
- The runner preflights the batch and attempts to restore file snapshots after caught write failures.
- TestForge and Validator fail closed with `blocked_unisolated` when asked to execute target-repository tests without a verified OS-isolation backend.
- Provider routing does not silently substitute an unrequested model/provider.

### Known limitations
- No verified OS sandbox for untrusted target-repository execution.
- Application-level rollback is not a crash-proof filesystem transaction.
- Heuristic hygiene scores are not proof of code quality or security.
- Arbitrary semantic repair success and autonomous repository merging are not established.
- Live provider inference and fresh external-user acceptance remain release gates.

## Package and release identity

- Package metadata currently reports version `0.6.0` in `pyproject.toml`.
- `0.6.0` is development metadata, not evidence of a published release.
- RepoForge Omega 1.0.0 has not been tagged or published.
- Do not publish or tag 1.0.0 until the acceptance gates in [Release Readiness](docs/RELEASE_READINESS.md) are satisfied on one exact commit.
