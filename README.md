# RepoForge

**A local CLI for repository inspection, bounded engineering proposals and controlled validation.**

RepoForge helps developers inspect a codebase, discover tests, generate reviewable proposals and apply explicitly approved file changes.

## Quick start

Requires Python 3.10+.

```powershell
git clone https://github.com/Gitcoder12/RepoForge.git
cd RepoForge
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
repoforge --help
```

## First inspection

These commands inspect a target repository and do not run its tests:

```powershell
repoforge blacksmith ..\ARK
repoforge validate ..\ARK
repoforge test ..\ARK
```

Preview a proposal without applying changes:

```powershell
repoforge forge ..\ARK "Review the repository and suggest the three highest-priority improvements"
```

Run RepoForge's own tests:

```powershell
python -m pytest -q
```

## Core capabilities

- **Blacksmith:** repository hygiene inventory and evidence-based score.
- **RepoDictionary:** bounded source structure and symbol index.
- **Validator:** selected static checks and syntax validation.
- **TestForge:** test-command discovery and opt-in execution.
- **Forge:** model-assisted proposals with explicit path approval.
- **Model Lab:** small, user-selected endpoint comparisons.

## Safety boundaries

- Forge previews by default; applying changes requires explicit approval.
- `repoforge index` writes an index file to the target repository unless an alternate output is supplied.
- Test execution runs repository-controlled code and is **not OS-sandboxed**. Do not execute tests from untrusted repositories.
- Blacksmith's score measures repository hygiene signals; it is not a code-quality or security certification.
- Legacy helpers outside `src/repoforge/` are not covered by the canonical mutation policy.

## Current verification

- Package version: **0.6.0**.
- Main-branch CI: [latest verified run](https://github.com/Gitcoder12/RepoForge/actions/runs/48949763518).
- CI passed installation, lint, formatting, unit tests and CLI checks on Python 3.10–3.13.
- Repository-repair success rate, false-positive rate and rollback correctness remain **not measured**.

## Documentation

- [Start here](START_HERE.md) — canonical source map.
- [Safety and engineering status](PROJECT_STATUS.md) — detailed implementation boundaries and open risks.
- [Portfolio benchmark dashboard](docs/PORTFOLIO_BENCHMARKS.md) — evidence-backed project results.
- [Development log](docs/DEVELOPMENT_LOG.md) — dated project history.
- [Demos](docs/DEMOS.md) — reproducible workflows.

**Design principle:** inspect first, propose second, apply only with explicit approval.
