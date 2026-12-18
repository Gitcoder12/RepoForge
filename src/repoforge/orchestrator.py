"""Offline-first orchestrator with explicit provider registration."""

from __future__ import annotations

import time
from typing import Any

from repoforge.model_routing import ModelSelection, RoutedGeneration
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

    def generate_for_task(
        self,
        prompt: str,
        task: Any,
        models: dict[str, Any],
        benchmarks: dict[tuple[str, str, str], Any],
        **kwargs: Any,
    ) -> RoutedGeneration:
        """Select and execute exactly one enabled, benchmark-qualified model.

        This method never auto-enables providers and never falls back to a
        different model if the selected provider is missing or fails.
        """
        if "model" in kwargs:
            raise ValueError("model cannot be overridden after benchmark-based selection")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")

        selection: ModelSelection = self.select_model_for_task(task, models, benchmarks)
        selected_name = selection.profile.provider
        registered_name = next(
            (
                name
                for name in self.providers
                if name.casefold() == selected_name.casefold()
            ),
            None,
        )
        enabled_name = next(
            (
                name
                for name in self.pm.enabled
                if name.casefold() == selected_name.casefold()
            ),
            None,
        )
        if registered_name is None or enabled_name is None:
            raise RuntimeError(
                f"Selected provider {selected_name!r} is not registered and enabled"
            )

        started = time.perf_counter()
        response = self.providers[registered_name].generate(
            prompt,
            model=selection.profile.model,
            **kwargs,
        )
        latency_ms = (time.perf_counter() - started) * 1000.0
        if not isinstance(response, str) or not response.strip():
            raise RuntimeError(
                f"Selected provider {selected_name!r} returned an empty response"
            )

        return RoutedGeneration(
            text=response,
            provider=selected_name,
            model=selection.profile.model,
            latency_ms=latency_ms,
            benchmark_sample_count=selection.benchmark.sample_count,
            benchmark_suite_version=selection.benchmark.suite_version,
            selection_reason=selection.reason,
        )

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
