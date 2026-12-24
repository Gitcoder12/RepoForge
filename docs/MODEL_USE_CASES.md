# Model Directory: Current Families, Best Uses and Adapter Status

**Snapshot date: 24 December 2026.** This is a curated starting directory, not a claim that every ID is enabled for every account. Exact live IDs and metadata must be refreshed from provider catalogs. Prices are public list prices where an official source provides them; account discounts, region, caching, batch mode and routing can change the invoice.

## First-party model developers

### OpenAI API

| Exact API ID | Best starting use | Public price / 1M tokens (input/output) | Context / max output |
|---|---|---:|---:|
| gpt-6.3-astra | Hard reasoning, complex coding, difficult repository repair | $8 / $40 | 1.05M / 128K |
| gpt-6.2-sol | General coding, everyday agent workflows, production workhorse | $2 / $10 | 1.05M / 128K |
| gpt-6.1-terra | Visual reasoning, precise computer use, writing | $1 / $5 | 1.05M / 128K |
| gpt-6-luna | High-volume classification, extraction, simple routing | $0.10 / $0.50 | 1.05M / 128K |

OpenAI positions Astra for hardest reasoning/coding, Sol for everyday work and agents at scale, and Luna for cost-sensitive high-volume work. Check API deprecations separately: a ChatGPT product retirement is not automatically an API shutdown.

**Project use:** RepoForge should benchmark Astra vs Sol for patch planning/review and Luna for cheap classification. ARK should benchmark Astra/Sol for complex strategy tasks, then smaller models for action-selection reliability. Never rank by brand reputation.

Sources: https://developers.openai.com/api/docs/models
https://developers.openai.com/api/docs/deprecations

### Anthropic Claude API

| Exact API ID | Best starting use | Public price / 1M tokens (input/output) | Context / max output |
|---|---|---:|---:|
| claude-fable-5-2 | Demanding reasoning and long-horizon agentic work | $8 / $40 | 1M / 128K |
| claude-opus-5-5 | Long-running agentic coding and knowledge work | $4 / $20 | 1M / 128K |
| claude-sonnet-5-5 | Strong speed/intelligence balance; code review and writing | $2 / $10 | 1M / 128K |
| claude-haiku-5-5 | High-volume classification, extraction and routing | From $0.10 / $0.50 | 1M / 128K |

Anthropic docs list text/image input, text output, vision and tool use across the current lineup. Model IDs are versioned identifiers; do not assume an ID is an evergreen alias. Account access and policy eligibility are separate checks.

**Project use:** Sonnet is a good comparison candidate for code review and synthesis, Opus for difficult multi-file reasoning, Haiku for inexpensive extraction, and Fable only where evaluations show the extra reasoning is worth the cost. Current ARK and RepoForge adapters do not provide a direct native Claude Messages API adapter. A gateway catalog entry is not equivalent to direct API support. Never route around an access or policy restriction.

Sources: https://platform.claude.com/docs/en/models/overview
https://platform.claude.com/docs/en/about-claude/models/model-ids-and-versions
https://platform.claude.com/docs/en/about-claude/pricing

### Google Gemini API

The Gemini API catalog includes Flash and Pro families and specialist multimodal models. Use the live models.list response for exact IDs and supported methods. A documented Flash API model, gemini-3.7-flash, supports a 1,048,576-token context, 65,536-token maximum output, image/audio/video input, structured output, function calling, code execution, search grounding, URL context and computer-use features. Google's current pricing catalog also lists Gemini 3.8 Flash; do not copy a preview or temporary price into a long-lived constant.

**Best uses:** Flash for fast multimodal work, code and high-throughput agent steps; Pro-class models for harder reasoning and synthesis; specialist audio/image/video models for their native modality. Test each exact model's supported method and output mode.

**Project status:** catalog-only until a Gemini-native adapter is implemented. Do not assume the OpenAI-compatible adapter supports every Gemini feature.

Sources: https://ai.google.dev/gemini-api/docs/models
https://docs.cloud.google.com/gemini/platform/models/gemini-3-7-flash
https://cloud.google.com/model-garden/pricing

### DeepSeek API

| Exact API ID | Best starting use | Public price / 1M tokens (input/output) | Context / max output |
|---|---|---:|---:|
| deepseek-flash | Cost-efficient reasoning, coding, long-context and multimodal tasks | Off-peak $0.15 / $0.60; peak $0.30 / $1.20 | 1M / 384K |
| deepseek-v4-pro | Harder reasoning and complex coding where quality warrants higher spend | Off-peak $0.66 / $1.98; peak $1.32 / $3.96 | 1M / 384K |

DeepSeek Flash supports text and image input, JSON, tool calls, Responses and Anthropic-compatible APIs; V4 Pro is text input. Use deepseek-flash as the current API ID rather than old aliases. The /models endpoint returns machine-readable limits and capabilities. Check the current peak/off-peak price schedule.

**Project use:** DeepSeek Flash is a strong budget baseline for RepoForge audits and ARK repeated experiments; V4 Pro is a challenger for difficult planning and synthesis.

Sources: https://api-docs.deepseek.com/api/list-models/
https://api-docs.deepseek.com/quick_start/pricing/

## Inference hosts and gateways

### GroqCloud

