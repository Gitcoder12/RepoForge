# ForgeNet: Free-First Model Access

**Status:** first policy layer implemented; provider discovery, billing verification, and concurrent execution remain future milestones.

## Product rule

1. Free-tier workflows are the default.
2. Free workflows can select only offers explicitly classified as \`free\`.
3. Paid offers remain locked and are excluded from the ordinary catalogue.
4. Paid offers become eligible only when the application supplies an active entitlement from a trusted billing adapter.
5. No automatic paid fallback, paid upgrade, or cross-tier substitution is permitted.
6. A route failure is reported. The scheduler may retry only the same explicitly permitted route or stop; it must not silently change tiers.

## Provider and model identity

A provider-specific route is identified by \`provider:model_id\`. The same underlying model exposed by OpenRouter and an official provider is represented as two routes, not two independent models. The registry should later add a canonical model identity to link these routes.

## Free does not mean unlimited

\`free\` is a policy classification, not a promise of unlimited usage or zero cost forever. Providers can impose rate limits, quotas, eligibility rules, or change pricing. Revalidate provider terms and quota before enabling an offer. Local Ollama is a free-to-use route in the starter catalogue, but requires local installation and hardware.

## Current implementation

- \`src/repoforge/forgenet.py\` provides typed offers, a conservative starter catalogue, locked paid visibility, and exact-route resolution.
- \`python -m repoforge.forgenet catalog\` prints the default free catalogue.
- \`ModelAccessPolicy.resolve()\` defaults to the free tier and rejects paid routes in free workflows.
- Paid access is represented by \`PaidAccessGrant\`, which must be created only by a trusted entitlement verifier. This repository does not yet implement checkout, payment processing, subscription verification, or account identity.
- The starter catalogue contains only the local Ollama \`llama3.2\` route. Additional free offers must be explicitly registered after provider terms, model ID, credential state, and quota behaviour are verified.

## Integration boundary

The policy module is not yet wired into every runtime invocation path. The discovery command is catalogue-only and does not yet schedule or call discovered models. Existing provider commands and workflows may still invoke explicitly configured providers until the gate is integrated into the provider factory, `generate`, `forge`, failover routing, and Model Lab. Treat this commit as a tested-by-design policy foundation, not as a production-enforced subscription wall. The next implementation step is to enforce the same policy at the lowest shared provider invocation boundary and add integration tests proving paid routes cannot be reached through any CLI or workflow path.

## Non-goals of this milestone

This is not yet universal model discovery, a provider marketplace, a billing system, a multi-agent scheduler, or a guarantee that every discovered model is callable. Do not market it as such.

## Acceptance criteria

- Free is the default access tier.
- A free workflow cannot resolve a paid route, even if the paid API key exists.
- Paid routes are hidden from the ordinary catalogue and visibly marked locked when requested for administration.
- Expired or absent entitlements cannot unlock paid routes.
- There is no silent provider, model, or tier fallback.
- Paid entitlement verification remains outside user-controlled configuration and model-generated content.
