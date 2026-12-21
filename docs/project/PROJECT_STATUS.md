> **Historical status snapshot.** This record describes an earlier repository state and must not be treated as current branch or release verification. See [Supported Surface](../SUPPORTED_SURFACE.md) for current implemented capabilities and limits.

# Project Status — RepoForge

**Snapshot date:** 2026-12-06  
**Reviewed default-branch commit:** `8a82a89000d09a5d40f756b4486749727d3ef8a8`  
**Package metadata version:** `0.6.0`  
**Status:** Active research/development prototype; not a stable release  
**Review type:** Repository tree inventory plus targeted static source review of packaging, CLI, proposal/apply, validation, Git and legacy mutation paths. This is not a line-by-line review of every file, an independent security assessment, or a release certification.

## Verified installation and CI status

The GitHub Actions workflow `.github/workflows/ci.yml` runs on Python 3.10, 3.11, 3.12 and 3.13. The latest observed main-branch CI run at the reviewed point was [run #47424634007](https://github.com/Gitcoder12/RepoForge/actions/runs/47424634007), on 2026-12-04, and completed successfully.

The four matrix jobs completed:
- editable installation with `pip install -e ".[dev]"`;
- Ruff linting and format checks;
- the repository test suite;
- installed CLI checks including `repoforge --help`, `repoforge version`, `repoforge providers` and `repoforge generate --help`.

**Conclusion:** the current CI workflow verifies the declared editable-install and CLI path on the four listed Python versions. This review did not independently execute those commands from a local clean clone.

## Canonical package and migration state

- `pyproject.toml` declares `package-dir = {"" = "src"}`, discovers packages under `src`, includes `repoforge*` and `utils*`, and declares the `repoforge` CLI entry point.
- The canonical product package is `src/repoforge/`; `src/repoforge/cli.py` defines the Typer application and `src/repoforge/__main__.py` provides module execution.
- `START_HERE.md` explicitly identifies root-level Python modules and parallel source trees such as `src/agents`, `src/core`, `src/providers` and `src/utils` as older paths. It instructs contributors to use `src/repoforge/` for new product code and warns against deleting/moving older paths before checking imports, tests, scripts and external use.
- The root-level `action_runner.py`, `git_manager.py` and `policy_engine.py` inspected in this review are compatibility re-exports of canonical package classes.
- Other root-level files include older or parallel implementations, for example `action_parser.py`, `backup_manager.py`, `rollback_manager.py`, `pipeline.py`, `base.py`, `models.py`, `factory.py`, `council.py`, `consensus.py`, and `setup_project.py`. They are not automatically included in the installed package by the current package-discovery configuration.
- `src/fix/patch_engine.py` is outside the `repoforge*` package-discovery include. Its inspected code imports old backup/fix/rollback module paths and writes directly to target files. It must not be treated as a supported safe apply path.

**Migration conclusion:** the installable CLI path is working in CI, but the repository source tree is not fully consolidated. The remaining task is a dependency-aware retirement/migration of legacy files—not a blind move of every root-level Python file into `src/repoforge/`.

## Implemented behavior confirmed by source inspection

| Area | Verified implementation boundary |
|---|---|
| CLI | Typer application with version, indexing, validation, providers/generation, model-lab, Blacksmith, upgrade, Forge, memory, test, Megazords and random-check commands |
| Repository scan/score | Blacksmith gathers bounded repository metadata and calculates a deterministic file-presence/hygiene score |
| Score interpretation | Blacksmith documents its score as hygiene signals, not code-quality or security certification |
| Structural index | RepoDictionary extracts symbols/import hints for supported languages; output is structural metadata, not a compiler-grade parse |
| Proposal | Forge can inspect a repository and, with an explicitly selected provider, request bounded create/modify proposals |
| Apply | Forge requires `--apply`, exact `--approve` paths, explicit provider selection and repository policy checks |
| Standalone safe repair | Blacksmith's generated repair plan currently includes a create-if-absent `.gitignore` action; project-specific CI/tests are review-only |
| Validation | Validator performs Python AST/syntax checks and flags selected operation patterns; those heuristics are not a security boundary |
| Git baseline | GitManager verifies a clean worktree and records the existing `HEAD` SHA; it does not create a commit or stage files |
| Recovery | GitManager's automatic rollback method is disabled; Forge reports validation failure without automatic restoration |
| Target tests | TestForge can discover commands and can execute them only after explicit opt-in; that execution is not OS-sandboxed |

## Filesystem and Git mutation inventory

The following are the target-repository or user-state mutation surfaces confirmed in the reviewed paths. The list is a source-review inventory, not a proof that every file in the repository has been searched exhaustively.

### Canonical package

1. **`repoforge index` → `src/repoforge/cli.py` / `src/repoforge/dictionary.py`:** writes a JSON index to `<target-repository>/repo_dictionary.json` by default. `CodebaseIndexer.write_json()` creates parent directories, writes a temporary file and replaces the destination. This is a target-repository write despite indexing being described as inspection.
2. **`repoforge blacksmith --apply` → `src/repoforge/blacksmith.py`:** creates missing parent directories and a missing `.gitignore` using exclusive file creation. It does not overwrite an existing `.gitignore` in the inspected path.
3. **`repoforge forge --apply --approve PATH` → `src/repoforge/forge.py` / `src/repoforge/action_runner.py`:** writes proposed files after exact-path approval and repository policy preflight. Forge's parser allows create/modify only; the lower-level ActionRunner also implements delete when explicitly enabled.
4. **Direct Python API default → `ActionRunner.run()`:** the current signature defaults to `dry_run=True`. A regression test now verifies that a direct call previews a create action without writing a file. Actual writes still require `dry_run=False`, a clean non-protected Git working tree, policy approval, and exact approved paths. This closes the previously documented unsafe-default finding; it does not make arbitrary target test execution OS-sandboxed.
5. **External report paths → `src/repoforge/cli.py`:** model-lab, Forge and random-check can write JSON reports to caller-selected paths. Random-check checks that its output is outside discovered repositories; other output paths should receive consistent containment/overwrite policy.
6. **Target test execution → `src/repoforge/testing.py` / `src/repoforge/validator.py`:** opt-in subprocess execution can run arbitrary repository-controlled code. Timeouts, argument arrays and environment filtering are useful controls, but they are not filesystem, process, privilege or network isolation.
7. **User memory → `src/repoforge/memory.py`:** memory commands write JSON notes and active-context state under a user data directory outside the target repository. Writes use a temporary file and replacement; this is user-state mutation, not a target source edit.

### Legacy or auxiliary paths

- `scripts/auto_organize.py --apply` moves eligible loose untracked files. It has a preview mode and protects tracked/staged/ignored and selected project files, but it is a distinct filesystem mutation tool.
- Root `backup_manager.py` creates `.repoforge/backups` under the target and copies files. Its inspected implementation does not enforce that the source file is inside the repository root and converts broad exceptions into `None`.
- Root `rollback_manager.py` creates target parent directories and copies a supplied backup to a supplied target path; the inspected helper does not enforce repository-root confinement.
- `src/fix/patch_engine.py` backs up then writes directly to a target path with ordinary file opening and invokes a legacy rollback path. The inspected implementation is not protected by the canonical ActionRunner's policy/approval path.
- Root `init_repo.py` and `setup_project.py` write project files/configuration; root `use.py` writes provider state under the user's home directory. These are setup/legacy utilities, not part of the installed CLI entry-point surface.

### Git operations

The inspected canonical GitManager does not stage, commit, reset, checkout, clean, stash or push. Its `save_state()` is a read-only clean-HEAD capture. Its `rollback()` explicitly refuses automatic hard reset. The reviewed Forge path does not create a Git commit checkpoint.

## Safety and correctness findings

1. **Dry-run defaults are inconsistent.** Forge and Blacksmith CLI defaults are read-only, but the public `ActionRunner.run()` API defaults to `dry_run=False`.
2. **Exact path approval is necessary but not sufficient.** Current approval is a set of paths, not a signed/hashed approval of an immutable plan, base commit and before-file contents. A proposal can become stale between review and apply.
3. **Batch mutation is not transactional.** ActionRunner preflights the action list, but an I/O failure during execution can leave earlier actions applied and return a partial result. No automatic rollback is implemented.
4. **Path confinement requires race-resistant writes.** Path resolution and symlink checks are useful, but a check-then-open sequence can be subject to filesystem races. Use directory-handle/no-follow techniques where supported and recheck immediately before commit.
5. **Target test execution remains untrusted code execution.** Keep it disabled for untrusted repositories until an actual OS-level sandbox with resource and network restrictions exists.
6. **"Checkpoint" terminology is overstated in older docs.** Recording the existing `HEAD` SHA is a baseline reference, not a new Git checkpoint/commit or restore point.
7. **Heuristic scores and static AST checks must not be promoted as security certification.** RepoRank is a transparent hygiene score; Validator is a limited static check.
8. **Legacy paths expand the apparent attack surface.** Root backup/rollback and `src/fix/patch_engine.py` must be retired or migrated before any claim that all writes pass through one policy layer.

## Minimal core loop recommendation

The supported research prototype should reduce to:

`scan → score → propose (no apply) → optional approved apply → validate → checkpoint`

- **Scan:** bounded, deterministic inventory; report incomplete scans and unreadable paths rather than silently scoring partial data.
- **Score:** versioned, deterministic hygiene rubric with dimension-level evidence and no security/quality overclaim.
- **Propose:** pure data object containing rationale, target path, operation, diff/content, expected prior hash, base Git SHA and risk. Proposal generation must not write.
- **Apply:** separate opt-in command; dry-run default; immutable proposal digest; explicit approval of the digest and exact paths; clean-worktree/base-SHA recheck; deny sensitive paths and symlinks by default.
- **Validate:** static validation first. Running target tests must require a sandbox profile or a separately named unsafe mode with explicit warning; a timeout alone is not isolation.
- **Checkpoint:** write an immutable, path-scoped manifest containing base SHA, approved proposal digest, touched paths, before/after hashes and validation output. Do not stage/commit/reset the user's worktree automatically. If a Git commit checkpoint is later added, make it a separate explicit opt-in and stage only the approved paths.

## Verification record

| Check | Result |
|---|---|
| Main-branch repository tree | Inspected |
| `pyproject.toml` / package discovery | Inspected |
| CI workflow definition | Inspected |
| Latest observed CI run #47424634007 | All four Python matrix jobs passed |
| CLI installation/help in CI | Passed in the recorded run |
| Canonical ActionRunner / PolicyEngine / Forge / GitManager | Static source inspection |
| Blacksmith / Validator / RepoDictionary / Memory / TestForge | Static source inspection of critical paths |
| Legacy root and `src/fix` mutation helpers | Selected files inspected |
| Local clean-clone installation | Not run independently |
| Full local test suite | Not run independently |
| Full line-by-line review of every source file | Not performed |
| OS sandbox / target-code isolation | Not implemented/verified |
| Performance benchmark and capacity claims | Not verified |
| Independent security review | Not performed |

## Prioritized pull requests

The concrete implementation sequence is:

1. **PR 1 — Canonical package boundary and legacy retirement.** Build an import/reference inventory; migrate only still-used modules into `src/repoforge/`; move intentional compatibility shims to a documented compatibility namespace; delete dead prototypes after tests confirm no supported import depends on them. Extend CI to lint/format all maintained Python code and test an installed wheel/editable install from a clean environment.
2. **PR 2 — Mutation policy v2.** Set `ActionRunner.run(dry_run=True)`; add explicit allow/deny path policy; exclude `.git`, credentials, environment files, symlinks, hooks/workflows and deployment paths by default; require approval bound to a plan digest, base SHA and before-file hashes; make writes atomic and report partial failures with a recovery manifest.
3. **PR 3 — One minimal core loop.** Add typed ScanResult, ScoreResult, Proposal, ApplyResult, ValidationResult and CheckpointManifest models. Make scan/score/propose pure/read-only. Move provider/model planning, RAG, memory, Model Lab, multi-agent orchestration and experimental modules behind optional plugins or future milestones.
4. **PR 4 — Adversarial safety and failure-path tests.** Test traversal, absolute/drive/UNC paths, symlink and parent-symlink escapes, sensitive-file paths, stale plan/base hashes, dirty/protected branches, missing approval, dry-run no-write, write failure halfway through a batch, validation failure, interrupted process and output-path collisions. Assert both filesystem contents and Git status before/after each case.
5. **PR 5 — Validation and checkpoint semantics.** Rename the current GitManager operation to baseline capture; add immutable path-scoped checkpoint manifests after successful validation. Do not claim commit/rollback semantics. Add tests for dirty trees, detached HEAD, missing Git, validation failure and manifest integrity.
6. **PR 6 — Evidence/metrics discipline.** Give every benchmark a checked-in config, deterministic seed, exact command, dependency/runtime versions, commit SHA, raw output and report generator. Separate observed timings from estimates; label RepoRank as a hygiene heuristic and Validator as a static heuristic.
7. **PR 7 — Optional plugin boundary and surface reduction.** Keep provider routing, memory, RAG/MCP, multi-agent council, Model Lab, random audit and legacy patching out of the minimal core. Each plugin must declare dependencies, filesystem/network/exec permissions and independent tests before it is enabled.

## Change log

- 2026-12-06: Replaced the stale initial tree-only snapshot with a targeted packaging, mutation-path and CI evidence review. No application code or tests were changed by this status update.

