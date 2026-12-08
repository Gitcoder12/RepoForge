# GEB-inspired repository intelligence

RepoForge adopts three conceptual lenses inspired by Gödel, Escher, Bach:

- **Gödel:** make analysis boundaries explicit. A report only describes the
  graph and evidence supplied to it; absence of a finding is not proof of
  correctness or security.
- **Escher:** detect recursive structure and dependency cycles, then ask
  whether they are intentional, bounded and understood.
- **Bach:** identify structural patterns such as high fan-in, which can signal
  coupling and broad change impact without automatically being defects.

## Implementation

The src/repoforge/intelligence/geb.py module exposes
analyze_dependency_graph(mapping). It is deterministic, read-only and
operates on an already extracted directed graph. It does not scan or import
target code, run tests, alter files, or authorize actions.

## Safety and interpretation

- A dependency cycle is a review signal, not necessarily a bug.
- High fan-in is a coupling signal, not a quality score.
- The graph may be incomplete or inaccurate; callers must preserve extraction
  provenance and repository revision.
- No result from this module is a formal proof, security certification or
  permission to execute a repair.

## Integration sequence

1. Keep graph extraction in the existing scanner/intelligence pipeline.
2. Feed the extracted graph to this analyzer as an additional advisory pass.
3. Surface findings alongside existing evidence and confidence metadata.
4. Keep all proposed repairs behind the existing approval and validation gates.
5. Add measured benchmarks before enabling it by default in the CLI.

This first slice intentionally avoids changing the pipeline contract until
unit tests and a representative repository benchmark establish correctness,
runtime cost and usefulness.


## Tile-and-domino verification contract

Treat each module as a **tile** and each module-to-module handoff as a
**domino connection**. A tile is not complete merely because it imports or
passes its isolated unit tests.

### Tile checks (component-level)

For every changed component, record:
- its responsibility and explicit non-goals;
- accepted inputs, emitted outputs and error behavior;
- dependencies, side effects and permission boundary;
- unit tests for normal, empty, malformed and boundary inputs;
- deterministic behavior where determinism is promised;
- measured runtime and memory cost for performance-sensitive paths.

### Domino checks (connection-level)

For every adjacent pair in an execution path, verify:
- the producer's output satisfies the consumer's input contract;
- evidence, provenance, revision IDs and failure states survive the handoff;
- errors stop or safely route the chain instead of being silently swallowed;
- retries are bounded and do not duplicate unsafe side effects;
- approval, validation and rollback boundaries remain intact.

### Full-chain gates

1. Run component tests for every changed tile.
2. Run contract tests for every changed connection.
3. Run the end-to-end path from input through final validation/checkpoint.
4. Inject failures at each boundary and verify fail-closed behavior and recovery.
5. Compare runtime and memory against a recorded baseline.
6. Repeat after fixes; do not mark the chain green until all required checks pass.

A failure in one tile blocks dependent dominoes. Report the first failing stage,
downstream stages skipped, evidence and exact revision. Do not hide a partial
pass behind an overall success label.

### Safety invariants

- ARK's advisory reasoning layer must not bypass ALLOW/BLOCK/REPLAN.
- RepoForge repairs remain subject to existing approval, validator and
  checkpoint/recovery controls.
- No analyzer finding, empty report or passing test suite is a formal proof,
  security certification or blanket authorization.
- Keep this verification contract advisory until concrete integration tests
  prove each connection; do not wire speculative cross-repository execution.
