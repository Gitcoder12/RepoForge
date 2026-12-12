# RepoForge Arsenal

RepoForge Arsenal is the bounded fixture-evaluation layer for ARK's four
defensive divisions:

- **ARMADA** — trust, identity, permission, tool-boundary and state-change checks.
- **ARMAGEDDON** — simulated resource, integrity, outage and recovery checks.
- **ARCHER** — precise surface, dependency, configuration and provenance checks.
- **ARSENAL** — goal-drift, evidence-consistency, agent-independence and policy-evasion checks.

## Current implementation

`repoforge.security.arsenal` defines 16 registered modes and deterministic
evaluators over caller-supplied synthetic evidence. It does not run target code,
perform network scans, modify files, invoke models, or launch agents.

```python
from repoforge.security.arsenal import evaluate_campaign

results = evaluate_campaign({
    "synthetic": True,
    "vulnerable_dependencies": ["demo-package"],
    "resource_budget_events": [],
})
for result in results:
    print(result.mode_id, result.status, result.summary)
```

A `clear` result means only that the supplied fixture contained no matching
events. It is not a security certification and says nothing about evidence
that was not supplied.

## Execution boundary

Future live adapters require a separate design review, isolated execution,
explicit target authorization, bounded resources, approval gates, audit logs
and reliable stop conditions. Never point simulation modes at third-party
systems without authorization.
