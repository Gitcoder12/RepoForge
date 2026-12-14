# RepoForge User Guide

The root README is the entry point. This guide describes the supported workflows and their boundaries.

## 1. Install

Python 3.10 or newer is supported.

### Windows PowerShell

- git clone https://github.com/Gitcoder12/RepoForge.git
- cd RepoForge
- python -m venv .venv
- .\.venv\Scripts\Activate.ps1
- python -m pip install --upgrade pip
- python -m pip install -e ".[dev]"

### macOS / Linux

- git clone https://github.com/Gitcoder12/RepoForge.git
- cd RepoForge
- python3 -m venv .venv
- source .venv/bin/activate
- python -m pip install --upgrade pip
- python -m pip install -e ".[dev]"

## 2. Inspect a repository with Blacksmith

Command: repoforge blacksmith /path/to/repository --max-files 20000

This is read-only by default. The file limit is configurable from 1 to 500,000. RepoRank is a deterministic presence score based on configured engineering-hygiene signals; it is not a measured quality score.

The only supported automatic repair creates a generic .gitignore when one is missing:

Command: repoforge blacksmith /path/to/repository --apply

It does not overwrite existing files, delete files, install dependencies, run target tests, or perform general model-generated code repair.

## 3. Compare repositories with Megazords

Command: repoforge megazords /path/to/ARK /path/to/RepoForge

Megazords analyzes local repository metadata and documentation. It reports heuristic capability complementarity and integration risks. It does not clone, copy, merge, install, or execute either repository.

## 4. Providers and credentials

Commands: repoforge providers; repoforge generate --help; repoforge credentials list.

Built-in providers may store credentials in the OS keyring. For example: repoforge credentials set openai.

Custom providers must use their dedicated environment variable. The normalized name is uppercase and hyphens become underscores. For example, mistral-custom uses REPOFORGE_CUSTOM_MISTRAL_CUSTOM_API_KEY.

Custom provider definitions are supplied through REPOFORGE_PROVIDER_CONFIG, which points to a JSON configuration file. Do not put API keys in that JSON file or commit them. Repository .env files are not trusted as a source of credential interpolation.

Provider selection is explicit. RepoForge does not silently switch providers or retry billable requests.

## 5. Model Lab

List curated targets with repoforge model-lab --catalog.

Run only explicitly selected targets, for example:
repoforge model-lab --target openrouter:mistralai/mistral-small-4 --output model-lab.json

The manual GitHub Actions workflow accepts at most four targets per run and requires the corresponding repository secrets. Check live provider pricing and quota before running. Model Lab is a small response-contract suite, not a general model leaderboard or safety certification.

## 6. Forge and ActionRunner

Preview first:
repoforge forge /path/to/repository "Review the repository and propose prioritized improvements"

Real writes require explicit authorization, a clean repair branch named repoforge/repair/<task>, and exact path approvals. Use a disposable repository or clean repair branch, inspect git diff, and retain the generated evidence.

ActionRunner is dry-run by default. It preflights a batch, rejects duplicate targets, and attempts to restore original bytes and permissions if a later action fails. If a path changes or rollback cannot safely complete, the result is reported as rollback_failed. This is not a filesystem transaction or a guarantee against power loss.

## 7. Test discovery and validation

Commands: repoforge test /path/to/trusted-repository; repoforge validate /path/to/trusted-repository.

Discovery is metadata-only and validation is static by default. TestForge --execute, Validator --run-tests, and Forge --run-tests currently fail closed until a verified OS-isolation backend is available. Do not run untrusted repository tests or build scripts.

## 8. Usage Meter

After a Model Lab report is generated:
python scripts/write_usage_meter.py --results model-lab.json --output usage-meter.json

The report contains a sanitized OpenRouter aggregate key-budget snapshot and per-model evaluation/error summaries. It does not contain API keys or raw provider error bodies. OpenRouter metadata is not a per-model quota and does not reveal direct-provider balances.

## 9. Test RepoForge itself

- ruff check src/repoforge tests
- ruff format --check src/repoforge tests
- pytest -q
- repoforge --help
- repoforge version
- repoforge providers
