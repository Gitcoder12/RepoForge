# ARK Cognition × RepoForge Blacksmith

RepoForge Blacksmith remains the repository inspection and bounded-repair engine.
ARK Cognition adds the human learning loop around its output.

## What happens

1. Blacksmith inspects a repository and computes a transparent before/after RepoRank.
2. Blacksmith emits a `cognition_checkpoint` with explain-back prompts and concrete verification steps.
3. The operator checks the actual files and Git diff, then explains the result in their own words.
4. The reviewed outcome can be recorded in ARK's local cognition ledger for 1/3/7-day retrieval practice.

The checkpoint does not block work, call a model, or invent a cognitive score. It does
not treat AI use as failure. Its purpose is to make sure the operator can explain and
verify AI-assisted work.

## Programmatic ARK hand-off

Install ARK in the same Python environment, then:

```python
from ark.cognition import CognitionTracker
from repoforge.blacksmith import Blacksmith
from repoforge.cognition import record_blacksmith_learning

report = Blacksmith("./your-repository").run()
tracker = CognitionTracker()
record_blacksmith_learning(
    report,
    tracker,
    attempted_independently=True,  # set this honestly after the task
    explanation="Describe what Blacksmith found and why the repair is safe.",
    confidence=4,
)
```

The adapter uses a small protocol rather than adding ARK as a mandatory RepoForge
dependency. The two projects remain independently installable.
