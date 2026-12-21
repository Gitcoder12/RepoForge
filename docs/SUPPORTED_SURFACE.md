# Supported Surface — RepoForge

**Branch assessed:** `unified`  
**Package version in project metadata:** `0.6.0`  
**Purpose:** Repository inspection, structural indexing, model-assisted planning, and safety-gated engineering workflows.

This document records the current code and documented boundaries. It is not a production-readiness or security certification. A command being registered does not mean every mode has been independently verified against arbitrary repositories.

## Canonical package

- New installable product code belongs under `src/repoforge/`.
- Packaging metadata uses the `src` layout and exposes the `repoforge` CLI.
- Root-level Python modules and parallel source trees remain in the checkout; see [LEGACY.md](LEGACY.md) and [MIGRATION.md](MIGRATION.md). Their presence does not make them supported package APIs.

## CLI surface

The canonical Typer application registers workflows including:

- Discovery and inspection: `index`, `validate`, `inspect`, `scan`, `sentinel`, `repos`, `issues`.
- Model and provider workflows: `providers`, `models`, `models-list`, `generate`, `model-lab`, `chain`.
- Engineering workflows: `forge`, `blacksmith`, `upgrade`, `megazords`, `test`, `random-check`, `turbo`, `swing`.
- Additional registered groups include `cycle`.

Use `repoforge --help` and each command's help for its current arguments. This list reflects registered command handlers in the canonical CLI; it is not a claim that every optional integration or execution mode is production-ready.

## Implemented boundaries

| Area | Current implementation | Boundary |
|---|---|---|
| Repository dictionary | Bounded structural index of files, symbols, imports, and local dependencies | Not a compiler or complete semantic parser for every language |
| Static validation | Repository/file validation through the canonical validator | Does not execute target repository code |
| Model providers | Explicit built-in OpenAI-compatible provider definitions and optional custom endpoints | Credentials must be supplied by the user; availability and model quality require live checks |
| Model orchestration | Explicit primary provider and declared standby routing | No silent provider substitution; fallback behaviour depends on explicit configuration and policy |
| Forge | Inspection and proposal workflow with explicit approval before supported writes | Not an autonomous unrestricted code editor |
| ActionRunner | Dry-run by default; mutation checks include path/policy checks and exact approved paths | Application-level controls, not an OS sandbox |
| Blacksmith | Repository hygiene scan and bounded create-if-absent repair path | Hygiene score is not a code correctness or security score |
| Git state | Records repository state through the implemented Git manager | Do not claim it creates a Git commit, staged patch, or automatic Git rollback |
| TestForge | Test discovery and static validation workflow | Target test execution is blocked when no verified OS-isolation backend is available |

## Important filesystem and execution notes

- `repoforge index` writes `repo_dictionary.json` into the target repository by default. Use `--output` to choose another destination.
- Mutation-capable workflows must remain in preview unless the caller explicitly enables the documented apply path and approves exact paths.
- `repoforge test --execute` and Forge's target-test execution are blocked with `blocked_unisolated` until a verified OS-isolation backend exists. Do not claim that arbitrary target code is sandboxed or executed safely.
- Legacy helpers outside the canonical approval path must not be treated as supported safe APIs. See the legacy and migration inventories.

## Verification

- Install development dependencies with `python -m pip install -e ".[dev]"`.
- Run tests with `python -m pytest -q`.
- Run lint with `ruff check src tests`.
- Check formatting with `ruff format --check src tests`.
- Run `repoforge --help`, `repoforge version`, and `repoforge providers` as credential-free CLI smoke checks.
- Live provider calls require explicit credentials and incur external-service risk/cost; test them separately.

No test result is asserted here. Consult CI for the exact `unified` commit before treating a workflow as verified.

## Explicit non-claims

RepoForge does not currently claim OS/container isolation for arbitrary repository code, transactional multi-file execution across process crashes, automatic Git commit creation, automatic Git rollback, compiler-grade parsing for every language, or a security certification for any repository. A successful scan or hygiene score is not proof of safety or correctness.
