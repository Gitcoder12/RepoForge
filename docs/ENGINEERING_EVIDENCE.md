# RepoForge — Engineering Evidence Snapshot

> Snapshot date: 2026-12-24  
> Scope: public repository tree and GitHub Actions metadata inspected for this snapshot.  
> Branch measured: `unified` at `673abf72d0ee56cd9ef2d67125aa2c838acd0363`.

This file records observable repository facts. File counts are not test counts, and CI results apply only to the exact commit and workflow linked below.

## Repository shape

| Measure | Observed |
|---|---:|
| Tracked files | 562 |
| Python files (all paths) | 352 |
| Python files under `src/` | 165 |
| Python test modules under `tests/` | 111 |
| Markdown files | 145 |
| Markdown files under `docs/` | 108 |
| YAML files | 24 |
| GitHub Actions workflow files | 22 |
| Loose root-level Python files | 54 |

The 54 loose root-level Python files and parallel legacy source trees are a known maintainability risk. The canonical installable product package is `src/repoforge/`. These legacy paths must be import/dependency-audited before any move or deletion; this snapshot does not imply they are safe to remove.

These are Git tree counts, not LOC, test-case counts, coverage, or quality scores.

## Verification evidence

| Branch / commit | Check | Observed result |
|---|---|---|
| `unified` / `673abf72` | [CI](https://github.com/Gitcoder12/RepoForge/actions/runs/50999345844) | Cancelled during integration-triggered run; not a pass |
| `unified` / `673abf72` | [Extended Test Matrix](https://github.com/Gitcoder12/RepoForge/actions/runs/50999345816) | Cancelled; not a pass |
| `main` / `78b3a424` | [Nightly Reliability](https://github.com/Gitcoder12/RepoForge/actions/runs/51502679304) | Passed |
| `main` / `78b3a424` | [Model Radar](https://github.com/Gitcoder12/RepoForge/actions/runs/51522381995) | Failed |
| `feature/repopattern` / `cd2e2024` | [CI](https://github.com/Gitcoder12/RepoForge/actions/runs/51385831754) | Cancelled |
| `feature/repopattern` / `c6fa434a` | [CI](https://github.com/Gitcoder12/RepoForge/actions/runs/51385635743) | Failed |

PR [#152](https://github.com/Gitcoder12/RepoForge/pull/152) adds RepoPattern and targets `unified`; it remains a draft. Its own description says local tests were not run in that review session. Do not describe the feature as independently validated or merged.

## Branch integration state

- GitHub default branch: `main`.
- `unified` is 331 commits ahead of `main`; `main` has 2 commits absent from `unified`.
- The two main-only commits are:
  - [73c904d1](https://github.com/Gitcoder12/RepoForge/commit/73c904d1b3692e69597fca467c1b7ee786561bb6) — scanner process/delete-call detection and security regression tests.
  - [78b3a424](https://github.com/Gitcoder12/RepoForge/commit/78b3a42492ca7e31ccbea2f2e6115a2df39d51c8) — atomic approved file modifications and regression tests.
- Open PRs at snapshot time: #126 (unified integration), #151 (advisory LangFix/research resources), #152 (RepoPattern).
- PR #126 is reported as merge-conflicted/dirty. The two main-only commits must be preserved and reconciled before integration.

## Product scope and limits

RepoForge is an AI-assisted repository inspection and safety-gated engineering prototype. Read-only inspection and proposal are the default. A subprocess timeout is not a sandbox. Running tests or other commands from an untrusted target repository requires a verified OS-level isolation boundary; do not claim that arbitrary target code is safely sandboxed. Hygiene scores are heuristics, not semantic code-quality or security certifications.

## Reproduction

From a clean checkout of the intended commit:

```powershell
python -m pip install -e ".[dev]"
repoforge --help
pytest -q
ruff check src/repoforge tests
ruff format --check src/repoforge tests
```

Run target-repository commands only when the repository is trusted and the execution boundary is understood. Record the commit SHA, Python version, dependency versions, command, exit code, and raw test output whenever refreshing this snapshot.

## Evidence policy

1. Never report file counts as test counts or code-quality scores.
2. Link every CI claim to its exact workflow run and commit.
3. Separate static inspection, unit tests, external-repository tests, model-provider calls, and sandbox validation.
4. Do not claim arbitrary-repository safety, rollback correctness, or repair success without reproducible tests and retained evidence.
5. Do not delete or move legacy modules until imports, scripts, tests, and external usage have been audited.
