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


PROVIDER_DEFINITIONS: dict[str, dict[str, Any]] = {
    "deepseek": {
        "env": "DEEPSEEK_API_KEY",
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-flash",
        "kind": "remote",
    },
    "openai": {
        "env": "OPENAI_API_KEY",
        "base_url": "https://api.openai.com/v1",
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
    "sarvam": {
        "env": "SARVAM_API_KEY",
        "base_url": "https://api.sarvam.ai/v2",
        "model": "glm5.3",
        "kind": "remote",
    },
    "ollama": {
        "env": None,
        "base_url": "http://localhost:11434/v1",
        "model": "llama3.2",
        "kind": "local",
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
        if kind == "local" and env_name is not None:
            raise ProviderConfigurationError(
                f"Local custom provider {name!r} must not declare an environment variable."
            )
        if kind == "remote":
            expected_env = f"REPOFORGE_CUSTOM_{name.upper().replace('-', '_')}_API_KEY"
            if env_name != expected_env:
                raise ProviderConfigurationError(
                    f"Custom provider {name!r} must use its dedicated credential variable "
                    f"{expected_env!r}; shared process secrets are not permitted."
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
                "Could not read the custom provider configuration file."
            ) from exc
        if (
            not isinstance(payload, dict)
            or payload.get("schema_version") != 1
            or not isinstance(payload.get("providers"), list)
        ):
            raise ProviderConfigurationError(
                "Custom provider configuration requires schema_version=1 and a providers list."
            )

        custom_credential_variables: set[str] = set()
        for record in payload["providers"]:
            name, definition = self._validate_custom_provider(record)
            if name in self._definitions:
                raise ProviderConfigurationError(
                    f"Custom provider {name!r} duplicates an existing provider."
                )
            credential_variable = definition["env"]
            if credential_variable and credential_variable in custom_credential_variables:
                raise ProviderConfigurationError(
                    "Custom providers must use unique credential environment variables; "
                    f"{credential_variable!r} is assigned more than once."
                )
            if credential_variable:
                custom_credential_variables.add(credential_variable)
            self._definitions[name] = definition

    def list_status(self) -> list[dict[str, Any]]:
        """Return provider readiness without revealing credential values."""
        status = []
        for name, definition in self._definitions.items():
            env_name = definition["env"]
            environment_configured = bool(os.getenv(env_name, "").strip()) if env_name else True
            keyring_configured = False
            if env_name and not environment_configured and name in PROVIDER_DEFINITIONS:
                try:
                    from repoforge.credentials import CredentialStore

                    keyring_configured = CredentialStore().get(name) is not None
                except (ImportError, RuntimeError):
                    keyring_configured = False
            status.append(
                {
                    "name": name,
                    "configured": environment_configured or keyring_configured,
                    "environment_configured": environment_configured,
                    "keyring_configured": keyring_configured,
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
        if env_name:
            api_key = os.getenv(env_name, "").strip()
            if not api_key and name in PROVIDER_DEFINITIONS:
                try:
                    from repoforge.credentials import CredentialStore

                    api_key = CredentialStore().get(name) or ""
                except (ImportError, RuntimeError):
                    api_key = ""
            if not api_key:
                raise ProviderConfigurationError(
                    f"{name} is not configured. Set {env_name} or install the vault extra "
                    f"and run 'repoforge credentials set {name}'; no mock response will be used."
                )
        else:
            # Local OpenAI-compatible servers may not use authentication.
            api_key = "repoforge-local-no-auth"

        return OpenAICompatibleProvider(
            provider_name=name,
            api_key=api_key,
            base_url=definition["base_url"],
            model=model or definition["model"],
            timeout=timeout,
        )

    def get_from_arsenal(
        self,
        model_or_role: str | None = None,
        *,
        registry_path: str | Path | None = None,
        timeout: float = 45.0,
    ) -> OpenAICompatibleProvider:
        """Instantiate an active ARK-cleared model from RepoForge's Model Arsenal."""
        from repoforge.arsenal import DEFAULT_ARSENAL_PATH, resolve_arsenal_model

        entry = resolve_arsenal_model(
            model_or_role,
            registry_path=registry_path if registry_path is not None else DEFAULT_ARSENAL_PATH,
        )
        if entry is None:
            raise ProviderConfigurationError(
                f"No active ARK-cleared arsenal model matched {model_or_role!r}."
            )
        return self.get(
            str(entry["provider"]),
            model=str(entry["model_id"]),
            timeout=timeout,
        )
