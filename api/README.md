# Provider API configuration

This directory contains the **shareable provider configuration contract** used by ARK
and RepoForge. It is not a credential store.

## Files

- `providers.yaml`: provider and model allowlist. Starts empty by design.
- `providers.schema.json`: JSON Schema for validating the YAML document after parsing.
- `.env.example`: names of environment variables only; no secret values.

## Secret boundary

- Put real credentials only in the repository-root `.env` file on your own machine.
- Never paste credentials into GitHub issues, pull requests, commits, chat, or shared notes.
- Never put credential values in `providers.yaml`.
- `api_key_env` contains only the environment-variable *name*, for example
  `OPENROUTER_API_KEY`, never its value.
- Do not print environment values in logs, diagnostics, exceptions, or reports.
- If a key was ever committed or shared, revoke/rotate it with its provider.

## Provider configuration

Each provider entry has a stable `name`, `kind`, explicit `enabled` flag, and a list
of exact model IDs. Optional fields describe the endpoint, environment-variable name,
timeout, response-size ceiling, and model capabilities.

A catalog entry is not proof of inference compatibility. A model becomes usable only
after its provider adapter passes a real, bounded inference smoke test. Failures must
be recorded per model and must not trigger silent provider fallback.

## Repo responsibilities

- RepoForge owns provider discovery, request routing, and adapter compatibility.
- ARK owns controlled evaluation, evidence capture, and model reliability assessment.
- Neither repository treats discovery or a successful smoke test as a safety certification.

The same schema and field meanings must be maintained in both repositories. The
runtime implementations remain repository-specific; do not create a cross-repository
runtime dependency.

## Local setup

1. Copy this repository's root `.env.example` (or the example in this directory) to
   the repository root as `.env`.
2. Add your own provider credentials locally.
3. Edit `providers.yaml` with provider metadata and exact model IDs.
4. Validate configuration before enabling a provider.
5. Run one bounded inference smoke test per explicitly enabled model.

Do not commit the resulting `.env`.
