# RepoForge — File Index

A short navigation map of the canonical product surface. This is not an exhaustive tracked-file inventory and does not certify every listed component.

## Start here

- `README.md` — overview, installation, commands, boundaries
- `START_HERE.md` — first-run guide and package ownership
- `docs/SUPPORTED_SURFACE.md` — current supported behaviour and non-claims
- `docs/OPERATION_GATES.md` — approval, policy, and stop contract
- `docs/architecture/PYTHON_LAYOUT.md` — functional Python layout and import audit
- `docs/LEGACY.md` — root and parallel-tree inventory
- `docs/MIGRATION.md` — staged migration plan
- `docs/project/` — dated status snapshots, progress estimates and append-only work history
- `docs/architecture/MODEL_AUDIT_ROUTER.md` — independent review and evidence protocol
- `README_LEGACY_2026-12-06.md` — archived, non-authoritative historical README
- `CHANGELOG.md` — version and change history, where maintained

## Canonical package

- `src/repoforge/cli.py` — canonical Typer CLI
- `src/repoforge/forge.py` — Forge workflow
- `src/repoforge/action_runner.py` — guarded file-action execution
- `src/repoforge/policy.py` — mutation policy checks
- `src/repoforge/dictionary.py` — bounded structural repository index
- `src/repoforge/providers/` — provider adapters and routing
- `src/repoforge/security/` — package security controls
- `src/repoforge/validator.py` and `src/repoforge/testing.py` — validation and test workflow boundaries

## Engineering support

- `tests/` — unit, security, and integration-oriented tests
- `scripts/integration/` — explicit provider and workflow smoke scripts
- `.github/workflows/` — CI and scheduled/manual workflows
- `configs/` — non-secret example configuration

Older root modules and parallel source trees are documented in [LEGACY.md](docs/LEGACY.md). New installable product code belongs in `src/repoforge/`.
