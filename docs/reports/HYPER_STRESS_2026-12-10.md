# Hyper Stress Lab — 2026-12-10

## Isolated 50k / 100k benchmark results

Environment: GitHub-hosted Linux x86_64, CPython 3.12.16. Each size ran in a separate Python process. Both runs completed with zero skipped files and no truncation.

| Metric | 50,000 files | 100,000 files |
|---|---:|---:|
| Indexed | 50,000 | 100,000 |
| Indexing time | 28.0790 s | 57.6119 s |
| Throughput | 1,780.69 files/s | 1,735.75 files/s |
| Process RSS before indexing | 24.9 MiB | 23.7 MiB |
| Peak process RSS | 359.7 MiB | 694.6 MiB |
| RSS after indexing | 327.7 MiB | 630.0 MiB |
| Python traced peak | 137.8 MiB | 275.5 MiB |
| Complete | yes | yes |

## Interpretation

- Doubling the indexed file count increased indexing time by about 2.05x.
- Throughput stayed within about 2.6%, so no material throughput collapse appeared at 100k.
- Peak RSS grew by about 1.93x; traced Python allocation grew by about 2.00x.
- The process retained substantial memory after indexing: approximately 327.7 MiB after 50k and 630.0 MiB after 100k.
- These are measured results for this synthetic workload and runner, not a claim about every repository shape.

## Follow-up engineering target

The indexer currently inventories candidate paths before applying the indexing cap. Therefore `max_files` should not be described as a bound on discovery memory. Next investigation: profile path discovery separately from file parsing and introduce a bounded/streaming discovery strategy only with regression tests for deterministic ordering, ignore rules, symlinks, and cap semantics.

## Reproducibility

- Workflow run (50k/100k isolated processes): https://github.com/Gitcoder12/RepoForge/actions/runs/48474025958
- Artifact: https://github.com/Gitcoder12/RepoForge/actions/runs/48474025958/artifacts/16366853615
- Workflow run (independent repeat): https://github.com/Gitcoder12/RepoForge/actions/runs/48473916789
- Artifact: https://github.com/Gitcoder12/RepoForge/actions/runs/48473916789/artifacts/16367572104
- Tested branch head: `e55d252e4cfb1fe79e82726e456268c09f706679`
- Note: benchmark JSON reports the checked-out PR merge commit SHA; workflow environment records the tested PR head SHA.
