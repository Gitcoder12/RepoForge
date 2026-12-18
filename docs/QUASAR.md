# QUASAR — RepoForge Quality & Adaptation Engine

QUASAR is a bounded, deterministic repository-quality subsystem. It provides
read-only structural analysis, repeatable findings, resource limits, and a
feedback history that learns which issues recur.

Its self-improvement component is **NEUTRON** (the bounded feedback loop):
NEUTRON learns which findings recur and adjusts review priorities. It does not
rewrite source code, modify its own rules, or authorize repairs.

## Safety contract

- Does not execute repository code or install dependencies.
- Does not modify the scanned repository.
- Skips symlinks and common generated/dependency directories.
- Applies file-count, file-size, and traversal-depth limits.
- Feedback adjusts issue prioritization only; it never edits QUASAR rules or
  source files. All repairs remain explicit, reviewable RepoForge actions.
- A score is a heuristic signal, not a certification or proof of security.

## Python API

\`QuasarEngine(path).run()\` returns a JSON-serializable report with detected
languages, project signals, findings, recommendations, a deterministic
fingerprint, and a heuristic score.

\`QuasarFeedback(history_path).observe(report)\` stores a bounded history and
returns recurring findings. Keep history outside untrusted repositories when
using it across projects.

## CLI

After the CLI command is wired:

\`\`\`bash
repoforge quasar .
repoforge quasar . --max-files 50000 --output quasar-report.json
repoforge quasar-learn quasar-report.json --history ~/.repoforge/quasar/history.json
\`\`\`

## Development status

Initial implementation. Cross-platform CI and regression tests are required
before treating this subsystem as stable.
