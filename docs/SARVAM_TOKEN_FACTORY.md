# Sarvam Token Factory and RepoForge Credential Bank

RepoForge integrates Sarvam's OpenAI-compatible Token Factory chat endpoint through
the existing explicit provider factory.

## Provider configuration

- Provider name: `sarvam`
- API base URL: `https://api.sarvam.ai/v2`
- Environment variable: `SARVAM_API_KEY`
- Default model: `glm5.3`
- Other documented chat model IDs: `sarvam-105b`,
  `sarvam-105b-conversations`, `glm5.3-flash`, `gemma4`,
  `deepseekv4.1-flash-1017`, `qwen38-27b`, `deepseekv4-pro`,
  and `kimi-k3.1-pro`.

Provisioned-throughput models may require account-level enablement. Model availability,
pricing, quotas, context limits and supported request parameters can change. Check
Sarvam's live model catalogue before selecting a model. This integration uses the
OpenAI-compatible bearer-auth path; Sarvam also documents its
`api-subscription-key` header.

## Secure credential bank

Install the optional OS keyring integration:

```powershell
pip install -e ".[vault,providers]"
repoforge credentials set sarvam
repoforge credentials list
```

The set command prompts for the token with hidden input and stores it in the active
operating-system credential backend. It does not accept a token as a command-line
argument, write secrets to JSON, or print the token.

Remove a saved key:

```powershell
repoforge credentials remove sarvam
```

Shell environment credentials take precedence over the OS keyring. Repository `.env` files are untrusted: RepoForge loads only `REPOFORGE_PROVIDER_CONFIG` from them and ignores every other variable, including API keys, endpoint overrides, proxy settings, and TLS configuration. Custom local providers must not declare a credential environment variable; they receive only a non-secret no-auth placeholder.

```powershell
$env:SARVAM_API_KEY = "your-key"
repoforge providers
repoforge generate "Review this patch" --provider sarvam --model glm5.3
```

The built-in `openai` provider is pinned to `https://api.openai.com/v1`; endpoint environment variables cannot redirect its stored credential. Use a separately named custom provider with its dedicated `REPOFORGE_CUSTOM_<NAME>_API_KEY` variable for another endpoint. Custom local providers receive only a non-secret no-auth placeholder and never receive built-in keys. Never commit API keys, paste them into issues, or place them in provider JSON files.
Use separate provider keys where possible, rotate compromised keys at the provider
dashboard, and monitor provider-side credit usage.

The keyring is optional. Without the vault extra, environment-variable credentials
continue to work. On Linux, a functioning Secret Service-compatible backend is
required; the implementation deliberately refuses plaintext fallback backends.

## Routing and spend controls

- No provider is selected implicitly by this integration.
- Sarvam is metered; adding it does not make it a free model.
- Do not add Sarvam to an automatic fallback chain unless the operator explicitly
  enables that route and accepts the potential additional charges.
- Keep free/local/quota-limited providers in a separately configured first tier.
- Paid routes should require explicit opt-in, per-run budgets and auditable usage.
- A successful credential lookup proves only that a key is present, not that it is
  valid, funded, or authorized for every model.

## Official references

- [Sarvam Token Factory](https://docs.sarvam.ai/api/token-factory)
- [Sarvam model catalogue](https://docs.sarvam.ai/api/token-factory/models)
- [Sarvam chat completions](https://docs.sarvam.ai/api/token-factory/chat-completions)
- [Sarvam authentication](https://docs.sarvam.ai/api-reference/authentication)
