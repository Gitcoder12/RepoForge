"""Offline tests for the native Anthropic Messages API adapter."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from repoforge.providers.anthropic import AnthropicProvider
from repoforge.providers.errors import (
    ProviderAuthenticationError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderTimeoutError,
)


class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return self.response


class FakeClient:
    def __init__(self, response):
        self.messages = FakeMessages(response)


def test_anthropic_provider_uses_native_messages_contract():
    client = FakeClient(
        SimpleNamespace(
            content=[
                SimpleNamespace(type="text", text="Hello "),
                SimpleNamespace(type="tool_use", text=None),
                SimpleNamespace(type="text", text="world"),
            ]
        )
    )
    provider = AnthropicProvider(
        api_key="test-secret",
        model="claude-test",
        timeout=12,
        client=client,
    )

    result = provider.generate("Say hello", "Be concise", max_tokens=128)

    assert result == "Hello world"
    assert client.messages.kwargs == {
        "model": "claude-test",
        "max_tokens": 128,
        "messages": [{"role": "user", "content": "Say hello"}],
        "system": "Be concise",
    }
    assert provider.get_capabilities()["api"] == "anthropic-messages"
    assert provider.get_capabilities()["automatic_retries"] == 0


def test_anthropic_provider_rejects_empty_response():
    client = FakeClient(SimpleNamespace(content=[]))
    provider = AnthropicProvider(api_key="test-secret", model="claude-test", client=client)

    with pytest.raises(ProviderResponseError, match="no text content"):
        provider.generate("Say hello")


@pytest.mark.parametrize("max_tokens", [0, -1, True, 32769])
def test_anthropic_provider_validates_output_budget(max_tokens):
    provider = AnthropicProvider(
        api_key="test-secret",
        model="claude-test",
        client=FakeClient(SimpleNamespace(content=[])),
    )

    with pytest.raises(ValueError, match="max_tokens"):
        provider.generate("Say hello", max_tokens=max_tokens)


def test_factory_registers_anthropic_without_openai_endpoint(monkeypatch):
    import repoforge.providers.factory as factory_module

    monkeypatch.setenv("ANTHROPIC_API_KEY", "anthropic-test-secret")
    captured = {}

    class FakeAnthropicProvider:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(factory_module, "AnthropicProvider", FakeAnthropicProvider)
    factory = factory_module.ProviderFactory()
    status = next(item for item in factory.list_status() if item["name"] == "anthropic")
    provider = factory.get("anthropic", model="claude-test", timeout=30)

    assert status["configured"] is True
    assert provider is not None
    assert captured == {
        "api_key": "anthropic-test-secret",
        "model": "claude-test",
        "timeout": 30,
    }


@pytest.mark.parametrize(
    ("error_name", "status_code", "expected"),
    [
        ("AuthenticationError", 401, ProviderAuthenticationError),
        ("PermissionDeniedError", 403, ProviderAuthenticationError),
        ("RateLimitError", 429, ProviderRateLimitError),
        ("APITimeoutError", 408, ProviderTimeoutError),
        ("APIStatusError", 500, ProviderRequestError),
    ],
)
def test_anthropic_provider_maps_api_failures_without_fallback(
    error_name, status_code, expected
):
    error_type = type(error_name, (Exception,), {"status_code": status_code})

    class FailingMessages:
        def create(self, **_kwargs):
            raise error_type("simulated provider failure")

    provider = AnthropicProvider(
        api_key="test-secret",
        model="claude-test",
        client=SimpleNamespace(messages=FailingMessages()),
    )

    with pytest.raises(expected):
        provider.generate("Say hello")
