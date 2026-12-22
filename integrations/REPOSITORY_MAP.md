# RepoForge Integration & Repository Map

Purpose: identify repositories that can improve RepoForge's repository intelligence, safe repair workflow and validation evidence. This catalogue separates useful references from implemented integrations. A listing is not a dependency or endorsement.

## RepoForge's integration role

RepoForge owns repository inspection, structural indexing, repair planning, approved file changes and validation orchestration. Keep the canonical implementation under `src/repoforge/`. Preserve the current fail-closed boundaries: discovery is not execution, a Git branch is not a sandbox, and model output never authorizes a write by itself.

## Your repositories: possible collaboration map

| Repository | What it contributes | Useful RepoForge connection | Boundary / status |
|---|---|---|---|
| [ARK](https://github.com/Gitcoder12/ARK) | AI-agent/model evaluation, safety research and evidence analysis | Evaluate repair-agent proposals and attach independent evaluation evidence to a RepoForge manifest | **Highest priority.** Shared contract is in [ark-x-repoforge](ark-x-repoforge/). Contract foundation only; no live end-to-end bridge is claimed. |
| [Commander](https://github.com/Gitcoder12/Commander) | Specialist-agent and prompt suggestion workflows | Generate structured task plans or reviewer prompts for RepoForge's proposal stage | Suggestions remain untrusted input; validate schema and never grant write approval. |
| [Overdrive](https://github.com/Gitcoder12/Overdrive) | Process analysis and structured operational reports | Analyse scan/repair workflow bottlenecks and present advisory process metrics | Reports must not trigger file or Git actions. |
| [Pipe-Web](https://github.com/Gitcoder12/Pipe-Web) | Geographic/network/route intelligence | Potentially support external infrastructure-repository discovery or map context for relevant projects | Low priority; preserve provenance and avoid unrelated coupling to the core CLI. |
| [Civicshield](https://github.com/Gitcoder12/Civicshield) | Civic reporting and venue-directory prototype | RepoForge can inspect its repository hygiene, dependencies, tests and security boundaries | Do not ingest or publish personal reports as code-quality evidence. |
| [Scan-Slash](https://github.com/Gitcoder12/Scan-Slash) | Local document similarity review | Review generated documentation, copied snippets and repository text for overlap signals | Similarity is a review signal, not a plagiarism verdict; preserve local privacy. |

## External repositories worth studying

These public projects are references to inspect, not dependencies to add automatically.

| Project | Potential value to RepoForge | Suggested study target | Caution |
|---|---|---|---|
| [tree-sitter](https://github.com/tree-sitter/tree-sitter) | Incremental concrete-syntax parsing across languages | Parser-backed symbol/import extraction and robust language fixtures | Add parsers incrementally; retain lexical fallback only when clearly labelled. |
| [semgrep](https://github.com/semgrep/semgrep) | Rule-based static analysis and security pattern matching | Findings schema, rule packs, language coverage and suppression handling | Do not represent rule matches as proof of exploitability; review licence and integration model. |
| [SWE-agent](https://github.com/SWE-agent/SWE-agent) | Coding-agent interaction with repositories and repair benchmarks | Study issue-to-patch workflows, tool boundaries and benchmark reproducibility | Never reuse an agent's execution environment as a claimed sandbox without independent verification. |
| [OpenHands](https://github.com/OpenHands/OpenHands) | Agent runtime and software-engineering workflow architecture | Study workspace isolation, tool interfaces and approval boundaries | Large system; borrow narrowly, do not couple RepoForge to its full runtime. |
| [Aider](https://github.com/Aider-AI/aider) | Repository-aware editing and change presentation | Study repo maps, diff workflows and human review ergonomics | Model-generated edits remain proposals and need RepoForge's own path/approval checks. |
| [OpenTelemetry Python](https://github.com/open-telemetry/opentelemetry-python) | Standard traces, metrics and logs | Add correlated scan → proposal → approval → validation spans | Avoid logging source secrets, tokens or full private file contents. |
| [Hypothesis](https://github.com/HypothesisWorks/hypothesis) | Property-based testing | Fuzz path confinement, manifest validation, parsers and state transitions | Keep generated tests deterministic in CI and bounded in runtime. |

## Integration order

1. **ARK ↔ RepoForge:** keep the shared contract mirrored and versioned; validate manifest schema, candidate diff hash, evidence status and approval boundaries on both sides.
2. **Tree-sitter:** prototype one high-value language adapter at a time; compare parser results against golden fixtures before broadening language claims.
3. **Semgrep:** investigate an optional, read-only findings adapter with explicit rule/source/version provenance.
4. **SWE-agent / OpenHands / Aider:** study workflow patterns and benchmark methods; do not import execution authority or create a second agent runtime prematurely.
5. **Commander / Overdrive / remaining owned repos:** add narrow adapters only when a concrete workflow needs them.

## Required integration record

For every future entry, record: repository and pinned revision; licence; capability being studied; exact RepoForge module/use case; adopted versus research-only status; permissions and execution model; data/provenance requirements; security review; tests; maintainer and review date.

## Non-negotiable boundaries

- Keep core package functionality independent of optional integrations.
- No network calls, credentials or external provider access during import, help or ordinary offline tests.
- No untrusted target code execution without a verified disposable OS-isolation backend.
- A branch is not a sandbox; a clean working tree is not a transaction.
- Model-generated patches require schema validation, exact path approval and RepoForge policy checks.
- Never claim a parser, scanner, repair engine or external integration is supported until its implementation and tests prove it.

## Status

Catalogue created as a planning reference. It does not add runtime dependencies, enable external execution, or claim that any listed external project is integrated.
