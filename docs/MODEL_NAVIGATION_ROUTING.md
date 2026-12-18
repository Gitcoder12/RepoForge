# Model Navigation & Task Routing

**Status:** Architecture specification; complements the existing provider runtime and explicit standby configuration.

## Existing foundation to preserve

RepoForge already documents an OpenAI-compatible provider runtime, explicit provider selection, readiness inspection, custom provider definitions, and ordered standby providers. Preserve these contracts:

- Credentials remain in environment variables and are never printed or stored in model records.
- No implicit mock response and no silent switch to a paid provider.
- Authentication, configuration, and malformed-request failures stop rather than trigger blind retries.
- Rate-limit fallback remains opt-in because it can incur additional cost.
- Provider fallback does not prove semantic equivalence between models.

This specification does not assert that the proposed navigation UI or task router is implemented.

## Navigation sections

1. **Provider Directory** — supported adapters, endpoint type, credential readiness, health status, and configuration help.
2. **Model Catalogue** — exact model IDs, provider, version, modalities, context/output limits, tool support, and source freshness.
3. **Task Profiles** — coding, debugging, repository architecture, security review, test generation, research, documentation, summarization, and multimodal analysis.
4. **Capability Evidence** — benchmark provenance, internal task results, sample count, date, and limitations.
5. **Route Studio** — preview primary model, optional standby sequence, required capabilities, constraints, and known operational metadata.
6. **Live Run Trace** — selected route, attempted providers, failure classes, elapsed time, token usage when returned, and validation result; redact secrets and sensitive prompt content by default.
7. **Model Comparison** — side-by-side results on the same task set and configuration.
8. **History & Favourites** — saved models and route profiles, with exact IDs and last-verified timestamps.

## Deterministic task-to-model selection

1. Parse the task into a declared task profile.
2. Apply hard constraints first: provider allowlist, exact model availability, modality, tool support, data residency, privacy, context/output limits, and operator budget.
3. Filter out models without sufficient evidence or required features.
4. Rank eligible candidates using the operator-selected objective: quality, reliability, latency, or throughput. Cost may be reported or used as a hard cap, but must not silently dominate quality.
5. Show evidence and reasons for the proposed route.
6. Require operator confirmation unless the profile has already been explicitly approved.
7. Execute only the exact configured provider/model pair.
8. Validate the response against task-specific quality and safety requirements.
9. Record outcomes; update evidence only through reproducible evaluation.

A routing score is a decision aid, not a universal intelligence score. Do not compare scores from different benchmark versions as directly equivalent.

## Capability evidence schema

Each capability is one of: verified, provider-claimed, unknown, stale, or conflicting. Dimensions include coding, reasoning, long-context retrieval, tool/function calling, structured output, vision, audio, image generation, speed, reliability, context size, and deployment availability.

Store evidence source, date, test configuration, sample count, and limitations alongside every claim.

## Initial route profile templates

- **deep-code-review:** correctness, architecture, security reasoning; quality-first.
- **fast-edit:** small bounded edits; latency-first with strict validation.
- **repo-audit:** broad inspection and evidence synthesis; reliability-first.
- **test-engineering:** test design, edge cases, regression analysis.
- **research-synthesis:** source-grounded research with citations and uncertainty.
- **local-private:** local endpoint only; no hosted fallback.
- **multimodal-inspection:** requires the specific input modality.

These are templates, not claims that a particular model is best. Each profile must declare eligible providers/models and be reviewed against evidence before activation.

## Fallback state machine

Fallback is allowed only for explicitly configured standby entries and approved failure classes.

- Candidates must be in the operator's ordered allowlist.
- Never fall back on authentication, permission, invalid request, unsupported feature, or policy denial.
- Rate-limit/quota fallback is disabled unless explicitly enabled with a budget.
- Do not switch data-residency region or privacy class during fallback.
- Record every attempted provider/model, failure category, timestamp, and final result.
- If no eligible standby remains, fail clearly and preserve original error context.
- Never silently downgrade to a weaker model or mock response.

## Comparison protocol

Use the same task set, input data, tool permissions, and validation criteria. Pin exact model IDs and relevant API parameters. Separate deterministic tests from stochastic evaluations. Report sample count, failures, latency distribution, token usage where available, and quality rubric. Keep raw outputs access-controlled and redact secrets/private repository content. Repeat tests after model/provider version changes. Do not publish a winner if sample size or task coverage is insufficient.

## ARK integration

ARK supplies research evidence and model observations. RepoForge supplies provider execution metadata and task outcomes. Exchange a versioned, provider-neutral record; do not couple ARK to RepoForge internal SDK classes.

ARK labels such as “reliable in tested suite” retain their benchmark scope and caveats. They are not production certification and must not automatically grant RepoForge permissions.

## Security and cost boundaries

- Readiness checks reveal configured/not configured, never credential values.
- Provider calls require explicit configuration and operator-visible model selection.
- Apply per-request timeout, maximum output tokens, concurrency limits, and optional operator-defined spend caps.
- Never log API keys, authorization headers, or unredacted secrets.
- Do not send private repository content to a hosted provider unless the operator approved that provider and data policy.
- Keep dry-run/preview separate from generation or repository mutation.
- Model selection never authorizes file writes, shell execution, commits, or merges.

## Acceptance criteria

- Search/filter providers and exact model IDs.
- Distinguish adapter support, credential readiness, endpoint health, and model availability.
- Preview exact task route and hard constraints before execution.
- Enforce explicit primary and standby allowlists.
- Preserve no-implicit-mock and no-silent-paid-fallback behavior.
- Record redacted route traces and reproducible comparison metadata.
- Favourites and profiles persist exact model IDs, not vague family labels.
- Tests cover unavailable models, stale catalogue data, invalid capabilities, provider outage, quota behavior, policy mismatch, and secret redaction.
- Planned features remain labelled planned until code and tests verify them.

## Current limitations

This is a design specification. It does not add a model catalogue, automatic capability scoring, dynamic task router, UI, benchmark runner, or ARK connector. Existing provider runtime and failover behavior remain the implementation source of truth until reviewed code changes land.
