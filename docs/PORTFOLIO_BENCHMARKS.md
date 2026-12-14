# Portfolio engineering evidence

**Purpose:** a short, recruiter-facing view of demonstrated engineering work. This page reports evidence, not a universal portfolio score.

## Featured projects

| Project | What it demonstrates | Current evidence | What is not yet measured |
|---|---|---|---|
| [ARK](https://github.com/Gitcoder12/ARK) | AI-agent safety research, controlled simulation, runtime monitoring and capability limits. | [Main CI](https://github.com/Gitcoder12/ARK/actions/runs/48949767561) passed lint, compilation and test jobs on the merged privilege-limiter implementation. | Independent research replication, multi-seed benchmark variance, hosted-model evaluation and real-world safety. |
| [RepoForge](https://github.com/Gitcoder12/RepoForge) | Python CLI, repository inspection, approval-gated mutation and validation workflows. | [Main CI](https://github.com/Gitcoder12/RepoForge/actions/runs/48949763518) passed install, lint, format, tests and CLI checks on Python 3.10–3.13. | Repair success rate, scan throughput, false-positive rate, rollback correctness and performance at scale. |
| [TokenBurst](https://github.com/Gitcoder12/TokenBurst) | Tokenization/inference performance engineering. | Historical README performance claims exist. | Independent reproduction with reference-equivalent output, disclosed hardware and raw measurements. |

## How to read the evidence

- **CI passed** means the linked workflow completed its configured checks on that commit. It is not a performance benchmark.
- **Not measured** means no reproducible result is currently published. It does not mean zero or failure.
- No aggregate score is calculated from stars, commits, lines of code, PR counts or test counts.
- Private repositories are not presented as publicly inspectable evidence.

## Benchmark standard

Before publishing a performance or quality result, retain:

1. Full commit SHA and exact command.
2. OS, CPU, RAM/GPU, runtime and dependency versions.
3. Fixed workload, input size, configuration and seed.
4. Warm-up, repetition count, median and p95/variance where appropriate.
5. Correctness checks and baseline/reference output.
6. Raw machine-readable results and a link to the CI run or artifact.
7. Limitations and failed runs.

## Next measurements

- **ARK:** success rate, hazard violations, intervention rate and variance across independent seeds; separately record model-provider experiments.
- **RepoForge:** scan throughput, proposal acceptance, regression rate, false positives and recovery correctness on a fixed repository suite.
- **TokenBurst:** reproduce throughput and latency against a reference implementation with equivalent tokenization semantics.

## Full repository directory

The wider repository list is maintained separately and is **not a leaderboard**: [Portfolio repository inventory](PORTFOLIO_CATALOG.md).

Update this page only when a result has a pinned commit and inspectable evidence. Preserve superseded results rather than silently replacing them.
