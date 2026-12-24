# PromptCharger — Model Lifecycle Monitor

## Operating rule
Use one structured investigation by default, not twelve automatic paid calls. Standard mode has 12 distinct lenses. Ask for an explicit budget before running live model tests. Report facts, inferences and unknowns separately.

## Standard 12
1. Inventory all provider catalogs and exact model IDs. Separate first-party model developers, inference hosts, gateways and local runtimes.
2. Resolve model IDs, aliases, pinned snapshots, dated IDs and provider-specific deployment names. Identify ambiguous or legacy IDs.
3. Map models to best use cases: repository repair, code generation, code review, reasoning, tool use, long context, multimodal, extraction, classification and latency-sensitive work.
4. Verify model capabilities: context and output limits, input/output modalities, structured output, tools, streaming, reasoning controls and parameter compatibility.
5. Audit adapter compatibility across OpenAI Chat Completions/Responses, Anthropic Messages, Gemini GenerateContent, OpenAI-compatible gateways and Ollama.
6. Check account-visible catalog entries, entitlements, region and credentials. Distinguish listed from actually inference-tested.
7. Compare current input/output/cache pricing, rate limits and cost per successful task, including retries and correction passes.
8. Design fixed benchmarks for latency median/p95, throughput, task correctness, output validity, token use and reliability.
9. Audit privacy, training use, retention, region, secrets handling and enterprise controls against official provider terms.
10. Track official lifecycle notices with announcement date, retirement/shutdown date and suggested migration. Never infer retirement from 401/403/404/429.
11. Challenge the system with malformed outputs, truncation, rate limits, outages, access denials, prompt injection and policy boundaries.
12. Synthesize task-specific recommendations, migration actions and confidence. Deduplicate evidence and leave untested models unranked.

## Adaptive prompt counts
- Quick: 5
- Standard: 12 (default)
- Deep: 25
- Research: 50
- Extreme: 100

Benchmark 5, 12, 25 and 50 prompts on the same commit, model, provider, task set and scoring rubric. Stop at the smallest count where additional prompts add no material verified findings. Increase count only for genuinely complex topics.

## RepoForge target audit
First target: PyPI package `repoforge-ai` / repository `JNZader/repoforge`. Investigate the top five architectural, security and production-readiness weaknesses. Previously surfaced hypotheses to re-verify against the exact current commit: background jobs coupled to web-process lifetime; preview isolation; clone-size enforcement and .git accounting; JWT logout/revocation; process-local rate limiting. Do not present these as current facts without re-checking.

## Required output
1. Model inventory with exact IDs and source timestamps.
2. Per-model details with confidence and missing fields.
3. Best-use-case shortlist by task, budget and latency.
4. Adapter-compatibility matrix.
5. Lifecycle risks and migration actions.
6. PromptCharger 5/12/25/50 comparison with incremental value.
7. Unranked vs live-tested vs benchmark-tested separation.
