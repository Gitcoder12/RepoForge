# RepoForge execution profiles

## Fastest-safe default

`adaptive` is the default. It deterministically selects the shortest permitted profile using declared task complexity, urgency, and final-review status.

| Task declaration | Resolved profile | Budget |
|---|---|---|
| Complexity 1–2 | Turbo | 1 minute, 0 iterations |
| Complexity 3 | Quick | 3 minutes, 0 iterations |
| Complexity 4–5 | Deep | 45 minutes, up to 3 iterations |
| Realtime, non-final | Turbo | 1 minute, 0 iterations |
| Final review | Deep | 45 minutes, up to 3 iterations |

Turbo is restricted to non-final tasks of complexity 1 or 2. It is a bounded workflow profile, not permission to skip validation or safety controls.

## CLI

```bash
# Default adaptive selection
repoforge profile

# Fastest permitted mode for a small task
repoforge profile --complexity 1

# Explicit standard pass
repoforge profile --mode standard

# Thorough final review
repoforge profile --final-review --complexity 2

# Realtime task
repoforge profile --urgency realtime --complexity 3

# Stop after planning; no patch stage
repoforge profile --mode deep --stop-after plan --evolution E3
```

The command prints a JSON execution contract. It does not execute target code, apply patches, or bypass approval policy.

## Workflow stages

1. `inspect` — establish repository baseline.
2. `plan` — produce prioritized improvement plan.
3. `patch` — perform only changes authorized by existing policy.
4. `validate` — run permitted validation.
5. `iterate` — begin another bounded improvement cycle.
6. `release_ready` — prepare final report and handoff.

A stop point is inclusive. User-supplied time and iteration budgets may reduce, never expand, profile limits.

## Evolution levels

- `E0` Discover — inventory only.
- `E1` Stabilize — bounded bug, test and reliability fixes.
- `E2` Improve — security, maintainability, documentation and test coverage.
- `E3` Optimize — measured performance and architecture optimization.
- `E4` Evolve — major proposals; proposal-first and human-approved.

Evolution level is independent of speed mode and does not require changes.

## Operational boundary

Speed mode does not select a model, guarantee quality, authorize repository writes, or provide a sandbox. Model selection must separately satisfy empirical quality/reliability thresholds. Every patch still requires existing path-scoped approval and validation controls.
