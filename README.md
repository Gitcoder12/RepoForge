# RepoForge Omega

**Autonomous AI Repository Engineering — with explicit human control.**

RepoForge inspects software repositories, builds structural context, proposes prioritized engineering work and supports narrowly approved changes. Its default workflow is inspect and plan; it is not an unrestricted autonomous code editor.

## Start here

| Resource | Purpose |
|---|---|
| [Architecture mind map](docs/ARCHITECTURE_MIND_MAP.md) | System modules, verified connections and the Forge decision path |
| [Example catalogue](docs/EXAMPLE_CATALOGUE.md) | Runnable workflows, expected outcomes and safety boundaries |
| [Optional extensions and integrations](docs/EXTENSIONS_AND_INTEGRATIONS.md) | Declared install extras, entry points and future integration candidates |
| [Engineering benchmark summary](docs/REPOFORGE_BENCHMARKS.md) | Verified CI evidence and unmeasured performance metrics |
| [Portfolio benchmark dashboard](docs/PORTFOLIO_BENCHMARKS.md) | Cross-project evidence ledger and benchmark rules |
| [Project status](PROJECT_STATUS.md) | Current engineering risks and prioritized work |
| [Contributor guide](START_HERE.md) | Canonical package map and contribution workflow |
| [Demos](docs/DEMOS.md) | Bounded ActionRunner example |
| [Blacksmith and Megazords](docs/BLACKSMITH_MEGazords.md) | Repository hygiene and composition analysis |

## Install

Python 3.10 or newer:

```powershell
git clone https://github.com/Gitcoder12/RepoForge.git
cd RepoForge
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

macOS / Linux:

```bash
git clone https://github.com/Gitcoder12/RepoForge.git
cd RepoForge
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

## First commands

```bash
repoforge --help
repoforge version
repoforge blacksmith ../your-repository
repoforge validate ../your-repository
repoforge test ../your-repository
repoforge forge ../your-repository "Inspect the repository and propose prioritized improvements"
```

The commands above inspect, plan or discover tests. Test discovery does not execute target code.

## Core workflow

**Inspect → Index → Understand context → Plan → Apply policy → Human approval → Validate → Report**

- **Blacksmith:** repository hygiene and engineering-signal inspection.
- **RepoDictionary:** bounded structural index of files, symbols and imports.
- **Forge:** coordinates repository analysis, context, planning and approved actions.
- **PolicyEngine / ActionRunner:** enforce explicit path approval and mutation preflight.
- **Validator / TestForge:** static validation and test-command discovery.

See the architecture map for direct dependencies and components that remain optional or standalone.

## Safety and current limitations

- Forge defaults to read-only inspection and proposal.
- Applying model-generated changes requires explicit `--apply` and exact approved paths; the working tree must be clean and the branch must not be protected.
- Test execution is blocked until a verified OS-isolated runner exists. A timeout or subprocess wrapper is not a sandbox.
- RepoRank is a hygiene heuristic, not a semantic code-quality score or security certification.
- GitManager records the existing clean HEAD SHA; it does not create a commit or guarantee automatic rollback.
- Legacy helper modules may sit outside the canonical `src/repoforge/` approval path; do not treat them as supported safe APIs.

## Verification

The linked CI evidence verifies editable installation, lint, format, tests and CLI checks across Python 3.10–3.13 for the recorded commit. Repository repair throughput, regression rate, false-positive rate and rollback correctness remain **Not measured**. See [the benchmark summary](docs/REPOFORGE_BENCHMARKS.md).

## Version

Package metadata: `0.6.0` (development version; not a stable release).

**License:** see [LICENSE](LICENSE).
