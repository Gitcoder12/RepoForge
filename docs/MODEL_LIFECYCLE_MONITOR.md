# Model Lifecycle Monitor + Model Intelligence

## Purpose

Maintain one comparable, evidence-backed inventory for models used or discovered by ARK and RepoForge. The monitor checks provider catalog endpoints; it does not make inference calls, enable models, change routes, or assume that a missing ID is retired.

## Supported provider catalog sources

| Provider | Catalog endpoint | Adapter status in current project | What the catalog can establish |
|---|---|---|---|
| OpenAI | `GET https://api.openai.com/v1/models` | Supported | IDs visible to the configured API project; check the official deprecation page for lifecycle dates |
| Anthropic | `GET https://api.anthropic.com/v1/models` | Catalog-only; no direct native adapter yet | IDs visible to the Anthropic account; model list is not policy approval |
| Google Gemini | `GET https://generativelanguage.googleapis.com/v1beta/models` | Catalog-only | IDs and supported methods returned by the API |
| DeepSeek | `GET https://api.deepseek.com/models` | Supported | IDs, context/output limits, modalities, effort and API capabilities where supplied |
| Groq | `GET https://api.groq.com/openai/v1/models` | Supported | Account-visible models; production/preview/deprecation still require provider docs |
| OpenRouter | `GET https://openrouter.ai/api/v1/models` | Supported | Broad multi-provider catalog, context, modalities, pricing and parameter metadata where supplied |
| Mistral | `GET https://api.mistral.ai/v1/models` | Catalog-only | IDs visible to the configured account |
| xAI | `GET https://api.x.ai/v1/models` | Catalog-only | IDs visible to the configured account |
| Ollama | `GET http://127.0.0.1:11434/api/tags` | Local inventory | Models already pulled on this machine only |

Azure Foundry is deployment/account-specific and requires a separately configured resource endpoint; do not treat its deployment names as global model IDs. Hugging Face is a discovery source for weights, not proof that a hosted inference endpoint is available.

## Status vocabulary (strict)

- `credentials_missing`: required environment variable is absent; no request made.
- `credentials_invalid`: provider returned HTTP 401.
- `access_restricted`: provider returned HTTP 403; do not route around it.
- `rate_limited`: catalog endpoint returned HTTP 429.
- `provider_unreachable`: network/timeout failure.
- `catalog_endpoint_not_found`: endpoint returned HTTP 404; this is not model retirement.
- `catalog_reachable`: model-list endpoint returned a valid list.
- `catalog_present`: exact model ID appears in that list; inference still unverified.
- `not_listed`: expected ID absent; investigate provider scope, pagination, region, permissions and official notices.
- `deprecated`: an explicit provider notice exists with a future shutdown date.
- `shutdown_date_passed_unverified`: the published shutdown date has passed, but the monitor has not independently proven that inference is rejected.
- `shutdown_confirmed`: only use when an official source explicitly confirms completed shutdown.
- `legacy_alias`: provider documents an old alias as redirected/replaced while it may still be accepted.
- `no_notice_recorded`: no curated notice is present; this is not proof that the model is active.
- `live_tested`: one real inference request completed with the selected account, exact ID and settings.
- `benchmark_tested`: reproducible workload evaluation completed with recorded prompt/version, metrics and sample size.

Never promote a model from catalog presence to working status. Never auto-migrate a retired model or switch provider.

## Model detail schema

Each exact provider/model record should retain: provider, model ID, display name, developer, catalog timestamp, source URL, context window, max output, input/output modalities, tool/function calling, structured output, reasoning/effort controls, streaming, pricing snapshot and unit, region, data retention/training terms, preview/production label, retirement date, replacement recommendation, adapter support, account visibility, live-test evidence, benchmark evidence, and confidence/source per field. Unknown values stay null, not guessed.

## PromptCharger evaluation

Use the PromptCharger loop: **Analyze → Generate → Investigate → Challenge → Verify → Synthesize → Optimize**.

Default Standard run = **12 independent prompt angles**. Modes: Quick 5, Standard 12, Deep 25, Research 50, Extreme 100. Compare 5/12/25/50 on the same model, provider, exact ID, commit, data and rubric; stop when additional prompts no longer add verified findings. Do not turn 12 angles into 12 paid model calls by default: one structured run can combine them, and paid model comparisons require explicit budgets.

The standard 12 angles are: (1) model/provider inventory, (2) exact IDs and aliases, (3) best-use-case mapping, (4) context/output/modality/tool capabilities, (5) API and adapter compatibility, (6) account availability and live-test evidence, (7) price and cost per successful task, (8) rate limits/latency/reliability, (9) privacy/data retention/training, (10) deprecation and migration notices, (11) adversarial failure and policy restrictions, (12) evidence audit and final synthesis.

### Standard 12 PromptCharger prompts

