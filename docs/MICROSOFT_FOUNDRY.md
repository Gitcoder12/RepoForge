# Microsoft Foundry provider

RepoForge can call Microsoft Foundry through its OpenAI-compatible v1 Chat Completions endpoint. This is an optional provider; all existing providers remain unchanged.

## Configuration

Set these environment variables in the process running RepoForge:

```powershell
$env:AZURE_FOUNDRY_API_KEY = "<Foundry resource or project API key>"
$env:AZURE_FOUNDRY_BASE_URL = "https://<resource>.services.ai.azure.com/openai/v1"
$env:AZURE_FOUNDRY_MODEL = "<deployment-name>"
```

For a project-scoped endpoint, use
`https://<resource>.services.ai.azure.com/api/projects/<project>/openai/v1`.
The model value is the deployment name. If using Foundry Model Router Auto, use `auto` only where that endpoint and subscription support it; otherwise use the deployed router name.

Install the existing provider extra:

```bash
pip install -e ".[providers]"
```

Then select `azure_foundry` explicitly through `ProviderFactory.get("azure_foundry")`.
No automatic provider switching, silent retry, mock substitution, or model winner claim is introduced.

## Security and operations

- Keep keys in environment variables or a secret manager; never commit them.
- Prefer Microsoft Entra ID for production workloads. This adapter currently uses the API-key auth supported by the OpenAI v1 endpoint; keyless token refresh is a separate follow-up.
- Use HTTPS only. Do not log credentials.
- Record the deployment/model returned by the provider when benchmarking. The configured alias may route to a different underlying model.
- Foundry Model Router routing is not a substitute for RepoForge's independent task-level evaluation.
- Live calls incur Azure usage charges. Unit tests must use fake credentials and mocked clients.

## Endpoint reference

See Microsoft's [Foundry model-router API endpoint and authentication guide](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/model-router-apis) and [Foundry model endpoints](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/endpoints).
