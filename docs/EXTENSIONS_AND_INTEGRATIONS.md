# RepoForge Optional Extensions and Integrations

> Source of truth: `pyproject.toml` at package version `0.6.0`.
> This document separates installable extras declared by the project from integrations that need
> separate implementation/configuration. It is not a claim that every optional component is active
> in the main Forge workflow.

## 1. Installable extras declared today

| Extra | Packages installed | Purpose | Install |
|---|---|---|---|
| `dev` | `pytest`, `pytest-cov`, `ruff` | Tests, coverage and lint/format tooling | `pip install -e ".[dev]"` |
| `providers` | `openai` | OpenAI provider dependency | `pip install -e ".[providers]"` |
| `all` | `openai`, `anthropic`, `google-generativeai` | Declared multi-provider dependency bundle | `pip install -e ".[all]"` |
| `rag` | `fastmcp` | Optional RAG MCP server dependency | `pip install -e ".[rag]"` |

Base dependencies are installed automatically with `pip install -e .`: PyYAML, python-dotenv,
Rich, Typer, Requests and psutil.

## 2. Combined installation profiles

Development only:

```bash
pip install -e ".[dev]"
```

Development + providers + RAG:

```bash
pip install -e ".[dev,all,rag]"
```

Provider-focused runtime:

```bash
pip install -e ".[all]"
```

Use the smallest extra set needed. Installing an SDK does not configure credentials, guarantee
provider availability, activate a model, or make every provider a tested integration.

## 3. Project entry points

| Command | Entry point | Role |
|---|---|---|
| `repoforge` | `repoforge.cli:app` | Main CLI |
| `repoforge-scan` | `repoforge.scan_modes:main` | Scan modes |
| `repoforge-rag-mcp` | `repoforge.rag.server:main` | Optional RAG MCP server |

## 4. Available package subsystems versus enabled integrations

The source tree includes provider adapters, model discovery/routing, RAG, TruthStream bridge/client,
Warden, Crucible, resource utilities and reviewer intake/storage. These are not all independently
installable extras. Some are Python modules shipped with the package; some require optional SDKs,
configuration or external services; some are standalone and not automatically called by Forge.

Before describing an integration as supported, verify all of the following:

1. An installable dependency or documented external prerequisite exists.
2. A stable public interface or CLI command exists.
3. Configuration and secret handling are documented.
4. A mocked offline test covers success and failure paths.
5. A live smoke test is separately optional and budgeted.
6. The feature's call path and limitations are documented.

## 5. Candidate extensions — not currently declared extras

These are possible future packaging groups, not installable extras today:

| Candidate | Potential package(s) | Why consider it | Gate before adding |
|---|---|---|---|
| `security` | OS-specific isolation/runtime tooling | Verified test execution boundary | Threat model, OS isolation proof and adversarial tests |
| `telemetry` | OpenTelemetry SDK/exporters | Trace workflow stages and latency | Privacy controls, opt-in defaults and data minimization |
| `git-hosting` | Provider-specific GitHub/GitLab SDKs | PR and repository workflows | Least-privilege auth and mocked API tests |
| `vector-search` | A selected vector backend | Larger retrieval workloads | Benchmark against current RAG store and clear migration story |

Do not add these packages until a concrete use case, maintained dependency, security review and test
plan justify them. Avoid adding a dependency merely because a subsystem sounds useful.

## 6. Verification commands

```bash
python -m pip install -e ".[dev,all,rag]"
python -m pip check
repoforge --help
repoforge-rag-mcp --help
pytest -q
```

The RAG server's help command and test suite should be checked in the exact environment. Record the
commit SHA and Python version; do not claim a provider or RAG integration works solely because its
SDK installed successfully.

## 7. Maintenance rule

Whenever `pyproject.toml` changes, update this file from the actual optional-dependencies and
project.scripts tables. Keep declared extras separate from proposed extras and from modules that are
merely present in the source tree.
