# Custom OpenAI-Compatible Providers

RepoForge's built-in provider list is intentionally small. You can add compatible
hosted gateways or local inference endpoints without editing RepoForge source.

## Configuration

Create a user-owned JSON file and set `REPOFORGE_PROVIDER_CONFIG` to its path.
The file contains endpoint metadata and environment-variable names only; never
put API keys or other secrets in it.

```json
{
  "schema_version": 1,
  "providers": [
    {
      "name": "mistral-custom",
      "env": "REPOFORGE_CUSTOM_MISTRAL_CUSTOM_API_KEY",
      "base_url": "https://api.mistral.ai/v1",
      "model": "mistral-large-latest",
      "kind": "remote"
    },
    {
      "name": "local-vllm",
      "env": null,
      "base_url": "http://127.0.0.1:8000/v1",
      "model": "your-served-model-id",
      "kind": "local"
    }
  ]
}
```

Set the credential in the environment, then select the exact provider and model:

```powershell
$env:REPOFORGE_CUSTOM_MISTRAL_CUSTOM_API_KEY = "<your key>"
$env:REPOFORGE_PROVIDER_CONFIG = "$HOME\.repoforge\providers.json"
repoforge providers
repoforge model-lab --target mistral-custom:mistral-large-latest
```

The local example does not require an API key. Local HTTP endpoints are accepted
only on loopback addresses. Remote endpoints must use HTTPS.

## Contract and limitations

- Custom endpoints must implement the OpenAI-compatible Chat Completions API.
- `name` is a lowercase provider key; `env` is an environment-variable name or
  `null` for a local endpoint without authentication.
- Custom credential variables use the `REPOFORGE_CUSTOM_<NORMALIZED_NAME>_API_KEY` form; provider-name hyphens become underscores (for example, `mistral-custom` uses `REPOFORGE_CUSTOM_MISTRAL_CUSTOM_API_KEY`).
- `base_url` is the API base URL, not a full `/chat/completions` URL.
- `model` is the exact default model/deployment identifier; a caller may override
  it explicitly.
- Unknown fields, embedded credentials, built-in provider overrides, and insecure
  non-loopback HTTP endpoints are rejected.
- This feature does not claim native Anthropic, Gemini, or arbitrary provider API
  compatibility. Use a compatible gateway or a dedicated adapter for native APIs.
- Provider registration does not prove endpoint reachability or model availability.
  Use explicit smoke tests and benchmark runs before routing production tasks.
- No automatic provider switching, mock substitution, or paid request is performed
  while loading the configuration.
