# Operation Warning and Stop Contract

This document defines the required behaviour for model-assisted repository operations.

## Decision states

- **ALLOW:** all policy checks pass and the action is within approved scope.
- **WARN:** a risk or uncertainty needs explicit resolution. No mutation or execution proceeds while a blocking warning is open.
- **STOP:** any model or deterministic control identifies a credible safety, integrity, permission or data-loss concern. Pause the operation immediately.
- **BLOCK:** policy denies the operation. A model cannot override the block.

## Model warning handling

1. Every model can emit a structured warning with severity, evidence, affected paths/actions, confidence and recommended mitigation.
2. One STOP is sufficient to pause the pipeline; consensus is not required.
3. Warnings are deduplicated but never discarded. Conflicting model opinions are recorded.
4. The policy engine—not a voting model—decides whether a warning is resolved.
5. Unknown risk, missing provenance, scope expansion, dirty/protected branch, failed validation or unapproved execution defaults to BLOCK.
6. Only a human can approve a high-risk exception, and only for exact paths/actions with an expiry. Safety-critical blocks are not waivable by a model.

## Required sequence

Inventory → classify risk → plan → model review → policy gate → explicit approval → validation → apply → post-check → evidence ledger.

A failed post-check stops further writes and enters recovery. No destructive cleanup, force push, hard reset or broad rollback is implicit.

## Swap/failover

A model timeout or provider failure may trigger a swap only before a side effect begins, or after the current operation is safely paused. The replacement model receives the same bounded task, context digest and policy constraints. It does not inherit approval authority. Record both model identities, trigger, latency and handoff. Never retry a partially applied mutation blindly.

## Current implementation boundary

The canonical package contains policy checks and a guarded ActionRunner. The ActionRunner defaults to dry-run; a non-dry-run write requires the policy checks to pass and exact approved paths. The Forge workflow also requires its explicit apply/approval path. These are application-level controls, not an operating-system security boundary.

Target-repository test execution is currently blocked when a verified OS-isolation backend is unavailable. Do not describe the sequence above as proof that arbitrary target code is isolated or safe to execute. The current validation workflow is static unless and until the isolation requirement is implemented and verified.

The Git manager's saved state is not a promise that a Git commit, staged patch, or automatic Git rollback has been created. Distinguish file-action recovery from Git history management.

See [SUPPORTED_SURFACE.md](SUPPORTED_SURFACE.md) for the current capability boundary and [MIGRATION.md](MIGRATION.md) for legacy-path safeguards.
