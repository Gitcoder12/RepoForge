# RepoForge Blueprints

This directory records real, source-backed software engineering practices that can improve RepoForge. It is a design reference, not a claim that every control is already implemented.

## Admission rules

Every blueprint must identify:
- A primary source (standard, official documentation, or reproducible engineering practice).
- The threat or failure mode being addressed.
- The boundary between automated checks and human decisions.
- A measurable acceptance test.
- Operational cost, limitations and rollback behavior.

## Evidence labels

- **Established practice** — supported by a standard or official operational guidance.
- **Research finding** — published research requiring applicability review.
- **Observed implementation** — documented practice in a real system.
- **Hypothesis** — unverified idea; must not be described as implemented.

## Current blueprint

- [Secure repair pipeline](secure-repair-pipeline.md)

## Non-goals

- No executing untrusted repository code on the host.
- No treating syntax validation as proof that tests passed.
- No automatic merge or destructive repair without explicit policy and approval.
- No claims of sandbox isolation until the isolation backend is implemented and tested.

## Promotion gate

A blueprint becomes implementation work only after threat modelling, a bounded prototype, adversarial tests, and proof that the change does not weaken fail-closed behavior.
