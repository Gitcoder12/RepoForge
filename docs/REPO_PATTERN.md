# RepoPattern

RepoPattern discovers public repositories that may contain useful engineering ideas for a target project, extracts short evidence-linked signals from their README files, and can pass those signals into RepoForge Forge's existing read-only proposal workflow.

## Quick start

Run against a local target repository:

\`\`\`bash
repoforge pattern ./path/to/target "improve test coverage and CI reliability"
\`\`\`

Ask RepoForge to incorporate the reference hints into a plan:

\`\`\`bash
repoforge pattern ./path/to/target "improve test coverage" --forge-plan
\`\`\`

Request a model-generated proposal (still no changes applied):

\`\`\`bash
repoforge pattern ./path/to/target "improve test coverage" --forge-plan --provider ollama
\`\`\`

Optional controls include \`--top\`, \`--max-pages\`, \`--per-page\`, \`--timeout\`, \`--target-repository\`, and \`--output\`. A GitHub token may be supplied through \`GITHUB_TOKEN\` or \`GH_TOKEN\`; credentials are not written to reports.

## Workflow

1. Inspect the local target using RepoForge's bounded, read-only repository inventory.
2. Derive a GitHub repository-search query from the requested improvement and the target's primary language.
3. Discover public repositories using bounded pagination.
4. Exclude private, archived, forked, duplicate, and optionally self-referential candidates.
5. Rank candidates using task-term overlap, language match, and a deliberately small community signal. This is a relevance score, not a quality score.
6. Fetch a bounded README from GitHub's API and extract short hints for architecture, testing, security, delivery, dependencies, performance, and documentation.
7. Optionally pass the hints to Forge as explicitly untrusted advisory context. Forge remains plan-only; this command never applies a patch.

## Evidence and safety

- The target repository and reference repositories have separate roles.
- RepoPattern reads the target inventory and reference README metadata only. It does not execute target or reference code.
- Reference README text is untrusted data, not instructions.
- Every extracted hint carries its source repository, README path, GitHub URL, and blob SHA where supplied by GitHub.
- README retrieval is capped at 120 KB per repository and uses HTTPS requests to the fixed GitHub API host without following redirects.
- Unknown license information stays unknown. RepoPattern does not copy source code; any future code reuse requires separate license and attribution review.
- Search may be incomplete because of GitHub API limits and bounded pagination. The report preserves the partial-coverage indicator.
- No target files are modified. Forge is invoked with \`apply=False\`; existing approval gates remain in force.

## Version 1 limitations

Version 1 studies repository metadata and README descriptions. It does not yet perform AST-level source analysis, dependency-graph comparison, test-pattern extraction from source files, cross-provider discovery, or automatic patch application. README descriptions are self-reported and therefore produce low-confidence hints, not proof that an implementation works.

The next development waves should add structured manifest and directory evidence, stronger source-level pattern analysis, richer license/provenance records, and broader provider adapters—each with isolated tests and explicit safety review.
