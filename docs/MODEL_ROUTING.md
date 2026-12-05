# Task-aware model routing

This is a routing policy primitive, not a provider catalogue. Supply exact model IDs
and current per-million-token USD prices from the provider's official pricing page
or account billing data. Do not copy example prices into production configuration.

## Task metadata

The planner supplies urgency (`realtime`, `batch`, `background`), complexity
(1–5), task type, final-step/quality-gate flags, estimated input tokens and maximum
output tokens.

## Routing policy

- Realtime tasks use only the configured `fast` tier. If it cannot be reserved,
  fail before calling a provider; do not silently send the user to a slow model.
- Final tasks with a quality gate use only `review`. If unavailable or unaffordable,
  fail closed rather than bypassing the gate.
- Background tasks prefer `deep`, then `mid`; they never fall back to `fast`.
- Complex planning/debugging tasks prefer `deep`, then `mid`.
- Other tasks prefer `mid`, then `fast`.

## Budget semantics

Prices are USD per million input/output tokens. The tracker reserves the maximum
estimated request cost before execution, then settles against actual token counts
reported by the provider. It is an in-memory process-local ledger; persist it in a
durable store and coordinate across workers before using it as an account-wide cap.
If a provider does not return usage, do not pretend estimated tokens are actual
billing; retain the reservation estimate as an explicitly labelled estimate or
cancel only when no billable request occurred.

## Safety and limitations

No model names, prices, latency promises, or capability rankings are hard-coded.
Routing is advisory until the execution layer passes the selected provider/model
and settles the reservation. Model selection does not replace independent validation,
human approval, or ARK's safety monitor.
