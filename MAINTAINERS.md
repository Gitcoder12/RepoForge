# Maintainers

## Lead Maintainer

- **Satvik Dharavath** (`@Gitcoder12`) — Creator, architecture, governance & release authority.

## Stewardship Rules

1. **Explicit merge authority:** Green CI checks are evidence, never automatic merge authorization. Every pull request requires explicit maintainer approval before merge.
2. **Integrity-critical review:** Changes to governance, policy, sandboxing, plan digests, audit chains, registry provenance, or `integrations/ark-x-repoforge/` schemas require passing unit/security tests, `ruff`, and `mypy`.
3. **Shared contract sync:** `ROADMAP.md`, `FAILURES.md`, `docs/PROMPT_LIBRARY_TRUST_BOUNDARY.md`, and `integrations/ark-x-repoforge/*.schema.json` must remain synchronized across `Gitcoder12/ARK` and `Gitcoder12/RepoForge`.
4. **Honesty over hype:** Never mark a roadmap item complete or publish a capability claim without a reproducible command, artifact, or explicit limitation disclosure.

See [SECURITY.md](SECURITY.md) for vulnerability disclosure and [.github/CODEOWNERS](.github/CODEOWNERS) for file ownership.
