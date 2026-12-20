# RepoForge cycle registry

## Branch contract

- Integration branch: `cycle`
- Base: `main`
- Cycle sequence: C1 core wiring → C2 providers/external I/O → C3 safety/execution → C4 tests/CLI/docs.
- One final PR: `cycle → main`; no per-fix PRs.
- Do not advance a cycle until its tests, lint, and CI checks pass.

## Closed-PR harvest — C1 review

The closed-PR inventory contains 134 PRs: 76 merged and 58 closed without merge. All 58 unmerged PRs were screened by title/body and changed-file metadata. The following core-adjacent candidates received diff/review inspection:

| PR | Verdict | Evidence / reason |
|---:|---|---|
| #147 | DUPLICATE | Head is current `main`; cycle was created from that same mainline, so the sync changes are already included. |
| #145 | SKIP | One Ruff-format-only assertion change; Codex review could not complete due usage limits. Mainline CI is green, so no behavioral value to harvest. |
| #127 | SKIP | Closed explicitly as superseded by `unified`; usage-monitor work is outside C1 and would require a separate current-mainline review. |
| #118 | DUPLICATE | Mainline comparison shows no commits ahead; Sarvam provider/credential changes are already represented in current main. |
| #116 | SKIP | Owner marked the useful portions superseded by #119; review also recorded unresolved P1/P2 concerns. |
| #114 | SKIP | Explicitly superseded by #119; review found an unblocked Validator execution path and a false-success exit-code path. |
| #103 | SKIP | Adds a separate scan command, but current CLI already exposes Blacksmith. Review identified a malformed JSON newline issue in its report writer. |
| #96 | PARTIAL / DEFER | Makefile discovery is useful, but review identified unbounded read allocation, makefile precedence, target-specific assignment, and regex-complexity issues. Revisit only with those defects fixed. |
| #39 | DUPLICATE | Old Forge implementation (224 lines) is superseded by the current 497-line `src/repoforge/forge.py`, already exposed by the current CLI. |
| #38 | DUPLICATE | Same stale Forge base plus old execution-profile code; current main has newer consolidated implementations. |
| #101 | DEFER | Provider resilience feature is outside C1; review and compatibility assessment belong in C2. |
| #67 | DEFER | Microsoft Foundry adapter is outside the requested provider set for C1; evaluate in C2. |
| #16 | DEFER | Old provider/failover and platform blueprint branch is stale; re-evaluate only against C2 contracts. |
| Other unmerged closed PRs | DEFER / SKIP | Changed-file inventory reviewed; unrelated feature work is outside C1. No blind cherry-picks. |

No closed PR was cherry-picked blindly. Open PRs #137–#150 remain untouched; they are not closed-PR harvest candidates and will be reviewed for overlap before C2/C3 work.

## C1 — Core wiring

### Scope
- Expose ROTATE, REVOLVE, SWEEP, CYCLE, and RECYCLE through `repoforge cycle`.
- Keep Forge, Blacksmith, and RepoDictionary on the existing package CLI.
- Enable CI on the long-lived `cycle` branch.
- Add command-level regression coverage and user documentation.

### File dispositions

- TOUCHED: `.github/workflows/ci.yml`, `src/repoforge/cli.py`, `src/repoforge/cycle_cli.py`, `tests/test_cycle_cli.py`, `tests/test_package.py`, `README.md`, `PROJECT_STATUS.md`, `cycles/REGISTRY.md`, `cycles/INVENTORY.md`.
- VERIFIED: `pyproject.toml`, `src/repoforge/__main__.py`, `src/repoforge/forge.py`, `src/repoforge/blacksmith.py`, `src/repoforge/dictionary.py`, `src/repoforge/iteration.py`, `tests/test_iteration.py`, `tests/test_forge.py`, `tests/test_dictionary.py`.
- DEFER: every remaining tracked file is assigned to C2, C3, or C4 in `cycles/INVENTORY.md`, with its reason.

### Verification gate

- `pytest -q`
- `ruff check src/repoforge tests`
- `ruff format --check src/repoforge tests`
- Installed CLI smoke: `repoforge --help`, `repoforge cycle --help`, and each five subcommands.
- GitHub Actions must pass on the latest `cycle` commit before C1 is accepted.

### Current state

Implementation is committed to `cycle`; automated verification is pending. Do not mark C1 complete until the exact CI run and all command checks are green.
