"""Offline-first orchestrator with explicit, benchmark-qualified model routing."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any

from repoforge.providers.base import BaseProvider


@dataclass(frozen=True)
class TaskGenerationResult:
    """Auditable result from one explicitly selected provider/model execution."""

    text: str
    provider: str
    model: str
    selection_reason: str
    latency_ms: float
    benchmark_quality: float
    benchmark_reliability: float
    benchmark_p95_latency_ms: float
    benchmark_sample_count: int
    benchmark_suite_version: str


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
        if (
            not isinstance(name, str)
            or not name.strip()
            or not isinstance(provider, BaseProvider)
        ):
            raise ValueError("A non-empty provider name and BaseProvider instance are required")
        self.providers[name.strip()] = provider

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
        """Choose a benchmark-qualified model without executing a provider."""
        from repoforge.model_routing import ModelSelector

        return ModelSelector().pick(task, models, benchmarks)

    def generate_for_task(
        self,
        prompt: str,
        task: Any,
        models: dict[str, Any],
        benchmarks: dict[tuple[str, str, str], Any],
        **kwargs: Any,
    ) -> TaskGenerationResult:
        """Execute exactly the benchmark-selected model through an enabled provider.

        There is no hidden provider fallback. The selected provider must already
        be registered and enabled, and callers cannot override the selected model.
        """
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")
        if "model" in kwargs:
            raise ValueError("model is selected by the task router and cannot be overridden")

        selection = self.select_model_for_task(task, models, benchmarks)
        selected_provider = selection.profile.provider.casefold()
        provider_key = next(
            (
                name
                for name in self.providers
                if name.casefold() == selected_provider and name in self.pm.enabled
            ),
            None,
        )
        if provider_key is None:
            raise RuntimeError(
                f"Selected provider {selected_provider!r} is not registered and enabled; "
                "no alternate provider will be selected."
            )
        provider = self.providers[provider_key]

        started = perf_counter()
        response = provider.generate(prompt, model=selection.profile.model, **kwargs)
        latency_ms = (perf_counter() - started) * 1000.0
        benchmark = selection.benchmark
        return TaskGenerationResult(
            text=response,
            provider=selected_provider,
            model=selection.profile.model,
            selection_reason=selection.reason,
            latency_ms=latency_ms,
            benchmark_quality=benchmark.quality,
            benchmark_reliability=benchmark.reliability,
            benchmark_p95_latency_ms=benchmark.p95_latency_ms,
            benchmark_sample_count=benchmark.sample_count,
            benchmark_suite_version=benchmark.suite_version,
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
