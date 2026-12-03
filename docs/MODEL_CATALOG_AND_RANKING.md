# RepoForge Model Catalog and Ranking

RepoForge's catalog should be a standalone product area, separate from repository scanning and execution. The current CLI exposes provider status and explicit model selection; this document defines the catalog contract and does not claim a GUI exists.

## Catalog
- Alphabetical A–Z navigation and case-insensitive search.
- Provider and capability filters.
- Exact provider/model identifiers for explicit configuration.
- Context length, modalities, tool/function calling, structured output, availability, and pricing only when verified with a dated source.
- Distinguish configured providers, reachable endpoints, and models actually tested.
- Keep provider-native IDs and aliases explicit; never silently rewrite identifiers.

## Rankings
Maintain separate leaderboards for coding/repository repair, planning/reasoning, tool use, latency (median and p95), cost per successful task, and reliability (timeouts, provider errors, malformed output, retry rate).

Each record must carry provider, exact model ID, benchmark version, timestamp, sample size, task mix, hardware/region where relevant, and pricing snapshot. Publish raw measurements beside normalized scores.

## No fabricated leaderboard
- Catalog entries can exist before testing; untested entries remain **Unranked**.
- RepoForge's current response-contract suite is narrow and is not a universal intelligence or coding score.
- Do not infer current pricing, context limits, or availability from stale constants.
- Benchmark targets must be explicit provider/model pairs; avoid hidden routing.

## Operational controls
- Never make paid inference calls while rendering the catalog.
- Do not expose credentials.
- Costly benchmark runs require explicit user action and a visible model/sample/timeout budget.
