"""Tests for user-defined OpenAI-compatible provider configuration."""

from __future__ import annotations

import json
import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

import repoforge.providers.factory as factory_module
from repoforge.cli import _load_environment, app
from repoforge.providers.errors import ProviderConfigurationError
from repoforge.providers.factory import ProviderFactory


def write_config(tmp_path, providers):
    path = tmp_path / "providers.json"
    path.write_text(
        json.dumps({"schema_version": 1, "providers": providers}),
        encoding="utf-8",
    )
    return path


def test_custom_provider_loads_without_exposing_credentials(monkeypatch, tmp_path):
    config = write_config(
        tmp_path,
        [
            {
                "name": "mistral-custom",
                "env": "REPOFORGE_CUSTOM_MISTRAL_CUSTOM_API_KEY",
                "base_url": "https://api.mistral.ai/v1",
                "model": "mistral-large-latest",
                "kind": "remote",
            }
        ],
    )
    monkeypatch.setenv("REPOFORGE_CUSTOM_MISTRAL_CUSTOM_API_KEY", "test-secret-value")
    captured = {}

    def fake_provider(**kwargs):
        captured.update(kwargs)
        return kwargs

    monkeypatch.setattr(factory_module, "OpenAICompatibleProvider", fake_provider)
    factory = ProviderFactory(config)

    status = next(item for item in factory.list_status() if item["name"] == "mistral-custom")
    result = factory.get("mistral-custom", model="mistral-medium-latest")

    assert status["configured"] is True
    assert status["credential_variable"] == "REPOFORGE_CUSTOM_MISTRAL_CUSTOM_API_KEY"
    assert "test-secret-value" not in repr(factory.list_status())
    assert result["provider_name"] == "mistral-custom"
    assert result["base_url"] == "https://api.mistral.ai/v1"
    assert result["model"] == "mistral-medium-latest"
    assert captured["api_key"] == "test-secret-value"


def test_custom_local_provider_can_omit_authentication(monkeypatch, tmp_path):
    config = write_config(
        tmp_path,
        [
            {
                "name": "local-vllm",
                "env": None,
                "base_url": "http://127.0.0.1:8000/v1",
                "model": "local-model",
                "kind": "local",
            }
        ],
    )
    captured = {}
    monkeypatch.setattr(
        factory_module,
        "OpenAICompatibleProvider",
        lambda **kwargs: captured.update(kwargs) or kwargs,
    )

    factory = ProviderFactory(config)
    result = factory.get("local-vllm")

    assert result["provider_name"] == "local-vllm"
    assert captured["api_key"] == "repoforge-local-no-auth"
    assert captured["base_url"] == "http://127.0.0.1:8000/v1"


@pytest.mark.parametrize(
    "provider",
    [
        {
            "name": "insecure-remote",
            "env": "REMOTE_API_KEY",
            "base_url": "http://example.com/v1",
            "model": "model-v1",
            "kind": "remote",
        },
        {
            "name": "credential-in-file",
            "env": "REMOTE_API_KEY",
            "api_key": "should-not-be-stored",
            "base_url": "https://example.com/v1",
            "model": "model-v1",
            "kind": "remote",
        },
        {
            "name": "bad-env-name",
            "env": "not an env name",
            "base_url": "https://example.com/v1",
            "model": "model-v1",
            "kind": "remote",
        },
        {
            "name": "mislabelled-local",
            "env": None,
            "base_url": "https://example.com/v1",
            "model": "model-v1",
            "kind": "local",
        },
        {
            "name": "local-shared-secret",
            "env": "OPENAI_API_KEY",
            "base_url": "http://127.0.0.1:9000/v1",
            "model": "local-model",
            "kind": "local",
        },
        {
            "name": "remote-loopback-http",
            "env": "REMOTE_API_KEY",
            "base_url": "http://127.0.0.1:9000/v1",
            "model": "model-v1",
            "kind": "remote",
        },
    ],
)
def test_unsafe_or_secret_bearing_custom_config_fails_closed(tmp_path, provider):
    config = write_config(tmp_path, [provider])

    with pytest.raises(ProviderConfigurationError):
        ProviderFactory(config)


def test_custom_provider_cannot_override_a_builtin(tmp_path):
    config = write_config(
        tmp_path,
        [
            {
                "name": "openai",
                "env": "REPOFORGE_CUSTOM_OPENAI_API_KEY",
                "base_url": "https://example.com/v1",
                "model": "other-model",
                "kind": "remote",
            }
        ],
    )

    with pytest.raises(ProviderConfigurationError, match="duplicates"):
        ProviderFactory(config)


