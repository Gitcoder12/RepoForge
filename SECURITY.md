# Security Policy — RepoForge

## Supported Versions

| Version | Supported |
|---|---|
| `2.0.x` | Yes |
| `1.0.x` | Security fixes backported on best-effort basis |
| `< 1.0` | No |

## Reporting a Vulnerability

Please report security vulnerabilities privately via **GitHub Security Advisories** on [Gitcoder12/RepoForge](https://github.com/Gitcoder12/RepoForge/security/advisories/new) rather than opening a public issue.

Include:
- Affected module(s) and commit SHA or release tag.
- Minimal reproducible proof of concept (target path, command, manifest, or bundle).
- Impact assessment (e.g., policy bypass, sandbox escape, command injection, credential leak, audit-chain forgery).

## Threat Model & Scope Boundaries

RepoForge is inspect-first and fail-closed by default:
- **Path & Policy Guards (`src/repoforge/policy.py`, `repoband.py`, `validator.py`):** Strict NUL-byte and backslash normalization, protected-file blocking, AST alias-aware dangerous-call detection, and proportional diff budgets.
- **Workspace & Git Isolation (`src/repoforge/repobox.py`, `target_workspace.py`, `plan_digest.py`):** Cross-process registry locking, `.git/hooks/*` quarantine, `-c core.fsmonitor=false -c core.hooksPath=/dev/null` Git safety, SHA-256 plan digests with TOCTOU pre-write checks, atomic rollback checkpoints, and HMAC-SHA256 Signed Approval Receipts.
- **Execution Isolation (`src/repoforge/sandbox.py`, `gvisor.py`, `testing.py`):** Host test execution fails closed (`blocked_unisolated`). Opt-in `--sandbox docker` enforces `--network=none --ipc=none --read-only --cap-drop=ALL --security-opt=no-new-privileges --user 65534:65534` and `/workspace:ro`; `--sandbox gvisor` requires Docker's `runsc` runtime and never falls back to `runc`.
- **Audit & Bridge (`src/repoforge/audit_contract.py`, `ark_bridge.py`):** Hash-chained, recursively sanitized audit ledgers and fail-closed Evidence Bundle verification before handoff to ARK.
- **Credentials (`src/repoforge/credentials.py`):** Optional `.[vault]` extra uses OS keyrings only (Windows Credential Manager, macOS Keychain, Linux Secret Service); plaintext/file backends are rejected.

### Explicit Non-Claims
- Docker container isolation depends on the host kernel and container runtime; RepoForge does not claim VM or hardware isolation.
- `gVisor` (`runsc`) support is flag- and unit-verified locally and is **not yet deployment-verified on a live `runsc` Linux runner** (tracked in `FAILURES.md` as `F-08` / ROADMAP Item 27).
- RepoForge is a human-controlled engineering platform, not an autonomous zero-supervision repair service.
