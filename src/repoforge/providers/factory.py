"""Explicit provider registry for the installable RepoForge package.

Custom OpenAI-compatible endpoints may be declared in a user-owned JSON file.
Credentials stay in environment variables; no provider is selected implicitly.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .compatible import OpenAICompatibleProvider
from .errors import ProviderConfigurationError


OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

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
        "model": "gpt-6.2-sol",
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
        "base_url": None,
        "model": "auto",
        "kind": "remote",
    },
}

_PROVIDER_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_ENV_NAME = re.compile(r"^[A-Z_][A-Z0-9_]*$")
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
_CUSTOM_FIELDS = {"name", "env", "base_url", "model", "kind"}


class ProviderFactory:
    """Build only the provider explicitly requested by the caller.

    A missing key, exhausted quota, auth failure, or connection error is never
    converted into mock output or an implicit paid-provider switch.
    """

    def __init__(self, provider_config_path: str | Path | None = None) -> None:
        self._definitions = {
            name: dict(definition) for name, definition in PROVIDER_DEFINITIONS.items()
        }
        configured_path = provider_config_path or os.getenv("REPOFORGE_PROVIDER_CONFIG")
        if configured_path:
            self._load_custom_providers(Path(configured_path).expanduser())

    @staticmethod
    def _validate_custom_provider(record: Any) -> tuple[str, dict[str, Any]]:
        if not isinstance(record, dict):
            raise ProviderConfigurationError("Each custom provider entry must be a JSON object.")
        unknown = set(record) - _CUSTOM_FIELDS
        if unknown:
            raise ProviderConfigurationError(
                "Custom provider entries contain unsupported fields: "
                + ", ".join(sorted(unknown))
                + ". Store credentials only in environment variables."
            )
        name = record.get("name")
        if not isinstance(name, str):
            raise ProviderConfigurationError("Custom provider name must be a string.")
        name = name.strip().lower()
        if not _PROVIDER_NAME.fullmatch(name):
            raise ProviderConfigurationError(
                "Custom provider names must use lowercase letters, numbers, '_' or '-'."
            )

        env_name = record.get("env")
        if env_name is not None and (
            not isinstance(env_name, str) or not _ENV_NAME.fullmatch(env_name)
        ):
            raise ProviderConfigurationError(
                f"Custom provider {name!r} has an invalid environment-variable name."
            )

        model = record.get("model")
        if not isinstance(model, str) or not model.strip():
            raise ProviderConfigurationError(
                f"Custom provider {name!r} requires a non-empty default model ID."
            )

        kind = record.get("kind")
        if kind not in {"remote", "local"}:
            raise ProviderConfigurationError(
                f"Custom provider {name!r} kind must be 'remote' or 'local'."
            )
        if kind == "remote" and not env_name:
            raise ProviderConfigurationError(
                f"Remote custom provider {name!r} requires an environment-variable name."
            )

        base_url = record.get("base_url")
        if not isinstance(base_url, str) or not base_url.strip():
            raise ProviderConfigurationError(
                f"Custom provider {name!r} requires an OpenAI-compatible base_url."
            )
        base_url = base_url.strip().rstrip("/")
        try:
            parsed = urlsplit(base_url)
            hostname = (parsed.hostname or "").lower()
            _ = parsed.port
        except ValueError as exc:
            raise ProviderConfigurationError(
                f"Custom provider {name!r} has an invalid base_url."
            ) from exc
        if (
            parsed.scheme not in {"https", "http"}
            or not hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ProviderConfigurationError(
                f"Custom provider {name!r} base_url must be an HTTP(S) URL without "
                "embedded credentials, query strings, or fragments."
            )
        if kind == "remote" and parsed.scheme != "https":
            raise ProviderConfigurationError(f"Remote custom provider {name!r} must use HTTPS.")
        if kind == "local" and hostname not in _LOOPBACK_HOSTS:
            raise ProviderConfigurationError(
                f"Local custom provider {name!r} must target a loopback address."
            )
        if parsed.scheme == "http" and (hostname not in _LOOPBACK_HOSTS or kind != "local"):
            raise ProviderConfigurationError(
                f"Custom provider {name!r} may use HTTP only for a local loopback endpoint."
            )

        return name, {
            "env": env_name,
            "base_url": base_url,
            "model": model.strip(),
            "kind": kind,
        }

    def _load_custom_providers(self, path: Path) -> None:
        """Load optional provider definitions without loading or storing secrets."""
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProviderConfigurationError(
                f"Could not read custom provider configuration at {path}."
            ) from exc
        if (
            not isinstance(payload, dict)
            or payload.get("schema_version") != 1
            or not isinstance(payload.get("providers"), list)
        ):
            raise ProviderConfigurationError(
                "Custom provider configuration requires schema_version=1 and a providers list."
            )

        for record in payload["providers"]:
            name, definition = self._validate_custom_provider(record)
            if name in self._definitions:
                raise ProviderConfigurationError(
                    f"Custom provider {name!r} duplicates an existing provider."
                )
            self._definitions[name] = definition

    def list_status(self) -> list[dict[str, Any]]:
        """Return provider readiness without revealing credential values."""
        status = []
        for name, definition in self._definitions.items():
            env_name = definition["env"]
            configured = bool(os.getenv(env_name, "").strip()) if env_name else True
            if name == "azure_foundry":
                configured = configured and bool(os.getenv("AZURE_FOUNDRY_BASE_URL", "").strip())
            status.append(
                {
                    "name": name,
                    "configured": configured,
                    "kind": definition["kind"],
                    "credential_variable": env_name,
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
        definition = self._definitions.get(name)
        if definition is None:
            supported = ", ".join(self._definitions)
            raise ProviderConfigurationError(
                f"Unknown provider '{provider_name}'. Supported providers: {supported}."
            )

        env_name = definition["env"]
        base_url = definition["base_url"]
        if name == "azure_foundry":
            configured_url = os.getenv("AZURE_FOUNDRY_BASE_URL", "").strip()
            if not configured_url:
                raise ProviderConfigurationError("Azure Foundry requires AZURE_FOUNDRY_BASE_URL.")
            parsed = urlsplit(configured_url)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.query
                or parsed.fragment
                or parsed.path.rstrip("/") != "/openai/v1"
            ):
                raise ProviderConfigurationError(
                    "AZURE_FOUNDRY_BASE_URL must be HTTPS and end in /openai/v1."
                )
            base_url = configured_url.rstrip("/")
        if env_name:
            api_key = os.getenv(env_name, "").strip()
            if not api_key:
                raise ProviderConfigurationError(
                    f"{name} is not configured. Set {env_name}; no mock response will be used."
                )
        else:
            # Local OpenAI-compatible servers may not use authentication.
            api_key = "repoforge-local-no-auth"

        # Resolve the model at runtime so provider retirements can be handled
        # through configuration without editing source or silently switching models.
        model_env = f"{name.upper()}_MODEL"
        selected_model = (
            model
            or os.getenv(model_env, "").strip()
            or definition["model"]
        )
        if name == "azure_foundry":
            selected_model = (
                model
                or os.getenv("AZURE_FOUNDRY_MODEL", "").strip()
                or definition["model"]
            )

        return OpenAICompatibleProvider(
            provider_name=name,
            api_key=api_key,
            base_url=base_url,
            model=selected_model,
            timeout=timeout,
        )


def create_provider(
    provider_name: str,
    *,
    model: str | None = None,
    timeout: float = 45.0,
) -> OpenAICompatibleProvider:
    """Backward-compatible convenience wrapper around the explicit provider registry."""
    selected_model = model
    if selected_model is None and isinstance(provider_name, str):
        selected_model = os.getenv(f"{provider_name.strip().upper()}_MODEL") or None
    try:
        return ProviderFactory().get(
            provider_name,
            model=selected_model,
            timeout=timeout,
        )
    except ProviderConfigurationError as exc:
        if (
            isinstance(provider_name, str)
            and provider_name.strip().lower() not in PROVIDER_DEFINITIONS
        ):
            raise ValueError(f"Unsupported provider: {provider_name}") from exc
        raise ValueError(str(exc)) from exc
