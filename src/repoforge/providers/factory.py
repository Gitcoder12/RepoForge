"""Explicit provider registry for the installable RepoForge package."""

from __future__ import annotations

import os
from typing import Any

from .compatible import OpenAICompatibleProvider
from .errors import ProviderConfigurationError


PROVIDER_DEFINITIONS: dict[str, dict[str, Any]] = {
    "deepseek": {
        "env": "DEEPSEEK_API_KEY",
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-flash",
        "kind": "remote",
    },
    "openai": {
        "env": "OPENAI_API_KEY",
        "base_url": None,
        "model": "gpt-4o-mini",
        "kind": "remote",
    },
    "openrouter": {
        "env": "OPENROUTER_API_KEY",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "openrouter/auto",
        "kind": "remote",
    },
    "groq": {
        "env": "GROQ_API_KEY",
        "base_url": "https://api.groq.com/openai/v1",
        "model": "openai/gpt-oss-120b",
        "kind": "remote",
    },
    "ollama": {
        "env": None,
        "base_url": "http://localhost:11434/v1",
        "model": "llama3.2",
        "kind": "local",
    },
    "azure_foundry": {
        "env": "AZURE_FOUNDRY_API_KEY",
        "endpoint_env": "AZURE_FOUNDRY_BASE_URL",
        "model_env": "AZURE_FOUNDRY_MODEL",
        "base_url": None,
        "model": None,
        "kind": "remote",
    },
}


class ProviderFactory:
    """Build only the provider explicitly requested by the caller.

    A missing key, exhausted quota, auth failure, or connection error is never
    converted into mock output or an implicit paid-provider switch.
    """

    def list_status(self) -> list[dict[str, Any]]:
        """Return provider readiness without revealing credential values."""
        status = []
        for name, definition in PROVIDER_DEFINITIONS.items():
            env_name = definition["env"]
            configured = bool(os.getenv(env_name, "").strip()) if env_name else True
            if name == "azure_foundry":
                endpoint_env = definition["endpoint_env"]
                model_env = definition["model_env"]
                configured = (
                    configured
                    and bool(os.getenv(endpoint_env, "").strip())
                    and bool(os.getenv(model_env, "").strip())
                )
            status.append(
                {
                    "name": name,
                    "configured": configured,
                    "kind": definition["kind"],
                    "credential_variable": env_name,
                    **(
                        {
                            "endpoint_variable": definition["endpoint_env"],
                            "model_variable": definition["model_env"],
                        }
                        if name == "azure_foundry"
                        else {}
                    ),
                }
            )
        return status

    def get(
        self,
        provider_name: str,
        *,
        model: str | None = None,
        timeout: float = 45.0,
    ) -> OpenAICompatibleProvider:
        """Construct the named provider or fail with an actionable error."""
        name = provider_name.strip().lower() if isinstance(provider_name, str) else ""
        definition = PROVIDER_DEFINITIONS.get(name)
        if definition is None:
            supported = ", ".join(PROVIDER_DEFINITIONS)
            raise ProviderConfigurationError(
                f"Unknown provider '{provider_name}'. Supported providers: {supported}."
            )

        env_name = definition["env"]
        base_url = definition["base_url"]
        selected_model = model or definition["model"]
        if name == "azure_foundry":
            endpoint_env = definition["endpoint_env"]
            model_env = definition["model_env"]
            base_url = os.getenv(endpoint_env, "").strip().rstrip("/")
            selected_model = (model or os.getenv(model_env, "").strip()) or None
            if not base_url:
                raise ProviderConfigurationError(
                    f"Microsoft Foundry endpoint is missing. Set {endpoint_env} to the "
                    "OpenAI v1 endpoint ending in /openai/v1."
                )
            if not base_url.startswith("https://") or not base_url.endswith("/openai/v1"):
                raise ProviderConfigurationError(
                    f"{endpoint_env} must be an HTTPS Foundry endpoint ending in /openai/v1."
                )
            if not selected_model:
                raise ProviderConfigurationError(
                    f"Microsoft Foundry model/deployment is missing. Set {model_env} "
                    "to a deployment name or the supported model-router alias."
                )
        if env_name:
            api_key = os.getenv(env_name, "").strip()
            if not api_key:
                raise ProviderConfigurationError(
                    f"{name} is not configured. Set {env_name}; no mock response will be used."
                )
        else:
            # OpenAI-compatible local servers require a non-empty SDK token,
            # but Ollama does not use it for authentication.
            api_key = "ollama-local"

        return OpenAICompatibleProvider(
            provider_name=name,
            api_key=api_key,
            base_url=base_url,
            model=selected_model,
            timeout=timeout,
        )
