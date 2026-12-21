# RepoForge Legacy Migration Plan

This plan moves toward one canonical installable package without breaking existing imports, scripts, or workflows. The target is `src/repoforge/`; this is a staged plan, not authorization to move or delete every listed file.

## Non-negotiable safeguards

- Work only on the `unified` branch under the current repository policy.
- Do not move files until import, test, script, packaging, workflow, and documentation references have been inventoried.
- Do not create duplicate implementations to make the tree look organized.
- Preserve public compatibility paths with thin re-exports only when a real consumer needs them.
- Do not expose legacy mutation helpers as safe APIs unless they pass the canonical policy and path checks.
- Run focused tests, the complete test suite, lint, format checks, clean editable installation, and CLI smoke checks after each migration group.

## Migration phases

### Phase 0 — Establish the baseline

1. Record the exact commit and tracked-file inventory.
2. Search imports and dynamic imports for every root-level module and parallel source tree.
3. Check `pyproject.toml`, `setup.py`, console entry points, scripts, workflows, tests, and documentation links.
4. Record which paths are packaged, test-only, script-only, or unreferenced.
5. Capture a clean-install and CLI baseline before moving anything.

### Phase 1 — Classify, do not move

Group each candidate as one of:
- active canonical implementation;
- compatibility API with known consumers;
- command-line or integration script;
- test fixture or development utility;
- duplicate implementation;
- unreferenced historical file;
- unresolved.

Update [LEGACY.md](LEGACY.md) with evidence and the classification. Unknown paths stay unresolved.

### Phase 2 — Consolidate by responsibility

For each verified duplicate group:
1. Select the canonical implementation under `src/repoforge/`.
2. Add regression tests for the canonical behaviour.
3. If needed, replace the old import path with a minimal compatibility re-export.
4. Update all internal imports, entry points, scripts, workflows, and docs.
5. Verify that installed-package imports work outside the repository root.

Do not move unrelated files in the same change.

### Phase 3 — Retire confirmed obsolete paths

A path may be removed only when:
- no supported internal or external references remain, or a documented deprecation path exists;
- tests cover the replacement;
- package discovery no longer includes the obsolete implementation;
- documentation and workflows use the canonical path;
- clean installation and CLI smoke checks pass.

Use Git's rename/delete history rather than copying files and leaving two active versions. Keep no duplicate backup tree in the package.

### Phase 4 — Verify the canonical product

At minimum, verify:

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
ruff check src tests
ruff format --check src tests
repoforge --help
repoforge version
repoforge providers
```

Record the exact commit and results. Live provider checks are separate and require explicit credentials. Target-repository test execution remains blocked until verified OS isolation is implemented.

## Candidate inventory

The root-level Python paths and parallel trees are enumerated in [LEGACY.md](LEGACY.md). This migration plan deliberately does not prescribe one-to-one moves: path names alone do not establish responsibility or safe equivalence.
