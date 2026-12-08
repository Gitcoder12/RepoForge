# ARK × RepoForge Integration

This directory is the shared integration contract area. Keep every file that defines
the ARK–RepoForge handoff, shared records, compatibility rules, fixtures, and protocol
notes here. The same contract files are mirrored in both repositories.

## Ownership boundary

- **RepoForge owns execution:** repository discovery, isolated repair workspace, branch
  and path policy, proposed diff, validation orchestration, and draft pull request.
- **ARK owns evaluation:** independent model/agent evaluation, adversarial review,
  governance checks, measured outcomes, and evidence provenance.
- **Neither system inherits the other's authority:** ARK cannot write to target
  repositories; RepoForge cannot turn model catalogue metadata into an ARK safety verdict.

## Shared contract

- `repair-manifest.schema.json` defines the versioned handoff record.
- RepoForge creates a manifest after a repair candidate and its evidence are assembled.
- ARK attaches evaluation evidence against the exact manifest and candidate diff hash.
- Results are linked by immutable IDs and commit/diff hashes, not mutable display names.

## Safety invariants

1. Original/default branches remain read-only.
2. All candidate writes are isolated to a dedicated repair branch and workspace.
3. Untrusted tests require a disposable sandbox; a Git branch is not a sandbox.
4. ARK evaluation is read-only with respect to the target repository.
5. Unknown evidence remains unknown; discovery is not verification.
6. No automatic merge, force-push, reset, clean, or policy bypass.
7. Human approval is required for the exact path set and final merge.

## Compatibility and change control

- Contract version uses `major.minor`; incompatible field/meaning changes require a
  major version increment.
- Additive optional fields may use a minor increment.
- Keep this directory mirrored in both repositories in the same change series.
- Update the schema, fixtures, contract tests, and both repository integration notes
  together. Do not declare the bridge operational until both sides pass CI against the
  same contract version.

## Current implementation status

**Contract foundation only.** This directory establishes the shared protocol and schema.
It does not yet implement a live cross-repository API, event bus, automatic manifest
exchange, sandbox, or end-to-end orchestration. Those are gated on contract tests,
security review, and verified component compatibility.
