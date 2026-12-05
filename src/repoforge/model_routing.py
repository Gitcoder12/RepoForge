"""Task-aware model selection and an explicit USD budget ledger.

This module does not guess provider pricing or model availability. Operators supply
profiles with verified model IDs and per-million-token prices.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from threading import Lock


class BudgetExceededError(RuntimeError):
    """Raised when the configured budget cannot cover a model reservation."""


@dataclass(frozen=True)
class TaskSpec:
    """Routing metadata assigned by an upstream planner."""

    urgency: str = "batch"
    complexity: int = 3
    task_type: str = "code"
    is_final: bool = False
    quality_gate: bool = False
    estimated_input_tokens: int = 2_000
    max_output_tokens: int = 1_000

    def __post_init__(self) -> None:
        if not isinstance(self.urgency, str) or self.urgency not in {
            "realtime",
            "batch",
            "background",
        }:
            raise ValueError("urgency must be realtime, batch, or background")
        if not isinstance(self.task_type, str):
            raise ValueError("task_type must be a string")
        if not isinstance(self.is_final, bool) or not isinstance(self.quality_gate, bool):
            raise ValueError("is_final and quality_gate must be booleans")
        if (
            isinstance(self.complexity, bool)
            or not isinstance(self.complexity, int)
            or not 1 <= self.complexity <= 5
        ):
            raise ValueError("complexity must be an integer from 1 to 5")
        allowed_types = {"route", "code", "plan", "debug", "review", "search", "architect"}
        if self.task_type not in allowed_types:
            raise ValueError("unsupported task_type")
        for name, value in (
            ("estimated_input_tokens", self.estimated_input_tokens),
            ("max_output_tokens", self.max_output_tokens),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.max_output_tokens < 1:
            raise ValueError("max_output_tokens must be at least 1")
        if self.quality_gate and not self.is_final:
            raise ValueError("quality_gate requires is_final=True")
        if self.urgency == "realtime" and self.quality_gate:
            raise ValueError(
                "realtime and quality-gated routing conflict; schedule the task as batch"
            )


@dataclass(frozen=True)
class ModelProfile:
    """One configured provider/model option and its verified USD token prices."""

    tier: str
    provider: str
    model: str
    input_usd_per_million: float
    output_usd_per_million: float
    latency: str = "unknown"
    capability: int = 3

    def __post_init__(self) -> None:
        if not isinstance(self.tier, str) or self.tier not in {
            "fast",
            "mid",
            "deep",
            "review",
        }:
            raise ValueError("tier must be fast, mid, deep, or review")
        if (
            not isinstance(self.provider, str)
            or not self.provider.strip()
            or not isinstance(self.model, str)
            or not self.model.strip()
        ):
            raise ValueError("provider and model must be non-empty strings")
        for name, value in (
            ("input_usd_per_million", self.input_usd_per_million),
            ("output_usd_per_million", self.output_usd_per_million),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
            ):
                raise ValueError(f"{name} must be a finite non-negative number")
        if (
            isinstance(self.capability, bool)
            or not isinstance(self.capability, int)
            or not 1 <= self.capability <= 5
        ):
            raise ValueError("capability must be an integer from 1 to 5")

    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Estimate request cost from input/output token limits."""
        for name, value in (("input_tokens", input_tokens), ("output_tokens", output_tokens)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        return (
            input_tokens * self.input_usd_per_million
            + output_tokens * self.output_usd_per_million
        ) / 1_000_000


@dataclass(frozen=True)
class BudgetReservation:
    """A temporary budget hold made before a provider request."""

    reservation_id: int
    estimated_usd: float


@dataclass(frozen=True)
class ModelSelection:
    """Selected profile plus the reservation that must be settled after use."""

    profile: ModelProfile
    reason: str
    reservation: BudgetReservation


class BudgetTracker:
    """Thread-safe in-memory USD budget with reserve/settle/cancel semantics.

    Persist the ledger externally if spend limits must survive process restarts.
    """

    def __init__(self, daily_limit_usd: float = 50.0) -> None:
        if (
            isinstance(daily_limit_usd, bool)
            or not isinstance(daily_limit_usd, (int, float))
            or not math.isfinite(daily_limit_usd)
            or daily_limit_usd < 0
        ):
            raise ValueError("daily_limit_usd must be a finite non-negative number")
        self.limit_usd = float(daily_limit_usd)
        self.spent_usd = 0.0
        self._reserved_usd = 0.0
        self._reservations: dict[int, tuple[ModelProfile, float]] = {}
        self._next_id = 1
        self._lock = Lock()

    @property
    def remaining_usd(self) -> float:
        """Return spendable budget after completed spend and active reservations."""
        with self._lock:
            return max(0.0, self.limit_usd - self.spent_usd - self._reserved_usd)

    @property
    def over_budget_usd(self) -> float:
        """Return any amount by which actual provider spend exceeds the limit."""
        with self._lock:
            return max(0.0, self.spent_usd - self.limit_usd)

    def can_afford(
        self,
        profile: ModelProfile,
        input_tokens: int,
        output_tokens: int,
    ) -> bool:
        """Check whether a bounded request can be reserved at the current budget."""
        estimate = profile.estimate_cost(input_tokens, output_tokens)
        with self._lock:
            return self.spent_usd + self._reserved_usd + estimate <= self.limit_usd

    def reserve(
        self,
        profile: ModelProfile,
        input_tokens: int,
        output_tokens: int,
    ) -> BudgetReservation:
        """Reserve the estimated maximum cost before a provider request starts."""
        estimate = profile.estimate_cost(input_tokens, output_tokens)
        with self._lock:
            if self.spent_usd + self._reserved_usd + estimate > self.limit_usd:
                raise BudgetExceededError("request exceeds the remaining model budget")
            reservation_id = self._next_id
            self._next_id += 1
            self._reservations[reservation_id] = (profile, estimate)
            self._reserved_usd += estimate
            return BudgetReservation(reservation_id, estimate)

    def settle(
        self,
        reservation: BudgetReservation,
        profile: ModelProfile,
        input_tokens: int,
        output_tokens: int,
    ) -> float:
        """Settle a reservation against actual provider token usage."""
        actual = profile.estimate_cost(input_tokens, output_tokens)
        with self._lock:
            entry = self._reservations.get(reservation.reservation_id)
            if entry is None:
                raise ValueError("unknown or already settled reservation")
            reserved_profile, estimate = entry
            if reserved_profile != profile:
                raise ValueError("settlement profile does not match the reserved model")
            self._reservations.pop(reservation.reservation_id)
            self._reserved_usd -= estimate
            # Actual provider billing is authoritative, even if it exceeds the estimate.
            self.spent_usd += actual
        return actual

    def cancel(self, reservation: BudgetReservation) -> None:
        """Release a reservation only when no billable provider request occurred."""
        with self._lock:
            entry = self._reservations.pop(reservation.reservation_id, None)
            if entry is None:
                raise ValueError("unknown or already settled reservation")
            self._reserved_usd -= entry[1]


class ModelSelector:
    """Choose a configured model tier using urgency, complexity, gates and budget."""

    def pick(
        self,
        task: TaskSpec,
        profiles: Mapping[str, ModelProfile],
        budget: BudgetTracker,
    ) -> ModelSelection:
        """Select and reserve a model; never silently bypass a required review gate."""
        if task.urgency == "realtime":
            tiers, reason = ("fast",), "realtime latency"
        elif task.is_final and task.quality_gate:
            tiers, reason = ("review",), "final quality gate"
        elif task.urgency == "background":
            tiers, reason = ("deep", "mid"), "background work can prioritize quality"
        elif task.complexity >= 4 or task.task_type in {"plan", "architect", "debug"}:
            tiers, reason = ("deep", "mid"), "high reasoning or planning demand"
        else:
            tiers, reason = ("mid", "fast"), "balanced default"

        for tier in tiers:
            profile = profiles.get(tier)
            if profile is None:
                continue
            if profile.tier != tier:
                raise ValueError(f"profile key {tier!r} does not match its tier")
            try:
                reservation = budget.reserve(
                    profile,
                    task.estimated_input_tokens,
                    task.max_output_tokens,
                )
            except BudgetExceededError:
                continue
            return ModelSelection(profile=profile, reason=reason, reservation=reservation)

        if task.is_final and task.quality_gate:
            raise BudgetExceededError(
                "quality-gated final task requires an affordable review profile"
            )
        if task.urgency == "realtime":
            raise BudgetExceededError(
                "no affordable fast profile is configured for realtime work"
            )
        if task.urgency == "background":
            raise BudgetExceededError(
                "background task has no affordable deep or mid profile"
            )
        raise BudgetExceededError("no configured model profile fits the remaining budget")
