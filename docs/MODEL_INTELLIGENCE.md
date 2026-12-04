# Model Intelligence & Combination Engine

This feature extends Model Lab with a provider/model discovery registry and
transparent, role-based recommendations for multi-model workflows.

## Commands

```bash
repoforge model-catalog
repoforge model-catalog --provider openai
repoforge model-recommend "audit authentication and SQL injection vulnerabilities"
repoforge model-recommend "debug flaky tests" --budget low
repoforge model-recommend "review architecture" --budget quality
```

## Design

- `model_intelligence.py` contains a curated provider/family registry,
  conservative task classification, and explainable combination recipes.
- Existing `model-lab` remains the endpoint smoke-test runner.
- Recommendations assign roles (analyst, critic, patch author, validator),
  not fixed model winners. Exact model assignment should be learned from
  reproducible RepoForge benchmark results.
- The module never calls a model, accesses credentials, spends API credits,
  executes repository code, or writes to a target repository.

## Specification quality

The registry deliberately leaves context limits, output limits, and pricing
unset unless independently verified. Provider families are discovery entries,
not proof that an exact model ID is currently available through RepoForge.
Use each record's official source URL to verify exact IDs, context limits,
modalities, rate limits, and current prices before enabling a live route.
OpenRouter is classified as a gateway, not a model developer. Groq is an
inference provider and may host models developed by other companies.

## Current adapter boundary

RepoForge's existing ProviderFactory supports the configured adapters listed
by `repoforge providers` (OpenAI, DeepSeek, OpenRouter, Groq, and Ollama in
the current source). Registry entries marked `adapter_supported=false` are
discovery-only until a dedicated adapter or compatible gateway route is added.

## Safety and next steps

1. Run `repoforge model-lab` against explicitly selected endpoints to gather
   baseline evidence. Remote calls may incur provider charges.
2. Benchmark recipes on the same held-out repository tasks and record model
   version, prompt version, provider, latency, token usage, cost, tests, and
   regressions.
3. Do not infer correctness from model consensus. Use static analysis, tests,
   reproducible benchmarks, and independent human review.
4. Keep write operations behind exact-path approval and existing RepoForge
   safety controls. TestForge execution is not an OS sandbox.
