"""Microsoft Foundry provider configuration tests; no live Azure calls."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from repoforge.providers.errors import ProviderConfigurationError
from repoforge.providers.factory import ProviderFactory


def test_foundry_provider_requires_all_configuration(monkeypatch):
    monkeypatch.delenv("AZURE_FOUNDRY_API_KEY", raising=False)
    monkeypatch.delenv("AZURE_FOUNDRY_BASE_URL", raising=False)
    monkeypatch.delenv("AZURE_FOUNDRY_MODEL", raising=False)
    with pytest.raises(ProviderConfigurationError, match="AZURE_FOUNDRY_BASE_URL"):
        ProviderFactory().get("azure_foundry")


def test_foundry_provider_rejects_non_https_or_wrong_endpoint(monkeypatch):
    monkeypatch.setenv("AZURE_FOUNDRY_API_KEY", "test-key")
    monkeypatch.setenv("AZURE_FOUNDRY_BASE_URL", "http://localhost/openai/v1")
    monkeypatch.setenv("AZURE_FOUNDRY_MODEL", "test-deployment")
    with pytest.raises(ProviderConfigurationError, match="HTTPS"):
        ProviderFactory().get("azure_foundry")


def test_foundry_provider_uses_explicit_endpoint_and_model(monkeypatch):
    monkeypatch.setenv("AZURE_FOUNDRY_API_KEY", "test-key")
    monkeypatch.setenv(
        "AZURE_FOUNDRY_BASE_URL",
        "https://example.services.ai.azure.com/openai/v1/",
    )
    monkeypatch.setenv("AZURE_FOUNDRY_MODEL", "router-deployment")
    with patch("repoforge.providers.factory.OpenAICompatibleProvider") as provider:
        ProviderFactory().get("azure_foundry")
    kwargs = provider.call_args.kwargs
    assert kwargs["provider_name"] == "azure_foundry"
    assert kwargs["base_url"] == "https://example.services.ai.azure.com/openai/v1"
    assert kwargs["model"] == "router-deployment"
    assert kwargs["api_key"] == "test-key"


def test_foundry_status_never_exposes_key(monkeypatch):
    monkeypatch.setenv("AZURE_FOUNDRY_API_KEY", "secret-value")
    monkeypatch.setenv("AZURE_FOUNDRY_BASE_URL", "https://example.services.ai.azure.com/openai/v1")
    monkeypatch.setenv("AZURE_FOUNDRY_MODEL", "auto")
    row = next(item for item in ProviderFactory().list_status() if item["name"] == "azure_foundry")
    assert row["configured"] is True
    assert "secret-value" not in repr(row)
