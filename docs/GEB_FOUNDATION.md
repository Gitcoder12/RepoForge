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
