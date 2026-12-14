# RepoForge Example Catalogue

> Purpose: reproducible demonstrations of what the current RepoForge checkout can do.
> Each entry distinguishes implemented behaviour from a proposed or blocked workflow.
> Use disposable repositories; never start with a valuable working tree.

## Status vocabulary

- **Verified in repository evidence:** backed by a current test, source path or linked CI record.
- **Runnable example:** command/script is documented; run it against the current checkout before claiming success.
- **Blocked:** intentionally unavailable under current safety constraints.
- **Planned:** not implemented; do not present as a capability.

## Example index

| ID | Scenario | Expected behaviour | Status |
|---|---|---|---|
| RF-01 | Install and inspect CLI | Install editable package; show registered commands | Runnable example |
| RF-02 | Blacksmith repository scan | Produce bounded repository hygiene/inventory findings | Implemented CLI; run locally |
| RF-03 | RepoDictionary indexing | Build structural file/symbol/import context | Implemented component; verify current command |
| RF-04 | Forge plan-only workflow | Inspect and produce a plan without writing target files | Implemented; default is non-mutating |
| RF-05 | Approved single-file write | Preview first; write only after exact path approval | Runnable example in [DEMOS.md](DEMOS.md) |
| RF-06 | Reject unapproved apply | Attempted apply without exact approval is blocked | Policy behaviour; add/retain regression test |
| RF-07 | Reject unsafe target | Dirty/protected/path-traversal targets are rejected by policy | Policy behaviour; exercise with disposable fixtures |
| RF-08 | Test discovery | Discover candidate test commands and return a plan | Implemented; does not execute target code |
| RF-09 | Validator test request | `run_tests=True` returns `blocked_unisolated` without verified isolation | Blocked by design |
| RF-10 | Optional model provider | Use an explicitly installed and configured supported provider | Optional; provider credentials/config required |
| RF-11 | Optional RAG service | Launch the optional RAG MCP entry point when its extra is installed | Optional |
| RF-12 | Standalone Warden / Crucible | Invoke only through their actual supported module interfaces | Standalone; not a Forge stage by assumption |
| RF-13 | Cross-repository autonomous repair | Automatically chain multiple repositories and execute their tests | Planned / not supported as a complete workflow |

## RF-01 — Install and inspect

From the repository root:

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
repoforge --help
repoforge version
```

Expected: package installs and CLI help/version commands return successfully. Record Python version and
command output when using this as evidence.

## RF-02 — Inspect a disposable repository

```bash
repoforge blacksmith PATH_TO_DISPOSABLE_REPOSITORY
```

Expected: a bounded inspection report. Record scan limits, skipped paths and warnings; a partial scan
must not be described as a complete repository audit.

## RF-03 — Forge plan-only

```bash
repoforge forge PATH_TO_DISPOSABLE_REPOSITORY "Inspect the repository and propose prioritized improvements"
```

Expected: findings/proposed plan with no target mutation when apply is not requested. Compare the
target's Git status before and after to prove it remained unchanged.

## RF-04 — Explicit approved-write demonstration

Follow [DEMOS.md](DEMOS.md). It creates a disposable Git repository, previews a single create action,
then approves one exact relative path. Inspect the resulting diff and Git status. Do not substitute
a real working repository.

## RF-05 — Test discovery versus execution

```bash
repoforge test PATH_TO_DISPOSABLE_REPOSITORY
repoforge validate PATH_TO_DISPOSABLE_REPOSITORY
```

Expected: test discovery/planning and available validation. Do not interpret discovered commands as
executed tests. Validator test execution remains blocked without a verified OS-isolated runner.

## Evidence record for every example

For each execution, capture:

- RepoForge commit SHA and Python version.
- OS and disposable target repository identifier.
- Exact command and configuration.
- Exit code and concise stdout/stderr.
- Before/after Git status and diff when mutation is involved.
- Test assertions and expected-versus-actual result.
- Whether the scenario was verified, partially verified or blocked.

Never turn an example's expected output into a claim that it has already been executed.
