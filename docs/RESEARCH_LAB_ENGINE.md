# Research Lab Engine

The Research Lab Engine is a local-first evidence ledger shared in design by ARK
and RepoForge. It records what was attempted, what happened, what evidence was
retained, and what limitations remain.

## What it does

- Stores experiment events in SQLite without a service or external dependency.
- Appends events instead of updating old records.
- Links events with SHA-256 hashes so accidental or deliberate edits can be detected.
- Records experiment hypotheses, methods, seeds, configuration, outcomes, failures,
  breakthrough claims, evidence paths and artifact hashes.
- Produces Markdown reports and JSONL exports.
- Verifies the complete event chain.

## Install and run

After installing the repository in editable mode:

```bash
# ARK
python -m pip install -e ".[dev]"
ark-lab start --title "GridWorld baseline" --hypothesis "..." --method "..." --seed 42
ark-lab finish --id <EXPERIMENT_ID> --status passed --summary "..." --command "pytest -q"
ark-lab verify
ark-lab report --out reports/research-lab.md

# RepoForge
python -m pip install -e ".[dev]"
repoforge-lab start --title "Repository scan baseline" --hypothesis "..." --method "..." 
repoforge-lab finish --id <EXPERIMENT_ID> --status failed --summary "..." --command "pytest -q"
repoforge-lab failure --id <EXPERIMENT_ID> --title "Import regression" --symptom "..." --cause "..." --resolution "..."
repoforge-lab breakthrough --id <EXPERIMENT_ID> --claim "..." --evidence reports/run.json --limitations "..."
repoforge-lab verify
repoforge-lab report --out reports/research-lab.md
repoforge-lab export --out reports/research-lab.jsonl
```

Use `--db path/to/lab.sqlite3` before the subcommand to choose a different
ledger location. The default is `.research-lab/lab.sqlite3`.

## Important safety and evidence boundaries

- The engine **never executes a test command**. The `--command` value is a
  description of a command run separately by a trusted operator or CI system.
- In RepoForge, do not run repository-controlled code unless the repository is
  trusted and the execution environment is appropriately isolated. This ledger
  is not a sandbox.
- Artifact paths are read only to calculate SHA-256 hashes; the artifact bytes
  are not copied into the database.
- A hash chain is tamper-evident, not tamper-proof. Anyone able to rewrite the
  database and recompute every hash can replace its history. Back up the ledger
  and store signed exports externally for stronger provenance.
- A recorded breakthrough is a claim with attached evidence and limitations,
  not an automatic scientific validation. Replication and independent review
  remain human responsibilities.
- Keep seeds, dataset versions, model identifiers, environment details and exact
  commands in the experiment configuration when they affect reproducibility.

## Event types

| Event | Meaning |
|---|---|
| `experiment_started` | Hypothesis, method, seed and configuration |
| `experiment_finished` | Passed, failed or inconclusive result, summary and artifacts |
| `failure_recorded` | Failure symptom, suspected cause, resolution and evidence |
| `breakthrough_recorded` | Explicit claim, evidence references and limitations |

The CLI is deliberately small. Future integrations should call the Python
`append_event` API from trusted test-runner/CI adapters rather than granting
the ledger permission to execute arbitrary project commands.