1. **Inventory:** Enumerate every provider and exact model ID in the configured catalogs. Separate native providers, gateways, local models and discovery-only entries.
2. **Identity:** Resolve aliases, pinned snapshots, dated IDs and provider-specific model IDs. Flag ambiguous names and never normalize away the exact request ID.
3. **Use cases:** Map each model to coding, repository repair, reasoning, extraction, multimodal, long-context, agent/tool use, latency-sensitive and low-cost tasks. Mark recommendations provisional until benchmarked.
4. **Capabilities:** Verify context, output limits, modalities, tool calls, JSON/schema output, streaming, reasoning controls and unsupported parameters from official docs.
5. **Compatibility:** Test whether the current adapter can actually call each model. Identify protocol mismatches (OpenAI Chat Completions, Responses, Anthropic Messages, Gemini GenerateContent, local Ollama).
6. **Availability:** Check catalog visibility, account entitlements, region and key configuration. Distinguish catalog presence from a successful inference request.
7. **Economics:** Snapshot input/output/cache prices and rate limits; calculate cost per successful task including retries, repairs and failed calls.
8. **Performance:** Measure latency median/p95, throughput, timeout rate, output validity and token usage on a fixed workload.
9. **Data governance:** Compare retention, training use, region, logging, secrets exposure and enterprise controls using provider terms, not assumptions.
10. **Lifecycle:** Find official deprecation announcements, notice dates, shutdown dates and named replacements. Treat 401/403/404/429 distinctly and never infer retirement from a single error.
11. **Adversarial review:** Try malformed output, truncation, tool-call edge cases, quota exhaustion, access restriction, prompt injection and unavailable-model scenarios. Never bypass provider restrictions.
12. **Synthesis:** Deduplicate evidence, label facts/inferences/unknowns, produce task-specific shortlists, migration plans and confidence levels. Keep untested models unranked.

## Task-to-model starting recommendations (hypotheses, not rankings)

- Hard repository repair and complex reasoning: test top-tier reasoning/coding models (e.g. current OpenAI flagship, Claude Opus/Sonnet, Gemini Pro-class, DeepSeek Pro-class) against the same RepoForge tasks.
- Fast code review, test generation and everyday agent calls: compare mid-tier models (e.g. GPT Sol/Terra-class, Claude Sonnet/Haiku, Gemini Flash, DeepSeek Flash, Mistral Flash, Groq-hosted GPT-OSS).
- High-volume classification, routing and extraction: benchmark small/fast models (e.g. GPT Luna-class, Claude Haiku, Gemini Flash-Lite-class, Ministral).
- Long-context repository understanding: compare context limit and retrieval quality, not the headline context number alone; evaluate needle retrieval and cross-file reasoning.
- Local/private development: use Ollama models already pulled; record hardware, quantization and memory. Do not imply local inference is automatically private if logs or tools transmit data.

## Commands

Run without paid inference calls:
```bash
python -m repoforge.model_lifecycle --no-write
python -m repoforge.model_lifecycle --provider openai --provider deepseek --no-write
```

The default command reads the reviewed `data/model_lifecycle_notices.json` file and writes a timestamped snapshot to `data/model_lifecycle_snapshot.json`. The initial notice file includes OpenAI's December 11, 2026 API retirements, Groq's August/September 2026 retirements, and DeepSeek's legacy Flash aliases. Past shutdown dates are labelled `shutdown_date_passed_unverified`, not asserted as independently verified shutdowns. The scanner reads only provider model-list endpoints. It follows cursor pagination for Anthropic and Gemini with a 20-page ceiling and 2 MiB per-page response limit; the snapshot records pages read and whether pagination completed. It does not test chat/completions, Responses, Messages, or GenerateContent inference.

## Source-of-truth references

- OpenAI models: https://developers.openai.com/api/docs/models
- OpenAI API deprecations: https://developers.openai.com/api/docs/deprecations
- Anthropic models: https://platform.claude.com/docs/en/models/overview
- Anthropic model IDs and versioning: https://platform.claude.com/docs/en/about-claude/models/model-ids-and-versions
- Gemini models: https://ai.google.dev/gemini-api/docs/models
- DeepSeek model list: https://api-docs.deepseek.com/api/list-models/
- DeepSeek pricing: https://api-docs.deepseek.com/quick_start/pricing/
- Groq models: https://console.groq.com/docs/models
- Groq deprecations: https://console.groq.com/docs/deprecations
- OpenRouter model catalog: https://openrouter.ai/api/v1/models
- Mistral models: https://docs.mistral.ai/models
- Mistral pricing: https://docs.mistral.ai/inference/pricing
- xAI models: https://docs.x.ai/docs/models
- Ollama API: https://github.com/ollama/ollama/blob/main/docs/api.md

## Guardrails

- Catalog scans are GET-only, bounded to 2 MiB, time-limited and restricted to fixed provider URLs.
- No API keys, request headers, prompt content or provider error bodies are written to snapshots.
- Do not auto-enable, auto-route, auto-upgrade, or auto-fallback.
- A model is only `live_tested` after an explicit, budgeted inference test.
- An Anthropic access restriction is a policy boundary, not a routing problem. Do not use gateways to evade it.
- Keep raw measurements and source timestamps; never publish a single universal "best model" score.
