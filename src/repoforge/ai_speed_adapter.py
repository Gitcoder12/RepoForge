"""Runtime speed routing for benchmark-qualified AI model endpoints.

The adapter uses measured latency to order candidates, but quality, reliability,
sample-count, safety-compatibility, task-tier and independent-review gates remain
hard eligibility requirements. Cost is not read or used.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from math import ceil, isfinite
from time import perf_counter
from typing import Any

from repoforge.base import BaseProvider
from repoforge.model_routing import (
    ModelBenchmark,
    ModelProfile,
    ModelSelection,
    ModelSelector,
    TaskSpec,
)
from repoforge.providers.errors import (
    ProviderConnectionError,
    ProviderError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
)


class SpeedRouteExhaustedError(RuntimeError):
    """No remaining benchmark-qualified endpoint completed a usable request."""

    def __init__(self, attempts: tuple["SpeedAttempt", ...]) -> None:
        self.attempts = attempts
        summary = ", ".join(
            f"{item.provider}/{item.model}:{item.error_type or item.status}" for item in attempts
        )
        super().__init__(f"AI speed route exhausted ({summary or 'all candidates unavailable'}).")


@dataclass(frozen=True)
class SpeedAttempt:
    provider: str
    model: str
    status: str
    latency_ms: float
    error_type: str | None = None


@dataclass(frozen=True)
class SpeedGenerationResult:
    text: str
    provider: str
    model: str
    latency_ms: float
    attempts: tuple[SpeedAttempt, ...]
    reason: str


@dataclass
class _RuntimeStats:
    calls: int = 0
    successes: int = 0
    failures: int = 0
    consecutive_failures: int = 0
    ewma_latency_ms: float | None = None
    latency_samples_ms: deque[float] = field(default_factory=lambda: deque(maxlen=256))


class AISpeedAdapter:
    """Choose the fastest qualified endpoint and learn from actual request latency.

    Providers must be supplied explicitly and keyed by (provider_name, model_id).
    Only connection, timeout and unusable-response failures trigger standby. Rate
    limit fallback is opt-in; authentication/configuration/request errors never do.
    Runtime observations are in-memory and contain no prompts, responses or secrets.
    """

    def __init__(
        self,
        *,
        models: Mapping[str, ModelProfile],
        benchmarks: Mapping[tuple[str, str, str], ModelBenchmark],
        providers: Mapping[tuple[str, str], BaseProvider],
        selector: ModelSelector | None = None,
        ewma_alpha: float = 0.25,
        circuit_breaker_failures: int = 3,
        allow_rate_limit_fallback: bool = False,
        clock: Callable[[], float] = perf_counter,
    ) -> None:
        if not 0 < ewma_alpha <= 1 or not isfinite(ewma_alpha):
            raise ValueError("ewma_alpha must be in (0, 1].")
        if (
            isinstance(circuit_breaker_failures, bool)
            or not isinstance(circuit_breaker_failures, int)
            or circuit_breaker_failures < 1
        ):
            raise ValueError("circuit_breaker_failures must be a positive integer.")
        if not isinstance(allow_rate_limit_fallback, bool):
            raise ValueError("allow_rate_limit_fallback must be a boolean.")
        if not callable(clock):
            raise TypeError("clock must be callable.")
        if not models or not providers:
            raise ValueError("models and providers must be non-empty mappings.")

        self.models = dict(models)
        self.benchmarks = dict(benchmarks)
        self.providers = dict(providers)
        self.selector = selector or ModelSelector()
        self.ewma_alpha = float(ewma_alpha)
        self.circuit_breaker_failures = circuit_breaker_failures
        self.allow_rate_limit_fallback = allow_rate_limit_fallback
        self._clock = clock
        self._stats: dict[tuple[str, str, str], _RuntimeStats] = {}

        for key, provider in self.providers.items():
            if (
                not isinstance(key, tuple)
                or len(key) != 2
                or not all(isinstance(part, str) and part.strip() for part in key)
            ):
                raise ValueError("provider keys must be (provider_name, model_id) tuples.")
            if not isinstance(provider, BaseProvider):
                raise TypeError("every endpoint must implement BaseProvider.")
        for profile in self.models.values():
            key = (profile.provider, profile.model)
            if key not in self.providers:
                raise ValueError(f"Missing provider endpoint for {key[0]}/{key[1]}.")
            advertised = self.providers[key].models
            if advertised and profile.model not in advertised:
                raise ValueError(f"Endpoint {key[0]} does not advertise configured model {key[1]}.")

    @staticmethod
    def _key(selection: ModelSelection, task: TaskSpec) -> tuple[str, str, str]:
        profile = selection.profile
        return (profile.provider, profile.model, task.task_type)

    def _rank(self, task: TaskSpec) -> list[tuple[ModelSelection, tuple[str, str, str]]]:
        qualified = self.selector.rank(task, self.models, self.benchmarks)
        available = []
        for selection in qualified:
            key = self._key(selection, task)
            stats = self._stats.get(key)
            if stats and stats.consecutive_failures >= self.circuit_breaker_failures:
                continue
            observed = stats.ewma_latency_ms if stats else None
            latency = observed if observed is not None else selection.benchmark.p95_latency_ms
            available.append((selection, key, latency))

        if not available:
            raise SpeedRouteExhaustedError(())

        # Realtime optimizes tail latency after quality/reliability gates.
        # Batch/background preserve the selector's quality-first policy.
        if task.urgency == "realtime":
            available.sort(
                key=lambda item: (
                    item[2],
                    -item[0].benchmark.quality,
                    -item[0].benchmark.reliability,
                    item[0].profile.provider,
                    item[0].profile.model,
                )
            )
        else:
            available.sort(
                key=lambda item: (
                    -item[0].benchmark.quality,
                    -item[0].benchmark.reliability,
                    item[2],
                    item[0].profile.provider,
                    item[0].profile.model,
                )
            )
        return [(selection, key) for selection, key, _ in available]

    @staticmethod
    def _percentile(samples: deque[float], percentile: float) -> float | None:
        if not samples:
            return None
        ordered = sorted(samples)
        index = max(0, ceil(percentile * len(ordered)) - 1)
        return round(ordered[index], 3)

    def _record_success(self, key: tuple[str, str, str], latency_ms: float) -> None:
        stats = self._stats.setdefault(key, _RuntimeStats())
        stats.calls += 1
        stats.successes += 1
        stats.consecutive_failures = 0
        previous = stats.ewma_latency_ms
        stats.ewma_latency_ms = (
            latency_ms
            if previous is None
            else self.ewma_alpha * latency_ms + (1 - self.ewma_alpha) * previous
        )
        stats.latency_samples_ms.append(latency_ms)

    def _record_failure(self, key: tuple[str, str, str]) -> None:
        stats = self._stats.setdefault(key, _RuntimeStats())
        stats.calls += 1
        stats.failures += 1
        stats.consecutive_failures += 1

    def _retryable(self, error: ProviderError) -> bool:
        transient = (
            ProviderConnectionError,
            ProviderTimeoutError,
            ProviderResponseError,
        )
        return isinstance(error, transient) or (
            self.allow_rate_limit_fallback and isinstance(error, ProviderRateLimitError)
        )

    def reset_circuit(self, provider: str, model: str, task_type: str) -> None:
        """Manually allow a previously circuit-open endpoint to be tried again."""
        stats = self._stats.get((provider, model, task_type))
        if stats is not None:
            stats.consecutive_failures = 0

    def generate_with_report(
        self,
        task: TaskSpec,
        prompt: str,
        system_prompt: str = "",
        **kwargs: Any,
    ) -> SpeedGenerationResult:
        """Generate with measured, auditable routing and bounded transient fallback."""
        if not isinstance(task, TaskSpec):
            raise TypeError("task must be a TaskSpec.")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string.")

        route = self._rank(task)
        attempts: list[SpeedAttempt] = []
        for selection, key in route:
            profile = selection.profile
            provider = self.providers[(profile.provider, profile.model)]
            started = self._clock()
            try:
                response = provider.generate(prompt, system_prompt=system_prompt, **kwargs)
                if not isinstance(response, str) or not response.strip():
                    raise ProviderResponseError("Provider returned an empty or unusable response.")
            except ProviderError as exc:
                elapsed_ms = max(0.0, (self._clock() - started) * 1000)
                self._record_failure(key)
                attempts.append(
                    SpeedAttempt(
                        profile.provider,
                        profile.model,
                        "failed",
                        round(elapsed_ms, 3),
                        type(exc).__name__,
                    )
                )
                if not self._retryable(exc):
                    raise
                continue
            except Exception:
                elapsed_ms = max(0.0, (self._clock() - started) * 1000)
                self._record_failure(key)
                attempts.append(
                    SpeedAttempt(
                        profile.provider,
                        profile.model,
                        "failed",
                        round(elapsed_ms, 3),
                        "UnexpectedProviderError",
                    )
                )
                raise

            elapsed_ms = max(0.0, (self._clock() - started) * 1000)
            self._record_success(key, elapsed_ms)
            attempts.append(
                SpeedAttempt(
                    profile.provider,
                    profile.model,
                    "success",
                    round(elapsed_ms, 3),
                )
            )
            return SpeedGenerationResult(
                text=response,
                provider=profile.provider,
                model=profile.model,
                latency_ms=round(elapsed_ms, 3),
                attempts=tuple(attempts),
                reason=(
                    "lowest runtime EWMA among benchmark-qualified endpoints after "
                    "quality/reliability gates"
                    if task.urgency == "realtime"
                    else "highest benchmarked quality, then reliability; "
                    "runtime latency is the tie-breaker"
                ),
            )

        raise SpeedRouteExhaustedError(tuple(attempts))

    def generate(self, task: TaskSpec, prompt: str, system_prompt: str = "", **kwargs: Any) -> str:
        """Convenience method returning only generated text."""
        return self.generate_with_report(task, prompt, system_prompt, **kwargs).text

    def telemetry(self) -> list[dict[str, Any]]:
        """Return deterministic, prompt-free runtime metrics for each observed route."""
        records = []
        for (provider, model, task_type), stats in sorted(self._stats.items()):
            total = stats.successes + stats.failures
            records.append(
                {
                    "provider": provider,
                    "model": model,
                    "task_type": task_type,
                    "calls": stats.calls,
                    "successes": stats.successes,
                    "failures": stats.failures,
                    "success_rate": round(stats.successes / total, 4) if total else 0.0,
                    "ewma_latency_ms": (
                        round(stats.ewma_latency_ms, 3)
                        if stats.ewma_latency_ms is not None
                        else None
                    ),
                    "observed_p95_latency_ms": self._percentile(stats.latency_samples_ms, 0.95),
                    "circuit_open": (stats.consecutive_failures >= self.circuit_breaker_failures),
                }
            )
        return records
