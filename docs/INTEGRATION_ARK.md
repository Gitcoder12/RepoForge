# RepoForge ↔ ARK integration

RepoForge and ARK remain independent packages. This adapter implements the
public `ark-repoforge` JSON contract without importing ARK internals.

## Workflow

1. ARK serializes a campaign plan using its integration adapter.
2. The caller passes that JSON-compatible request to
   `validate_ark_request()`.
3. RepoForge evaluates only the requested registered modes against an
   explicitly supplied synthetic fixture using `evaluate_ark_request()`.
4. RepoForge returns a versioned result envelope carrying the original
   `request_id`, which ARK can correlate with its campaign.

## Boundaries

- Contract version: `1.0`.
- No network transport is implemented here.
- No repository code is executed and no files are modified.
- Non-synthetic fixtures, unknown modes, mismatched divisions, unsupported
  versions, and execution requests other than `plan_only` fail closed.
- The adapter is not a security certification; a `clear` fixture result means
  only that the supplied fixture contained no matching events.
