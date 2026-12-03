# ARK Cognition × RepoForge SWING

SWING is RepoForge's user-facing repository engineering workflow. It assesses a
repository, proposes bounded safe repairs, and adds an explain-back checkpoint.
The older Blacksmith scanner remains an internal compatibility implementation;
new CLI usage is `repoforge swing`.

## Two measurement tracks

### Human cognition (ARK)

ARK records independent attempts, explain-backs, confidence and 1/3/7-day recall
practice in a local ledger. These are behavioural learning signals, not an
intelligence or medical score.

### AI capability (ARK)

ARK's `AICapabilityTracker` records human-reviewed benchmark outcomes for an
exact provider/model version. It reports a difficulty-weighted score and a
provisional level only after at least five evaluations. It does not claim to know
the model's training data or hidden learning state. See
[`AI_CAPABILITY.md`](https://github.com/Gitcoder12/ARK/blob/main/docs/AI_CAPABILITY.md).

## Workflow

1. Run `repoforge swing .` to inspect the repository and generate a transparent
   before/after RepoRank and repair plan.
2. Read `swing_checkpoint` in the report. It contains task-specific explain-back
   prompts and file/diff verification steps.
3. Inspect the actual changes and explain the important decisions in your own words.
4. Record the outcome in ARK's local cognition ledger, then revisit it after 1, 3
   and 7 days.
5. Evaluate AI models on a fixed, versioned benchmark suite and record results
   with `AICapabilityTracker` if model comparisons are needed.

SWING does not block work, call a model, or invent a brain-rot score. AI assistance
is not treated as failure. The goal is useful execution plus retained human
understanding.

## Programmatic use

```python
from repoforge.swing import Swing

report = Swing("./your-repository").run()
print(report["swing_checkpoint"])
```

The ARK hand-off is optional and uses a small protocol; RepoForge does not require
ARK as a runtime dependency.
