# RepoForge Omega — Engineering Benchmark Summary

> Evidence snapshot: 2026-12-14. This is an evidence ledger, not a performance leaderboard.

## Verified CI evidence

| Check | Result | Evidence |
|---|---|---|
| Editable install | Passed | [CI run #47424634007](https://github.com/Gitcoder12/RepoForge/actions/runs/47424634007) |
| Python compatibility matrix | Python 3.10, 3.11, 3.12, 3.13 passed | Same CI run |
| Ruff lint | Passed | Same CI run |
| Ruff format | Passed | Same CI run |
| CLI smoke checks | Passed, including `repoforge --help` | Same CI run |
| Test count in linked run | Not stated in the current evidence snapshot | Do not infer a count |

## Engineering performance — not yet measured

| Metric | Status | Required benchmark |
|---|---|---|
| Scan throughput | Not measured | Fixed repository corpus; files/second and wall time |
| Peak memory | Not measured | Same corpus; process peak RSS |
| Repair acceptance rate | Not measured | Human-reviewed proposed changes and accepted/rejected counts |
| Regression rate | Not measured | Run target project checks before and after an approved change |
| False-positive rate | Not measured | Labelled findings reviewed by maintainers |
| Rollback correctness | Not measured | Fault injection at each write/validation stage and byte-level comparison |
| Arbitrary-repository success | Not established | Diverse, pinned repository corpus with reproducible outcomes |

## Safety and execution constraints

- TestForge currently discovers test commands but does not execute target repository code because a verified OS-isolated runner is not available.
- A timeout or subprocess wrapper is not a sandbox.
- RepoRank is a hygiene heuristic based on signals; it is not semantic code quality or a security certification.
- A successful CI matrix verifies the tested commit and workflow, not autonomous repair quality or production readiness.

## Reproduction and reporting gate

For every future benchmark, retain the exact commit SHA, OS, CPU/RAM, Python version, dependency lock, repository corpus, command, configuration, repetitions, raw output and correctness checks. Publish medians and p95 where meaningful. Never replace missing measurements with zero or estimates.
