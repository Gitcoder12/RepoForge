# Performance-first model routing

## Decision contract

The selector has NO cost fields, budget tracker, reservations, or spend-based fallback.
Cost and token usage may be recorded by a separate telemetry component, but they cannot
influence model selection.

Models are configured with exact provider/model identifiers. A candidate is eligible
only when this project's benchmark harness has produced a task-specific result with
enough samples and it meets the task's minimum quality and reliability thresholds.
Missing or insufficient evidence is not treated as a good score.

## Benchmark evidence

Each record contains quality, reliability, p50/p95 latency, sample count, suite version,
measurement timestamp, task-specific metrics, and safety-monitor compatibility.
Do not use vendor intelligence labels or advertised capability scores as benchmark data.

## Routing policy

- Interactive/realtime: eligible fast models; minimize measured p95 latency after
  quality and reliability gates pass.
- Coding: compare mid and deep using coding benchmark outcomes; complexity affects
  candidate preference, not a hard-coded intelligence score.
- Architecture, planning, debugging, research: compare deep and mid, prioritizing
  measured quality, reliability, then p95 latency.
- Final quality gate: use an eligible review model and exclude the producer model
  when producer identity is supplied. Never silently bypass the gate.
- Provider/model failure fallback belongs in the execution layer and must re-check
  eligibility; it is not a budget fallback.

## Project-specific evaluation

- RepoForge-specific suite should score code generation acceptance, test pass rate, debugging/repair success, repository-context accuracy, patch quality, regression rate, and end-to-end completion time.
- Keep task suites separate (feature implementation, bug repair, refactor, tests, repository Q&A) so aggregate scores cannot hide weak domains.

## Operational safeguards

- Use repeated runs and retain distributions; averages alone hide tail latency.
- Version benchmark suites and retain timestamps/sample counts for reproducibility.
- Re-evaluate on a rolling window to detect degradation; withdraw candidates whose
  thresholds fail.
- Keep cost reporting in an independent observer so it cannot alter routing.
- Selection is advisory until the runtime invokes the selected provider/model and
  validates its output. It does not replace human review or safety controls.
