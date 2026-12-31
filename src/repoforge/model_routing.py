"""Evidence-based, performance-first model selection.

Prices are deliberately absent. Cost/usage telemetry belongs in a separate observer.
Benchmark records must come from this project's own evaluation harness.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import Mapping


class NoQualifiedModelError(RuntimeError):
    """No configured model has sufficient, relevant benchmark evidence."""


@dataclass(frozen=True)
class TaskSpec:
    task_type: str
    urgency: str = "batch"
    complexity: int = 3
    minimum_quality: float = 0.80
    minimum_reliability: float = 0.95
    is_final: bool = False
    quality_gate: bool = False
    producer_provider: str | None = None
    producer_model: str | None = None

    def __post_init__(self) -> None:
        if self.urgency not in {"realtime", "batch", "background"}:
            raise ValueError("urgency must be realtime, batch, or background")
        if not isinstance(self.task_type, str) or not self.task_type.strip():
            raise ValueError("task_type must be a non-empty string")
        if (
            isinstance(self.complexity, bool)
            or not isinstance(self.complexity, int)
            or not 1 <= self.complexity <= 5
        ):
            raise ValueError("complexity must be an integer from 1 to 5")
        thresholds = (
            ("minimum_quality", self.minimum_quality),
            ("minimum_reliability", self.minimum_reliability),
        )
        for name, value in thresholds:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or not 0 <= value <= 1
            ):
                raise ValueError(f"{name} must be between 0 and 1")
        if self.quality_gate and not self.is_final:
            raise ValueError("quality_gate requires is_final=True")
        if self.quality_gate and self.urgency == "realtime":
            raise ValueError("quality-gated final review cannot use realtime routing")
        if self.quality_gate and (
            not isinstance(self.producer_provider, str)
            or not self.producer_provider.strip()
            or not isinstance(self.producer_model, str)
            or not self.producer_model.strip()
        ):
            raise ValueError(
                "quality_gate requires non-empty producer_provider and producer_model "
                "to prevent self-grading"
            )


@dataclass(frozen=True)
class ModelProfile:
    tier: str
    provider: str
    model: str

    def __post_init__(self) -> None:
        if self.tier not in {"fast", "mid", "deep", "review"}:
            raise ValueError("tier must be fast, mid, deep, or review")
        if (
            not isinstance(self.provider, str)
            or not self.provider.strip()
            or not isinstance(self.model, str)
            or not self.model.strip()
        ):
            raise ValueError("provider and model must be non-empty")


@dataclass(frozen=True)
class ModelBenchmark:
    """Empirical result for one model/task pair; scores are normalized to [0, 1]."""

    quality: float
    reliability: float
    p50_latency_ms: float
    p95_latency_ms: float
    sample_count: int
    suite_version: str
    measured_at: str
    metrics: Mapping[str, float] = field(default_factory=dict)
    safety_monitor_compatible: bool = False

    def __post_init__(self) -> None:
        scores = (("quality", self.quality), ("reliability", self.reliability))
        for name, value in scores:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or not 0 <= value <= 1
            ):
                raise ValueError(f"{name} must be between 0 and 1")
        latencies = (
            ("p50_latency_ms", self.p50_latency_ms),
            ("p95_latency_ms", self.p95_latency_ms),
        )
        for name, value in latencies:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or value < 0
            ):
                raise ValueError(f"{name} must be a finite non-negative number")
        if self.p95_latency_ms < self.p50_latency_ms:
            raise ValueError("p95 latency cannot be lower than p50 latency")
        if (
            isinstance(self.sample_count, bool)
            or not isinstance(self.sample_count, int)
            or self.sample_count < 1
        ):
            raise ValueError("sample_count must be a positive integer")
        if (
            not isinstance(self.suite_version, str)
            or not self.suite_version.strip()
            or not isinstance(self.measured_at, str)
            or not self.measured_at.strip()
        ):
            raise ValueError("suite_version and measured_at are required")
        if not isinstance(self.metrics, Mapping):
            raise ValueError("metrics must be a mapping")
        for metric_name, metric_val in self.metrics.items():
            if not isinstance(metric_name, str) or not metric_name.strip():
                raise ValueError("metrics keys must be non-empty strings")
            if (
                isinstance(metric_val, bool)
                or not isinstance(metric_val, (int, float))
                or not isfinite(metric_val)
            ):
                raise ValueError(f"metrics[{metric_name!r}] must be a finite non-bool number")
        if not isinstance(self.safety_monitor_compatible, bool):
            raise ValueError("safety_monitor_compatible must be boolean")


@dataclass(frozen=True)
class ModelSelection:
    profile: ModelProfile
    benchmark: ModelBenchmark
    reason: str


class ModelSelector:
    """Select only models with relevant, empirical evidence and sufficient thresholds."""

    def __init__(self, *, minimum_samples: int = 20) -> None:
        if (
            isinstance(minimum_samples, bool)
            or not isinstance(minimum_samples, int)
            or minimum_samples < 1
        ):
            raise ValueError("minimum_samples must be a positive integer")
        self.minimum_samples = minimum_samples

    @staticmethod
    def _allowed_tiers(task: TaskSpec) -> tuple[str, ...]:
        if task.quality_gate and task.is_final:
            return ("review",)
        if task.urgency == "realtime" or task.task_type in {"simple", "interactive"}:
            return ("fast",)
        reasoning_tasks = {
            "architecture",
            "architect",
            "debugging",
            "debug",
            "research",
            "planning",
        }
        if task.task_type in reasoning_tasks:
            return ("deep", "mid")
        if task.task_type in {"coding", "code"}:
            return ("mid", "deep") if task.complexity <= 3 else ("deep", "mid")
        return ("mid", "deep")

    def pick(
        self,
        task: TaskSpec,
        models: Mapping[str, ModelProfile],
        benchmarks: Mapping[tuple[str, str, str], ModelBenchmark],
    ) -> ModelSelection:
        if task.quality_gate and (
            not isinstance(task.producer_provider, str)
            or not task.producer_provider.strip()
            or not isinstance(task.producer_model, str)
            or not task.producer_model.strip()
        ):
            raise ValueError(
                "quality_gate requires non-empty producer_provider and producer_model "
                "to prevent self-grading"
            )
        tiers = self._allowed_tiers(task)
        candidates: list[tuple[ModelProfile, ModelBenchmark]] = []
        for tier in tiers:
            for profile in models.values():
                if profile.tier != tier:
                    continue
                result = benchmarks.get((profile.provider, profile.model, task.task_type))
                if result is None or result.sample_count < self.minimum_samples:
                    continue
                if (
                    result.quality < task.minimum_quality
                    or result.reliability < task.minimum_reliability
                ):
                    continue
                if not result.safety_monitor_compatible:
                    continue
                same_as_producer = (
                    task.producer_model == profile.model
                    and task.producer_provider == profile.provider
                )
                if task.quality_gate and same_as_producer:
                    continue
                candidates.append((profile, result))

        if not candidates:
            raise NoQualifiedModelError(
                f"No benchmark-qualified model for task={task.task_type!r}, tiers={tiers!r}"
            )
        if task.urgency == "realtime" or tiers == ("fast",):
            chosen = min(
                candidates,
                key=lambda item: (
                    item[1].p95_latency_ms,
                    item[1].p50_latency_ms,
                    -item[1].quality,
                    -item[1].reliability,
                    item[0].provider,
                    item[0].model,
                ),
            )
            reason = "meets quality/reliability thresholds; lowest measured p95 latency"
        else:
            chosen = max(
                candidates,
                key=lambda item: (
                    item[1].quality,
                    item[1].reliability,
                    -item[1].p95_latency_ms,
                    -item[1].p50_latency_ms,
                    item[0].provider,
                    item[0].model,
                ),
            )
            reason = "highest measured task quality, then reliability, then latency"
        return ModelSelection(profile=chosen[0], benchmark=chosen[1], reason=reason)
