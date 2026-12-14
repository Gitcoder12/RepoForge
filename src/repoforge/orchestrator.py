"""Offline-first orchestrator with explicit provider registration."""

from __future__ import annotations

from typing import Any

from repoforge.providers.base import BaseProvider


class ProviderManager:
    def __init__(self, providers: dict[str, BaseProvider]):
        self.providers = providers
        self.enabled: set[str] = set()

    def enable(self, name: str) -> None:
        if name not in self.providers:
            raise KeyError(f"Unknown provider: {name}")
        self.enabled.add(name)

    def disable(self, name: str) -> None:
        self.enabled.discard(name)


class AIOrchestrator:
    """Coordinates explicitly registered providers; never calls a provider implicitly."""

    def __init__(self):
        self.providers: dict[str, BaseProvider] = {}
        self.pm = ProviderManager(self.providers)

    def register(self, name: str, provider: BaseProvider) -> None:
        if not name or not isinstance(provider, BaseProvider):
            raise ValueError("A non-empty provider name and BaseProvider instance are required")
        self.providers[name] = provider

    def register_real_provider(
        self,
        provider_name: str,
        *,
        model: str | None = None,
        timeout: float = 45.0,
    ) -> BaseProvider:
        """Build, register, and enable only the explicitly selected real provider."""
        if not isinstance(provider_name, str) or not provider_name.strip():
            raise ValueError("provider_name must be a non-empty string")
        name = provider_name.strip().lower()
        if name in self.providers:
            raise ValueError(f"Provider {name!r} is already registered")

        from repoforge.providers.factory import ProviderFactory

        selected = ProviderFactory().get(name, model=model, timeout=timeout)
        self.register(name, selected)
        self.pm.enable(name)
        return selected

    def select_model_for_task(
        self,
        task: Any,
        models: dict[str, Any],
        benchmarks: dict[tuple[str, str, str], Any],
    ) -> Any:
        """Choose a benchmark-qualified model; does not execute a provider.

        Benchmarks are produced by RepoForge's engineering evaluation suite.
        Cost telemetry is intentionally outside this decision path.
        """
        from repoforge.model_routing import ModelSelector

        return ModelSelector().pick(task, models, benchmarks)

    def generate(self, prompt: str, provider: str | None = None, **kwargs: Any) -> str:
        selected = provider
        if selected is None:
            enabled = sorted(self.pm.enabled)
            if len(enabled) > 1:
                raise ValueError("Specify a provider when more than one provider is enabled")
            selected = enabled[0] if enabled else None
        if selected is None or selected not in self.providers or selected not in self.pm.enabled:
            raise RuntimeError("No enabled provider selected; register and enable a provider first")
        return self.providers[selected].generate(prompt, **kwargs)
