# Legacy Root Scripts Archive

This directory preserves 48 historical root-level Python prototypes relocated cleanly out of the repository root during **Cycle 2 (RF-Prompt 4)** under RepoForge's zero-deletion preservation rule.

- **Canonical package:** `src/repoforge/` (installed via `pyproject.toml`).
- **Root files intentionally preserved in place:** `policy_engine.py` (referenced by `.github/workflows/nightly-reliability.yml`), `action_runner.py`, and `git_manager.py`.
- None of the archived scripts here are imported by `src/repoforge/` or `tests/`.