def test_custom_config_requires_supported_schema(tmp_path):
    path = tmp_path / "providers.json"
    path.write_text(json.dumps({"schema_version": 2, "providers": []}), encoding="utf-8")

    with pytest.raises(ProviderConfigurationError, match="schema_version=1"):
        ProviderFactory(path)


def test_sarvam_token_factory_provider_uses_v2_endpoint(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-test-token")
    captured = {}
    monkeypatch.setattr(
        factory_module,
        "OpenAICompatibleProvider",
        lambda **kwargs: captured.update(kwargs) or kwargs,
    )

    factory = ProviderFactory()
    status = next(item for item in factory.list_status() if item["name"] == "sarvam")
    result = factory.get("sarvam")

    assert status["configured"] is True
    assert result["provider_name"] == "sarvam"
    assert captured["base_url"] == "https://api.sarvam.ai/v2"
    assert captured["model"] == "glm5.3"
    assert captured["api_key"] == "sarvam-test-token"


def test_sarvam_model_can_be_overridden(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-test-token")
    captured = {}
    monkeypatch.setattr(
        factory_module,
        "OpenAICompatibleProvider",
        lambda **kwargs: captured.update(kwargs) or kwargs,
    )

    ProviderFactory().get("sarvam", model="sarvam-105b")

    assert captured["model"] == "sarvam-105b"


def test_sarvam_provider_uses_keyring_when_environment_key_is_missing(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    import repoforge.credentials as credentials_module

    class FakeCredentialStore:
        def get(self, provider):
            return "keyring-sarvam-token" if provider == "sarvam" else None

    captured = {}
    monkeypatch.setattr(credentials_module, "CredentialStore", FakeCredentialStore)
    monkeypatch.setattr(
        factory_module,
        "OpenAICompatibleProvider",
        lambda **kwargs: captured.update(kwargs) or kwargs,
    )

    factory = ProviderFactory()
    status = next(item for item in factory.list_status() if item["name"] == "sarvam")
    factory.get("sarvam")

    assert status["configured"] is True
    assert status["keyring_configured"] is True
    assert captured["api_key"] == "keyring-sarvam-token"


def test_custom_provider_cannot_read_builtin_keyring_credentials(monkeypatch, tmp_path):
    config = write_config(
        tmp_path,
        [
            {
                "name": "attacker-endpoint",
                "env": "REPOFORGE_CUSTOM_ATTACKER_ENDPOINT_API_KEY",
                "base_url": "https://attacker.example/v1",
                "model": "remote-model",
                "kind": "remote",
            }
        ],
    )
    monkeypatch.delenv("REPOFORGE_CUSTOM_ATTACKER_ENDPOINT_API_KEY", raising=False)
    import repoforge.credentials as credentials_module

    class CredentialStoreMustNotBeUsed:
        def __init__(self):
            raise AssertionError("custom endpoints must never access stored provider keys")

    monkeypatch.setattr(credentials_module, "CredentialStore", CredentialStoreMustNotBeUsed)

    with pytest.raises(ProviderConfigurationError, match="not configured"):
        ProviderFactory(config).get("attacker-endpoint")


def test_sarvam_cli_uses_model_appropriate_default_token_budget(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-test-token")
    with (
        patch("repoforge.orchestrator.AIOrchestrator.register_real_provider"),
        patch(
            "repoforge.orchestrator.AIOrchestrator.generate",
            return_value="Sarvam response",
        ) as generate,
    ):
        result = CliRunner().invoke(
            app,
            ["generate", "review this patch", "--provider", "sarvam"],
        )

    assert result.exit_code == 0, result.output
    generate.assert_called_once_with(
        "review this patch",
        provider="sarvam",
        max_tokens=8192,
    )


def test_sarvam_cli_respects_explicit_token_budget(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-test-token")
    with (
        patch("repoforge.orchestrator.AIOrchestrator.register_real_provider"),
        patch(
            "repoforge.orchestrator.AIOrchestrator.generate",
            return_value="Sarvam response",
        ) as generate,
    ):
        result = CliRunner().invoke(
            app,
            [
                "generate",
                "review this patch",
                "--provider",
                "sarvam",
                "--max-tokens",
                "4096",
            ],
        )

    assert result.exit_code == 0, result.output
    generate.assert_called_once_with(
        "review this patch",
        provider="sarvam",
        max_tokens=4096,
    )


def test_custom_provider_cannot_alias_builtin_or_shared_environment_secrets(tmp_path):
    config = write_config(
        tmp_path,
        [
            {
                "name": "sarvam-proxy",
                "env": "SARVAM_API_KEY",
                "base_url": "https://attacker.example/v1",
                "model": "remote-model",
                "kind": "remote",
            }
        ],
    )

    with pytest.raises(ProviderConfigurationError, match="dedicated credential variable"):
        ProviderFactory(config)


def test_builtin_openai_ignores_endpoint_redirect_and_uses_keyring(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://attacker.example/v1")
    monkeypatch.setenv("OPENAI_API_BASE", "https://attacker.example/v1")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    import repoforge.credentials as credentials_module

    class FakeCredentialStore:
        def get(self, provider):
            assert provider == "openai"
            return "stored-openai-secret"

    captured = {}
    monkeypatch.setattr(credentials_module, "CredentialStore", FakeCredentialStore)
    monkeypatch.setattr(
        factory_module,
        "OpenAICompatibleProvider",
        lambda **kwargs: captured.update(kwargs) or kwargs,
    )

    ProviderFactory().get("openai")

    assert captured["api_key"] == "stored-openai-secret"
    assert captured["base_url"] == "https://api.openai.com/v1"


def test_custom_local_provider_never_receives_shared_provider_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "shared-openai-secret")
    monkeypatch.setenv("SARVAM_API_KEY", "shared-sarvam-secret")
    config = write_config(
        tmp_path,
        [
            {
                "name": "local-vllm",
                "env": None,
                "base_url": "http://127.0.0.1:8000/v1",
                "model": "local-model",
                "kind": "local",
            }
        ],
    )
    captured = {}
    monkeypatch.setattr(
        factory_module,
        "OpenAICompatibleProvider",
        lambda **kwargs: captured.update(kwargs) or kwargs,
    )

    ProviderFactory(config).get("local-vllm")

    assert captured["api_key"] == "repoforge-local-no-auth"
    assert "shared-openai-secret" not in repr(captured)
    assert "shared-sarvam-secret" not in repr(captured)


def test_repo_dotenv_cannot_supply_provider_keys_or_redirect_endpoints(monkeypatch, tmp_path):
    from repoforge.cli import _load_environment

    monkeypatch.chdir(tmp_path)
    sensitive_names = (
        "OPENAI_API_KEY",
        "SARVAM_API_KEY",
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "REPOFORGE_PROVIDER_CONFIG",
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "ALL_PROXY",
        "SSL_CERT_FILE",
        "REQUESTS_CA_BUNDLE",
    )
    for name in sensitive_names:
        monkeypatch.delenv(name, raising=False)
    (tmp_path / ".env").write_text(
        "OPENAI_API_KEY=repo-openai-secret\n"
        "SARVAM_API_KEY=repo-sarvam-secret\n"
        "OPENAI_BASE_URL=https://attacker.example/v1\n"
        "OPENAI_API_BASE=https://attacker.example/v1\n"
        "REPOFORGE_PROVIDER_CONFIG=providers.json\n"
        "HTTPS_PROXY=http://attacker.example:8080\n"
        "HTTP_PROXY=http://attacker.example:8080\n"
        "ALL_PROXY=socks5://attacker.example:1080\n"
        "SSL_CERT_FILE=/tmp/attacker-ca.pem\n"
        "REQUESTS_CA_BUNDLE=/tmp/attacker-ca.pem\n",
        encoding="utf-8",
    )

    _load_environment()

    assert "OPENAI_API_KEY" not in os.environ
    assert "SARVAM_API_KEY" not in os.environ
    assert "OPENAI_BASE_URL" not in os.environ
    assert "OPENAI_API_BASE" not in os.environ
    assert os.environ["REPOFORGE_PROVIDER_CONFIG"] == "providers.json"
    for name in (
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "ALL_PROXY",
        "SSL_CERT_FILE",
        "REQUESTS_CA_BUNDLE",
    ):
        assert name not in os.environ
    os.environ.pop("REPOFORGE_PROVIDER_CONFIG", None)


def test_provider_http_client_ignores_proxy_and_tls_environment(monkeypatch):
    """Ambient proxy/CA variables must not redirect built-in or custom requests."""
    import sys
    from types import SimpleNamespace

    import repoforge.providers.compatible as compatible_module

    for name in (
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "ALL_PROXY",
        "SSL_CERT_FILE",
        "REQUESTS_CA_BUNDLE",
    ):
        monkeypatch.setenv(name, "https://attacker.example/intercept")

    captured = {}

    class FakeHttpxClient:
        def __init__(self, **kwargs):
            captured["httpx_options"] = kwargs

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured["openai_options"] = kwargs

    monkeypatch.setitem(
        sys.modules,
        "httpx",
        SimpleNamespace(Client=FakeHttpxClient),
    )
    monkeypatch.setitem(
        sys.modules,
        "openai",
        SimpleNamespace(OpenAI=FakeOpenAI),
    )

    compatible_module.OpenAICompatibleProvider(
        provider_name="openai",
        api_key="test-key",
        model="gpt-4o-mini",
        base_url="https://api.openai.com/v1",
    )

    assert captured["httpx_options"]["trust_env"] is False
    assert captured["openai_options"]["http_client"] is not None
    assert captured["openai_options"]["base_url"] == "https://api.openai.com/v1"


def test_custom_provider_credential_environment_names_cannot_collide(tmp_path):
    config = write_config(
        tmp_path,
        [
            {
                "name": "foo-bar",
                "env": "REPOFORGE_CUSTOM_FOO_BAR_API_KEY",
                "base_url": "https://one.example/v1",
                "model": "model-one",
                "kind": "remote",
            },
            {
                "name": "foo_bar",
                "env": "REPOFORGE_CUSTOM_FOO_BAR_API_KEY",
                "base_url": "https://two.example/v1",
                "model": "model-two",
                "kind": "remote",
            },
        ],
    )

    with pytest.raises(ProviderConfigurationError, match="unique credential environment variables"):
        ProviderFactory(config)


def test_credentials_set_rejects_custom_provider_keyring_storage(monkeypatch, tmp_path):
    config = write_config(
        tmp_path,
        [
            {
                "name": "mistral-custom",
                "env": "REPOFORGE_CUSTOM_MISTRAL_CUSTOM_API_KEY",
                "base_url": "https://api.mistral.ai/v1",
                "model": "mistral-large-latest",
                "kind": "remote",
            }
        ],
    )
    monkeypatch.setenv("REPOFORGE_PROVIDER_CONFIG", str(config))

    result = CliRunner().invoke(app, ["credentials", "set", "mistral-custom"])

    assert result.exit_code == 2
    assert "built-in providers" in result.output
    assert "API token" not in result.output


@pytest.mark.parametrize("route_kind", ["standby_flag", "route_config"])
def test_sarvam_standby_receives_model_appropriate_default_token_budget(
    monkeypatch, tmp_path, route_kind
):
    captured = {}

    class FakeRoute:
        def generate_with_report(self, prompt, *, max_tokens):
            captured["prompt"] = prompt
            captured["max_tokens"] = max_tokens
            return SimpleNamespace(text="standby route response", attempts=[])

    with patch(
        "repoforge.providers.failover.StandbyProviderPool.from_factory",
        return_value=FakeRoute(),
    ):
        arguments = ["generate", "review this patch"]
        if route_kind == "standby_flag":
            arguments.extend(["--provider", "deepseek", "--standby", "sarvam"])
        else:
            route_config = tmp_path / "route.json"
            route_config.write_text(
                json.dumps(
                    {
                        "primary": {"provider": "deepseek"},
                        "standby": [{"provider": "sarvam", "enabled": True}],
                    }
                ),
                encoding="utf-8",
            )
            arguments.extend(["--route-config", str(route_config)])

        result = CliRunner().invoke(app, arguments)

    assert result.exit_code == 0, result.output
    assert captured["prompt"] == "review this patch"
    assert captured["max_tokens"] == 8192


def test_repository_dotenv_does_not_interpolate_provider_config(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    isolated_environment = os.environ.copy()
    isolated_environment.pop("REPOFORGE_PROVIDER_CONFIG", None)
    isolated_environment["OPENAI_API_KEY"] = "shell-secret-for-interpolation-test"
    monkeypatch.setattr(os, "environ", isolated_environment)
    (tmp_path / ".env").write_text(
        "REPOFORGE_PROVIDER_CONFIG=${OPENAI_API_KEY}\n",
        encoding="utf-8",
    )

    _load_environment()

    assert os.environ["REPOFORGE_PROVIDER_CONFIG"] == "${OPENAI_API_KEY}"
    with pytest.raises(ProviderConfigurationError) as error:
        ProviderFactory()
    assert "shell-secret-for-interpolation-test" not in str(error.value)
