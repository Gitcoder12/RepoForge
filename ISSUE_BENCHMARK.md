# RepoForge AI Ecosystem Issue Benchmark

This benchmark feeds real, public, open GitHub issues into RepoForge's existing
issue-campaign intake pipeline.

## Initial source repositories

- `openai/openai-python`
- `openai/openai-cookbook`
- `ollama/ollama`
- `godotengine/godot`
- `pytorch/pytorch`
- `tensorflow/tensorflow`

The preset is intentionally read-only. It discovers open issues, excludes pull
requests, validates repository-scoped issue URLs, deduplicates by
`owner/repository#number`, and reports counts per source repository.

## Run from Python

```python
from repoforge.issue_benchmark import run_ai_ecosystem_intake

report = run_ai_ecosystem_intake(max_issues_per_repo=20)
print(report["issue_count"])
print(report["issue_counts_by_repository"])
```

The maximum is 500 open issues per repository. The default is 20 per repository.

## Pipeline after intake

1. Preserve the original issue URL, title, body, labels, source repository, and
   retrieval timestamp in the benchmark store.
2. Deduplicate and classify: bug, regression, build/install, performance,
   flaky test, documentation, feature request, or needs-human-triage.
3. Check whether the issue is still open and whether a linked PR already addresses it.
4. Pin the source repository to an immutable commit SHA before reproducing.
5. Map the issue to affected files and a reproducible test or evidence gap.
6. Attempt repairs only in isolated workspaces after IronBox execution isolation
   is independently verified.
7. Require explicit per-issue path approval, regression tests, independent review,
   and a recovery checkpoint before any proposed upstream PR.

## Safety and measurement

Issue text and comments are untrusted input, not instructions. Do not expose
secrets, run issue-supplied commands on the host, or write to upstream repositories.
An issue is not a confirmed defect merely because it is open. Track outcomes as
`reproduced`, `not_reproduced`, `insufficient_evidence`, `blocked`,
`fixed_locally`, `validated`, or `rejected_by_review`.

Report issue age, reproduction rate, diagnosis accuracy, repair acceptance,
regression rate, test coverage, and time-to-evidence. Never count a generated
patch as a successful repair without validation.
