# Reviewer Request and Solution Intake

## Goal

Capture the information maintainers and reviewers need to converge on a successful
solution before RepoForge or ARK proposes code changes. The request is structured,
traceable, and evidence-oriented; it is not an approval to mutate a repository.

## Required input

- Problem title and requesting person/team.
- Goal: what should become true?
- Expected outcome: observable result, not a proposed implementation.
- Acceptance criteria: testable conditions that define success.

## Helpful context

- Current behaviour and why it is insufficient.
- Constraints: APIs, compatibility, performance, security, licensing, platform, and scope.
- Environment: OS, runtime, dependency versions, configuration.
- Reproduction steps and smallest failing example.
- Logs, screenshots, issue/PR links, benchmark data, and other evidence.
- Risk level and affected users/systems.

Never ask reviewers to paste secrets, access tokens, private keys, or personal data.
Evidence links must be permission-checked before retrieval.

## Review lifecycle

1. OPEN — request captured; missing information remains explicit.
2. CLARIFICATION_NEEDED — reviewer asks precise questions.
3. OPEN — requester supplies answers or requested evidence.
4. ACCEPTED — scope and success criteria are agreed; this is not code approval.
5. RESOLVED — outcome is verified and the requester/reviewer confirms closure.
6. DECLINED — request is out of scope or rejected with a recorded reason.

Reviewer responses retain identity, timestamp, requested changes, and evidence refs.
Disagreement is preserved; RepoForge must not silently collapse conflicting feedback.

## Solution protocol

- Summarize reviewer intent and acceptance criteria back to the requester.
- Identify contradictions, missing evidence, and assumptions.
- Propose at least one solution and explain trade-offs.
- Map each acceptance criterion to a test or observable verification.
- Request clarification when success cannot be measured.
- Only then create a repair plan on a dedicated `repoforge/repair/<task>` branch.
- Reviewer feedback never overrides protected-path policies or grants merge permission.

## Safety invariants

- Target original/default branches remain read-only.
- No code mutation is triggered by intake or a reviewer response.
- Human approval is required for the exact proposed path set before writes.
- Untrusted tests run in a disposable sandbox.
- No automatic PR merge or approval.
- Preserve all feedback, decisions, evidence provenance, and final validation results.

## Current implementation scope

`repoforge.reviewer_intake` provides validated request and response data structures,
status transitions, evidence references, and serialization.
`repoforge.reviewer_store` adds local SQLite persistence, schema-version metadata,
duplicate protection, status filtering, and optimistic concurrency. This is local
persistence only: GitHub issue/PR sync, notifications, identity/permission verification,
and end-to-end workflow orchestration remain unimplemented.

The shared ARK × RepoForge protocol files are maintained in
[`integrations/ark-x-repoforge/`](../integrations/ark-x-repoforge/). Reviewer feedback
remains advisory evidence and never authorizes code writes or merges.
