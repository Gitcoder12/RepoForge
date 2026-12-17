# Multi-Method Repair Engine

## Status

**Implemented as a planning MVP.** This feature registers specialized repair strategies,
selects strategies from normalized defect categories, and composes candidates as
independent, sequential, or hybrid plans. It does not yet generate patches, edit files,
install dependencies, or execute repository-controlled commands.

## Initial strategy catalogue

| Strategy | Defect categories | Default risk |
|---|---|---|
| Precision Repair | bug, logic_error, small_fix | Low |
| Dependency Repair | dependency, package_conflict, missing_package, version_conflict | Medium |
| Test-Guided Repair | regression, flaky_test, unknown_failure, test_failure | Medium |
| Security Repair | security, injection, secret_exposure, unsafe_execution, vulnerability | High |
| Structural Repair | architecture, circular_dependency, module_boundary, maintainability | High |
| Reconstruction | unrecoverable_component, obsolete_component, broken_subsystem | High |

The catalogue is intentionally conservative. A scanner must normalize findings into
`Defect` records; an unrecognized category remains unresolved rather than receiving
a guessed repair method.

## Composition rules

- **Independent:** compare alternatives separately; do not merge their patches.
- **Sequential:** default when scopes overlap or are unknown.
- **Hybrid:** allowed only when every candidate has an explicit, non-overlapping path
  scope. Integration and full validation are still required.

High-risk strategies are withheld unless the caller explicitly sets
`allow_high_risk=True`. Even then, the candidate remains approval-gated.

A plan's `ready` flag means every supplied defect has an eligible strategy and no
strategy was withheld. It does **not** mean a human approved the plan, that patches
exist, or that execution is authorized. `allow_high_risk=True` only includes high-risk
candidates in the plan; it does not satisfy their approval requirement.

## Python API

```python
from repoforge.repair_methods import Defect, RepairPlanner

plan = RepairPlanner().plan([
    Defect("BUG-1", "bug", "Incorrect boundary condition", ("src/math.py",)),
    Defect("DEP-1", "version_conflict", "Conflicting dependency pins", ("pyproject.toml",)),
])

print(plan.to_dict())
```

## Input and composition guarantees

- Defect categories are trimmed and case-folded before strategy lookup.
- Defect path scopes must be immutable tuples of repository-relative strings. Windows
  drive/UNC paths, traversal, alternate data streams, reserved names, ambiguous trailing
  dots/spaces, null bytes, and duplicate normalized paths are rejected.
- Backslash separators are normalized to forward slashes before planning.
- Strategy categories and risk labels are normalized; malformed registry descriptors,
  non-boolean planner controls, and non-Defect planner inputs are rejected explicitly.
- Hybrid composition requires every candidate to have an explicit path scope. Scopes
  are compared case-insensitively and parent/child path scopes conflict, so a directory
  scope cannot be treated as independent from a file below it.
- Callers can disable hybrid composition even when scopes appear disjoint.

## Input and composition guarantees

- Defect categories are trimmed and case-folded before strategy lookup.
- Defect path scopes must be immutable tuples of repository-relative strings. Windows
  drive/UNC paths, traversal, alternate data streams, reserved names, ambiguous trailing
  dots/spaces, null bytes, and duplicate normalized paths are rejected.
- Backslash separators are normalized to forward slashes before planning.
- Strategy categories and risk labels are normalized; malformed registry descriptors,
  non-boolean planner controls, and non-Defect planner inputs are rejected explicitly.
- Hybrid composition requires every candidate to have an explicit path scope. Scopes
  are compared case-insensitively and parent/child path scopes conflict, so a directory
  scope cannot be treated as independent from a file below it.
- Callers can disable hybrid composition even when scopes appear disjoint.

## Safety boundaries and known limitations

1. Plans are recommendations, not proof that a repair is correct.
2. Defect categories are supplied by callers; current Forge scanners are not yet wired
   to normalize every finding into this schema.
3. Strategy descriptors do not contain executable patch logic.
4. Hybrid planning uses declared path scopes, not semantic conflict analysis or dependency-graph analysis.
5. There is no automatic rollback or transactional multi-file patch application here.
6. High-risk strategies require explicit opt-in and human approval.
7. TestForge execution is not an OS sandbox; never execute untrusted repository tests
   until real isolation is provided.

## Verification

Run:

```bash
python -m pytest tests/test_repair_methods.py -q
python -m pytest -q
ruff check src/repoforge/repair_methods.py tests/test_repair_methods.py
```

Record the exact commit and CI run before treating results as verified.
