# ARK + RepoForge Cross-Platform Integration Test

## Purpose

Verify that the two independent Python projects install, test, expose their
command-line interfaces, and interoperate through RepoForge's read-only
repository inspection on Windows, Linux, and macOS.

## CI matrix

- Operating systems: Ubuntu, Windows, macOS (GitHub-hosted latest runners).
- Python: 3.11, 3.12, 3.13.
- Both projects are installed independently from their own checkout.
- Both complete their own pytest suite.
- RepoForge then inspects ARK and itself and runs the joint Megazords
  capability comparison.
- The matrix then installs the versioned ARK ↔ RepoForge contract branch,
  runs both contract test suites, and starts the two worker processes together
  using the synthetic-fixture-only IPC smoke test.

## Safety boundaries

This is a read-only integration test. It does not pass `--apply`,
`--execute`, or `--run-tests` to RepoForge commands.
The two test suites are run explicitly by the CI workflow because both
repositories are first-party, trusted checkouts. No target repository code
is executed by the smoke runner itself.

The workflow has read-only GitHub token permissions. It does not require
provider credentials, make paid model calls, deploy cloud resources, or
modify either repository's source tree. The contract smoke test uses separate
processes and a local in-memory pipe; it does not use network transport or
execute target repository code.

## Run locally

From the RepoForge checkout, with ARK checked out in a sibling directory:

```bash
python -m pip install -e ".[dev]"
python -m pip install -e "../ARK[dev]"
ARK_REPO_PATH="../ARK" python scripts/cross_platform_ark_repoforge_smoke.py
```

PowerShell:

```powershell
python -m pip install -e ".[dev]"
python -m pip install -e "..\ARK[dev]"
$env:ARK_REPO_PATH = "..\ARK"
python scripts/cross_platform_ark_repoforge_smoke.py
```

Run each project's test suite separately as well:

```bash
python -m pytest -q
python -m pytest -q ../ARK
```

## Evidence and limitations

A green matrix establishes that the tested commits installed and passed the
listed checks on the listed runner/Python combinations, including the
versioned contract round trip and separate worker processes. It does not
establish production readiness, OS-level sandboxing, security certification,
model alignment, or successful Gemini API access.

Gemini is deliberately not called by this workflow: provider integration
requires a separately configured credential and an explicitly enabled,
cost-aware live-provider test. The integration contract remains provider
independent, with Google/Gemini eligible as the first hosted provider.
