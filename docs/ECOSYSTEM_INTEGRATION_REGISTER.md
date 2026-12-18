# Ecosystem Integration Register

**Status:** research/design register, not a dependency manifest or claim of completed integrations. No third-party source code is copied by this document.

## External projects studied

| Project | Useful pattern to study | Candidate destination | Status |
|---|---|---|---|
| https://github.com/mem0ai/mem0 | Scoped memory, extraction and retrieval | ARK memory adapters; RepoForge context | Study only |
| https://github.com/letta-ai/letta | Stateful agents and explicit memory | ARK agent-state experiments | Study only |
| https://github.com/getzep/graphiti | Temporal facts, provenance, graph retrieval | ARK evidence/relationship memory | Study only |
| https://github.com/topoteretes/cognee | Knowledge-graph memory pipeline | Optional knowledge adapter | Study only |
| https://github.com/langchain-ai/langmem | Memory extraction/consolidation | Memory lifecycle research | Study only |
| https://github.com/BerriAI/litellm | Provider abstraction, routing, budgets | RepoForge provider gateway | Study only |
| https://github.com/lm-sys/RouteLLM | Evaluated model-tier routing | RepoForge model selection | Study only |
| https://github.com/UKGovernmentBEIS/inspect_ai | Reproducible agent evaluations | ARK evaluation adapters | Study only |
| https://github.com/UKGovernmentBEIS/inspect_evals | Evaluation task collection | ARK benchmark cases | Study only |
| https://github.com/promptfoo/promptfoo | Prompt regression and red-team tests | RepoForge CI; ARK adversarial tests | Study only |
| https://github.com/NVIDIA/garak | LLM vulnerability probes | ARK threat-test adapters | Study only |
| https://github.com/OWASP/www-project-agent-memory-guard | Memory-poisoning threat models | ARK memory-integrity tests | Study only |
| https://github.com/langchain-ai/langgraph | Checkpointed/resumable workflows | RepoForge long-running jobs | Study only |
| https://github.com/langfuse/langfuse | LLM tracing and observability | RepoForge run telemetry | Study only |
| https://github.com/SWE-agent/SWE-agent | Repository-agent workflow patterns | RepoForge task design | Study only |
| https://github.com/UKGovernmentBEIS/control-arena | Control/oversight research scenarios | ARK oversight experiments | Study only |

These are references, not endorsements or compatibility claims. Re-check the exact upstream version, licence, notices, dependencies and security posture before any code adoption.

## First-party ecosystem assets

The following repositories belong to the Gitcoder12 account. Reuse narrow interfaces or tested components where useful; do not duplicate entire applications or assume production readiness.

| Repository | Documented capability | Candidate reuse |
|---|---|---|
| https://github.com/Gitcoder12/Chaos-Control | Provenance-preserving ingestion, normalization, deduplication, validation and quarantine | ARK dataset/evidence ingestion |
| https://github.com/Gitcoder12/Onto-Sieve | Triple validation, quarantine and human-reviewed release | Memory/evidence admission gate |
| https://github.com/Gitcoder12/Asimov-Meter | Evidence-first observation ledger; reported vs independently reviewed labels | ARK evaluation outcome ledger |
| https://github.com/Gitcoder12/Truthstream | Claim/evidence verification prototype | Evidence provenance experiments |
| https://github.com/Gitcoder12/Safe-Break | Incident casebook and bounded resilience experiment design | RepoForge failure/recovery scenarios |
| https://github.com/Gitcoder12/Cryspike | GPU/CPU utilization anomaly monitoring | Optional local model-host health signal |
| https://github.com/Gitcoder12/AttackWatch | Network-log parsing, rules and alert scoring | Security telemetry examples, not an ARK safety oracle |
| https://github.com/Gitcoder12/TokenBurst | C++ tokenizer prototype | Benchmark candidate only after reference-correctness tests |
| https://github.com/Gitcoder12/Robo-Drafter | Adaptive policy/evaluation prototype | ARK policy-mutation experiments in simulation only |
| https://github.com/Gitcoder12/Repo-Vault | Portfolio inventory and backup-policy docs | Repository inventory; backup claims need restore tests |
| https://github.com/Gitcoder12/Version-Archive | Release-history catalogue | Model/provider version metadata research |
| https://github.com/Gitcoder12/Pipe-Web | Geographic/network-flow visualization | Optional run-topology visualization |
| https://github.com/Gitcoder12/Data-Center-Planner | Data-centre capacity/layout heuristics | Compute-capacity planning experiments |
| https://github.com/Gitcoder12/Ember | Physics-based heat-risk estimation prototype | Unrelated domain; calibration/uncertainty lessons only |

The account also contains upstream forks: vLLM (https://github.com/vllm-project/vllm), Ollama (https://github.com/ollama/ollama), DSPy (https://github.com/stanfordnlp/dspy) and LM Evaluation Harness (https://github.com/EleutherAI/lm-evaluation-harness). Preserve upstream identity, fork history, notices and licence terms. Do not claim upstream work as original implementation.

## Adoption gates

1. Relevance: identify the concrete problem, target module and measurable benefit.
2. Licence: inspect the exact commit's LICENSE, NOTICE, dependency licences and model/data terms. Record SPDX identifier, source commit and required notices. If unclear, do not copy.
3. Security: review dependencies, install/build scripts, network access, data handling, secrets, subprocesses and supply-chain provenance.
4. Architecture: define a narrow adapter; do not import a full framework for one utility.
5. Correctness: add deterministic, negative and failure-mode tests; compare against a trusted reference where possible.
6. Performance: benchmark with disclosed hardware, dataset and baseline. Never inherit upstream performance claims.
7. Attribution: update this register and third-party notices for adopted code or substantial design material.
8. Approval: integrate on a feature branch and require review/CI before merge.

## Initial integration order

1. ARK: Onto-Sieve-inspired quarantine/provenance for memory and evidence writes; Inspect AI/Promptfoo-inspired evaluation adapters; OWASP memory-poisoning threat cases.
2. RepoForge: LiteLLM-inspired provider boundary; RouteLLM-inspired routing evaluation; Langfuse-inspired run traces; LangGraph-inspired resumable workflow concepts.
3. Shared: versioned schemas and a compatibility-tested bridge. ARK remains evaluator/oversight research; RepoForge remains repository engineering automation. Neither grants the other additional authority.
4. First-party reuse: prototype Chaos-Control ingestion and Asimov-Meter evidence ledger behind optional adapters after direct tests and dependency review.

## Safety boundaries

- Memory is data, never executable instruction or authorization.
- Model routing must not silently substitute a model; log model, provider, reason and fallback.
- ARK monitors are research instruments, not proof of safety or a production sandbox.
- RepoForge retains dry-run defaults, explicit path approvals, clean-worktree checks and protected-branch denial. Test execution on untrusted repositories remains unsafe without OS-level isolation.
- Do not clone, vendor, install or execute a repository merely because it appears in this register.
