# RepoForge Potential Engine

A bounded, read-only discovery scan that answers: what does this repository demonstrably contain, what engineering capabilities appear missing, and which extensions are plausible next?

## Run

After installing the package:

```bash
repoforge-potential . --output .repoforge/potential.json
```

## Output

- Inventory: file counts, language signals, manifests, tests, docs, CI and Python import counts.
- Signals: common engineering foundations observed by deterministic checks.
- Opportunities: evidence-linked near-term and extended candidates with rationale and verification suggestions.
- Limits and unknowns: explicit file/byte caps, truncation, skipped files, and non-execution guarantees.

## Interpretation

This is not an absolute maximum-capacity score. It does not execute target code, install dependencies, run tests, build artifacts, inspect runtime behavior, or infer user demand. A missing signal is a candidate for review, not proof of a defect. Near-term means likely compatible with the observed repository structure; extended means design review is needed; frontier work requires separate requirements and experiments.

The scanner is intentionally separate from UpgradeForge and Blacksmith: it discovers potential, while those tools can later turn approved opportunities into bounded plans.
