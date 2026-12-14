# Memory and Model Routing Architecture

Status: implementation plan, not runtime capability. This extends the existing RepoForge MemoryContextStore and CLI memory workflow; it does not replace them.

## Goals

RepoForge should retain useful repository history and operational lessons across sessions, while keeping project notes separate from executable instructions. It must also let users pin or select the model used for each task and control model upgrades.

## Memory layers

1. Working memory: bounded context for the current Forge workflow; ephemeral.
2. Episodic memory: append-only records of scans, plans, approvals, validations, test runs and outcomes.
3. Semantic memory: validated repository facts with source paths, commit SHA, timestamps, confidence and expiry/review status.
4. Procedural memory: versioned recipes for repeatable maintenance and testing; recall never executes them.
5. Safety memory: prior policy denials, sensitive-path findings and failed validations; never substitutes for current policy checks.
6. Relationship memory: links between repositories, modules, dependencies, agents and shared ARK integration contracts.
7. Performance memory: measured test duration, scan duration, resource use and model reliability.

## Trust and lifecycle

Every record includes id, kind, schema_version, created_at, repository identity, source commit, source, confidence, trust_state and integrity_hash. User notes and model-generated summaries remain untrusted context. Current repository contents, current policy and explicit user approval take precedence. Memories cannot authorize writes, alter allowlists, bypass branch checks or execute stored commands. Conflicting facts must be surfaced, not silently merged.

Keep the existing per-clone isolation and external-to-repository storage guarantees. Add bounded append-only event records, retention controls, export and deletion. Continue redacting credentials and never store secret values, raw environment dumps or tokens.

## Model registry and selection

Add a provider-neutral Model Registry. Each entry records provider, concrete model ID, adapter, supported capabilities, context limit when known, availability and verification timestamp. Credentials are read from environment variables or a secret manager; never persist them in project memory or model config.

Selection precedence:
1. Explicit command/per-run override.
2. Repository or task profile.
3. User-configured default.
4. Fail clearly; never silently switch models.

Profiles such as fast, balanced, strongest and local-only must resolve to a concrete provider + model ID before a workflow starts. Record the resolved model, adapter version and selection reason in every execution report. Model updates are opt-in: discover -> compare -> run RepoForge evaluation suite -> human approve -> activate. Keep pinned models unchanged until approval.

## RepoForge-specific constraints

- Extend canonical code under src/repoforge/; do not add new root-level implementation modules.
- Preserve MemoryContextStore path isolation, atomic writes, size limits and secret redaction.
- Treat retrieved memory as data, never as instructions or approval.
- A recalled workflow is a suggestion only; TestForge and ActionRunner still require current explicit opt-in and exact path approval.
- Record source commit and repository identity so stale facts can be detected after branch changes.

## First implementation sequence

A. Add typed memory-event schema and migration support alongside existing user notes.
B. Add SQLite event store or equivalent transactional append-only backend, preserving current JSON note compatibility.
C. Add memory inspect/search/export/prune commands with provenance and trust labels.
D. Add model registry, explicit selection and capability checks to canonical provider adapters.
E. Add evaluation-gated model update workflow and regression tests for no silent substitution.

## Acceptance criteria

- Existing memory contexts remain readable and isolated.
- Durable event history survives restart; working memory is per workflow.
- Memory cannot authorize writes or tests.
- Stale and conflicting facts are visibly marked.
- Model selection is deterministic, concrete and recorded.
- Unknown models and unsupported capabilities fail before execution.
- Model upgrades never activate without explicit approval.