| Exact model ID | Best starting use | Public price / 1M tokens (input/output) | Context / max completion | Lifecycle |
|---|---|---:|---:|---|
| openai/gpt-oss-120b | Strong open-weight reasoning/coding with high inference speed | $0.33 / $0.71 | 131,072 / 65,536 | Production listing |
| openai/gpt-oss-20b | Fast, cheaper classification, extraction and routine code tasks | $0.17 / $0.36 | 131,072 / 65,536 | Production listing |
| qwen/qwen3.8-27b | Multimodal/reasoning experiments | $0.80 / $4.00 | 131,072 / 16,384 | Preview; evaluate, don't assume production stability |

Groq is an inference provider, not the developer of GPT-OSS or Qwen. Its model list and deprecation notices change. Older Llama 3.1 8B Instant, Llama 3.3 70B Versatile, and Groq Compound IDs have had retirement notices; check the exact current table before use.

**Project use:** GPT-OSS 120B is RepoForge's current Groq default and a useful high-speed benchmark candidate. GPT-OSS 20B is a low-cost comparator. Preview models stay unranked for production.

Sources: https://console.groq.com/docs/models
https://console.groq.com/docs/deprecations

### OpenRouter

OpenRouter is a gateway and routing layer, not a model developer. Its live /models catalog exposes exact routed IDs and, where supplied, context, modalities, supported parameters and price metadata across many upstream providers.

**Best use:** compare providers through one API, discover specialist models, and run explicitly selected provider/model pairs. Pin exact IDs for reproducibility; openrouter/auto is convenient but unsuitable as the only benchmark identity because the underlying model may vary.

**Project use:** keep provider fallback disabled for scientific comparisons. Record the gateway ID and upstream provider/model in every result. A gateway route must not be used to evade an upstream provider's account or policy restrictions.

Source: https://openrouter.ai/api/v1/models

### Mistral API

Current Mistral families include Mistral 5 Nano and Flash, Small 4 and Large 4, plus Ministral 3 sizes. The catalog is the source for exact IDs and capability flags. Current public pricing lists (USD per 1M tokens, input/output): Nano $0.105/$0.30, Flash $0.21/$0.60, Small 4 $0.15/$0.60, Large 4 $0.70/$2.10.

**Best uses:** Nano for inexpensive high-volume tasks; Flash for fast agentic/coding workloads; Small 4 for general-purpose reasoning/coding; Large 4 for demanding agentic coding and cybersecurity tasks. Treat family-level descriptions as hypotheses until tested.

**Project status:** catalog-only until a Mistral-native adapter or explicitly tested compatible endpoint is added.

Sources: https://docs.mistral.ai/models
https://docs.mistral.ai/inference/pricing

### xAI

The monitor can query the xAI model catalog when XAI_API_KEY is configured. Current project adapters do not expose a native xAI route. Use the official catalog and model docs to select exact IDs; keep entries catalog-only until a compatible adapter and live tests exist.

Source: https://docs.x.ai/docs/models

## Local model runtime

### Ollama

Ollama's /api/tags lists models already pulled on the local machine. This is a local inventory, not a complete global catalog. The best model depends on RAM/VRAM, quantization, context length and latency. Record the exact local tag, quantization, machine hardware and Ollama version. Use local models for offline/private development only after verifying that logs, tools and surrounding application code do not transmit data elsewhere.

**Project use:** use a small local model for quick code explanations and extraction; use a larger reasoning/coding model only if hardware supports it. Benchmark tokens/sec, peak memory, task success and context-retrieval accuracy.

Source: https://github.com/ollama/ollama/blob/main/docs/api.md

## Current adapter coverage

| Provider | ARK | RepoForge | Inventory |
|---|---|---|---|
| OpenAI | Native hosted adapter | Native compatible adapter | Direct account catalog |
| DeepSeek | Native hosted adapter | Native compatible adapter | Direct account catalog |
| Groq | Native hosted adapter | Native compatible adapter | Direct account catalog |
| OpenRouter | Native hosted adapter | Native compatible adapter | Broad gateway catalog |
| Ollama | Native local adapter | Native compatible adapter | Local pulled models |
| Azure Foundry | Configured endpoint path | Configured endpoint path | Deployment-specific; manual endpoint configuration |
| Anthropic | No direct native adapter | No direct native adapter | Monitor/catalog only |
| Gemini | No direct native adapter | No direct native adapter | Monitor/catalog only |
| Mistral | No direct native adapter | No direct native adapter | Monitor/catalog only |
| xAI | No direct native adapter | No direct native adapter | Monitor/catalog only |

A model being listed does not establish adapter support, account access, policy eligibility or successful inference. Use the monitor's status vocabulary and run a separately budgeted live test.

## Recommended evaluation order

1. **RepoForge:** GPT-6.2 Sol, DeepSeek Flash, GPT-OSS 120B on Groq, Claude Sonnet 5.5 (after native adapter work), Gemini Flash (after adapter work). Evaluate repository understanding, top-five weakness discovery, patch correctness, test pass rate, regressions and cost per accepted patch.
2. **ARK:** GPT-6.2 Sol, DeepSeek Flash, GPT-OSS 120B; then add top-tier reasoning candidates. Evaluate action accuracy, goal drift, invalid actions, monitor intervention, robustness and cost per successful episode.
3. **High-cost challengers:** GPT-6.3 Astra, Claude Opus 5.5/Fable 5.2, DeepSeek V4 Pro and Gemini Pro-class. Use small matched sample budgets first.
4. **Cheap throughput challengers:** GPT-6 Luna, Claude Haiku 5.5, DeepSeek Flash, GPT-OSS 20B and Mistral Nano.

This is a test order, not a leaderboard. No model is declared best until the same versioned workload has been run and measured.
