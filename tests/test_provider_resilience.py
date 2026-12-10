"""Regression tests for circuit-breaker model failover and recovery."""

from __future__ import annotations

from repoforge.providers.errors import ProviderConnectionError
from repoforge.providers.mock import MockProvider
from repoforge.providers.resilience import CircuitBreaker, ResilientStandbyProviderPool


class FlakyProvider(MockProvider):
    def __init__(self, *, failing: bool = False, response: str = "ok") -> None:
        super().__init__(response=response)
        self.failing = failing

    def generate(self, prompt: str, system_prompt: str = "", **kwargs) -> str:
        self.calls.append({"prompt": prompt, "system_prompt": system_prompt, "kwargs": kwargs})
        if self.failing:
            raise ProviderConnectionError("simulated outage")
        return self.response


def test_repeated_primary_failures_open_circuit_and_skip_provider():
    primary = FlakyProvider(failing=True)
    standby = FlakyProvider(response="standby")
    now = [100.0]
    pool = ResilientStandbyProviderPool(
        primary_name="primary",
        providers={"primary": primary, "standby": standby},
        standby_names=("standby",),
        failure_threshold=2,
        recovery_timeout=30,
        clock=lambda: now[0],
    )

    assert pool.generate("task") == "standby"
    assert pool.generate("task") == "standby"
    assert pool.health()[0].state == "open"

    assert pool.generate("task") == "standby"
    assert len(primary.calls) == 2
    assert len(standby.calls) == 3


def test_half_open_provider_recovers_after_cooldown():
    primary = FlakyProvider(failing=True, response="recovered")
    standby = FlakyProvider(response="standby")
    now = [0.0]
    pool = ResilientStandbyProviderPool(
        primary_name="primary",
        providers={"primary": primary, "standby": standby},
        standby_names=("standby",),
        failure_threshold=1,
        recovery_timeout=10,
        clock=lambda: now[0],
    )

    assert pool.generate("task") == "standby"
    assert pool.health()[0].state == "open"

    now[0] = 11.0
    primary.failing = False
    assert pool.generate("task") == "recovered"
    assert pool.health()[0].state == "closed"


def test_only_one_half_open_probe_is_admitted():
    now = [0.0]
    breaker = CircuitBreaker(
        "provider",
        failure_threshold=1,
        recovery_timeout=5,
        clock=lambda: now[0],
    )
    breaker.record_failure()
    now[0] = 6.0

    assert breaker.try_acquire() is True
    assert breaker.try_acquire() is False
    breaker.release_probe()
    assert breaker.try_acquire() is True


def test_open_circuit_does_not_leak_failure_details():
    primary = FlakyProvider(failing=True)
    pool = ResilientStandbyProviderPool(
        primary_name="primary",
        providers={"primary": primary},
        failure_threshold=1,
        recovery_timeout=60,
    )

    try:
        pool.generate("task")
    except Exception:
        pass
    try:
        pool.generate("task")
    except Exception as error:
        assert "simulated outage" not in str(error)
        assert "CircuitOpen" in str(error)
    else:
        raise AssertionError("an open-only route must fail closed")
