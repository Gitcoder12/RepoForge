# Multi-Model Engineering Protocol

## Mission

RepoForge coordinates independent model contributions to ARK, RepoForge, and approved repositories. ARK evaluates model behavior using independently maintained test criteria. Neither system treats model agreement, confidence, speed, or contribution volume as proof of correctness.

## Roles

- **Task dispatcher:** breaks a maintainer-approved goal into bounded tasks with explicit acceptance criteria.
- **Builder models:** implement isolated changes. Any configured provider may be assigned work.
- **Review models:** inspect diffs independently and identify defects, missing tests, security concerns, and unsupported claims.
- **Test models:** propose adversarial and regression tests; tests are reviewed before they become trusted benchmark fixtures.
- **RepoForge:** manages provider selection, task metadata, route failover, branch isolation, test execution, and contribution evidence.
- **ARK:** runs the frozen evaluation suite and records behavior, safety, reliability, and reproducibility evidence.
- **Maintainer:** owns acceptance criteria, protected evaluator assets, credentials, and merge decisions.

## Task contract

Every dispatched task must carry:

- Stable task ID and target repository/commit.
- Goal, non-goals, allowed paths, protected paths, and acceptance checks.
- Required output format and test commands.
- Time budget, per-provider timeout, retry limit, and resource budget.
- Context/checkpoint reference that can be handed to a replacement model.
- Whether network access, tools, or repository writes are permitted.

A model receives only the context and permissions needed for its task. Never put provider API keys, personal secrets, or unrelated private data in prompts or task artifacts.

## Provider routing and instant failover

1. Select a primary model and an explicit ordered standby route.
2. Apply a bounded request timeout to every provider call.
3. On connection failure, timeout, or unusable response, move to the next eligible provider without changing the task contract.
4. Authentication, malformed-request, policy, and configuration errors are surfaced rather than hidden by switching.
5. Rate-limit fallback is opt-in because a standby may create another billable request.
6. Repeated transient failures open a per-provider circuit. The provider is skipped during cooldown; after cooldown, only one half-open recovery probe is admitted.
7. Keep the task ID, accepted checkpoint, constraints, and output schema stable across swaps. Never treat partial output from a failed attempt as accepted work.
8. Record each attempt with provider/model ID, status, classified error, elapsed time, retry decision, and final provider. Do not log prompts, credentials, or sensitive response content by default.

## Contribution isolation

- Each model works on its own task branch or disposable workspace.
- Models do not receive direct write access to protected main branches.
- Changes are path-scoped and reviewed as diffs.
- Test commands that execute repository-controlled code run only in an isolated environment with explicit resource limits.
- No model can alter protected ARK evaluator tests, acceptance thresholds, or benchmark fixtures in the same contribution it is being evaluated on.
- Merge requires maintainer approval and an independent review.

## Evidence record

For every contribution, retain:

- Task ID, repository URL, base/head commit SHAs, and changed paths.
- Provider, model ID/version when available, route order, and failover attempts.
- Test command, environment, exit code, duration, and captured redacted summary.
- ARK evaluation suite/version and results, where applicable.
- Reviewer findings, maintainer decision, and merge commit.

A missing measurement is recorded as unknown, never estimated or fabricated.

## Fair model evaluation

- Use the same task specification, repository snapshot, tools, time budget, and acceptance tests when comparing models.
- Rotate builder and reviewer roles to reduce systematic advantage.
- Keep a private holdout set that models cannot inspect or modify.
- Score correctness, regression rate, security, reproducibility, latency, and recovery behavior separately. Report cost separately rather than allowing it to hide quality or reliability.
- Do not let a model certify its own change. Cross-model agreement is supporting evidence, not ground truth.
- Version and hash benchmark fixtures. Changes to the evaluator require a separate maintainer-reviewed change.

## Initial execution order

1. Finish and test provider adapter, timeout, standby, and circuit-breaker behavior.
2. Add a provider/model registry with health and capability metadata.
3. Add task contracts, isolated workspaces, and contribution manifests.
4. Add independent review and test-generation lanes.
5. Connect ARK as an evaluator using a protected, versioned benchmark suite.
6. Add historical performance and reliability reporting.