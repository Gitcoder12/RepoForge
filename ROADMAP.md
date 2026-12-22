# RepoForge Engineering Roadmap

**Snapshot:** 2026-12-23  
**Status:** Research/development prototype; not a stable release. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for the detailed source-review and safety inventory.

This roadmap is intentionally ordered around reducing risk and making the canonical package easier to trust. A roadmap item is a target, not a shipped capability.

## P0 — Establish one trustworthy package boundary

- [ ] Build a complete import/reference inventory for root-level and parallel legacy modules.
- [ ] Migrate only modules with verified consumers into `src/repoforge/`; retire dead prototypes only after tests prove they are unused.
- [ ] Verify clean editable and wheel installs, CLI entry points, and supported Python versions from a clean environment.
- [ ] Keep CI, package metadata, README commands and the canonical package tree synchronized.

## P1 — Make mutation approval immutable and recoverable

- [ ] Make every public mutation API dry-run by default.
- [ ] Bind approval to a proposal digest, base Git SHA, exact paths and expected prior file hashes.
- [ ] Recheck path policy and file hashes immediately before each write; reject symlink and sensitive-path escapes.
- [ ] Make multi-file application atomic where possible; otherwise emit an explicit recovery manifest for partial failure.
- [ ] Keep target-repository test execution blocked until a real OS-level sandbox is implemented and independently tested.

## P2 — Clarify the core engineering loop

- [ ] Define typed scan, score, proposal, apply, validation and checkpoint-manifest contracts.
- [ ] Keep scan, score and proposal generation read-only and deterministic.
- [ ] Distinguish a recorded Git baseline SHA from a commit, checkpoint or rollback.
- [ ] Report incomplete scans, skipped validators and partial results explicitly.

## P3 — Evidence, performance and extensibility

- [ ] Add reproducible benchmarks with checked-in configurations, seeds, raw results and exact commit IDs.
- [ ] Label RepoRank as a hygiene heuristic and Validator as limited static analysis—not security certification.
- [ ] Keep provider routing, memory, RAG, multi-agent orchestration and experimental features behind explicit optional boundaries.
- [ ] Require every plugin to declare dependencies and filesystem, network and process permissions.

## Definition of done

A milestone is complete only when its implementation, tests, documentation and CI evidence agree on the exact commit. No feature is considered shipped because it appears in this roadmap.
