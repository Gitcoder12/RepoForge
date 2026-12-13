"""Regression tests for circuit-breaker model failover and recovery."""

from __future__ import annotations

from repoforge.providers.errors import (
    ProviderAuthenticationError,
    ProviderConnectionError,
)
from repoforge.providers.mock import MockProvider
from repoforge.providers.resilience import (
    CircuitBreaker,
    PersistentCircuitStateStore,
    ResilientStandbyProviderPool,
)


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

    admitted, token = breaker.try_acquire_with_probe()
    assert admitted is True
    assert token is not None
    assert breaker.try_acquire_with_probe() == (False, None)
    breaker.release_probe(token)
    assert breaker.try_acquire_with_probe()[0] is True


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


def test_transient_failure_is_recorded_before_terminal_standby_error():
    class AuthenticationProvider(MockProvider):
        def generate(self, prompt: str, system_prompt: str = "", **kwargs) -> str:
            raise ProviderAuthenticationError("invalid standby credential")

    primary = FlakyProvider(failing=True)
    standby = AuthenticationProvider(response="unused")
    pool = ResilientStandbyProviderPool(
        primary_name="primary",
        providers={"primary": primary, "standby": standby},
        standby_names=("standby",),
        failure_threshold=1,
        recovery_timeout=30,
    )

    import pytest

    with pytest.raises(ProviderAuthenticationError):
        pool.generate("task")

    assert pool.health()[0].state == "open"


def test_unexpected_half_open_exception_releases_probe_for_next_request():
    import pytest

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
    now[0] = 11.0

    original_generate = primary.generate

    def unexpected_error(prompt: str, system_prompt: str = "", **kwargs) -> str:
        raise ValueError("adapter input validation")

    primary.generate = unexpected_error
    with pytest.raises(ValueError, match="adapter input validation"):
        pool.generate("task")

    primary.generate = original_generate
    primary.failing = False
    assert pool.generate("task") == "recovered"


def test_open_primary_is_recorded_when_standby_handles_request():
    primary = FlakyProvider(failing=True)
    standby = FlakyProvider(response="standby")
    pool = ResilientStandbyProviderPool(
        primary_name="primary",
        providers={"primary": primary, "standby": standby},
        standby_names=("standby",),
        failure_threshold=1,
        recovery_timeout=60,
    )

    first = pool.generate_with_report("task")
    second = pool.generate_with_report("task")

    assert first.used_standby is True
    assert second.provider_name == "standby"
    assert second.used_standby is True
    assert second.attempts[0].provider_name == "primary"
    assert second.attempts[0].status == "skipped"
    assert second.attempts[0].error_type == "CircuitOpen"


def test_factory_rejects_provider_aliases_that_normalize_to_duplicates():
    import pytest

    class Factory:
        calls = 0

        def get(self, name: str, **kwargs):
            self.calls += 1
            return FlakyProvider()

    factory = Factory()
    with pytest.raises(ValueError, match="duplicates after normalization"):
        ResilientStandbyProviderPool.from_factory(
            primary_name="DeepSeek",
            standby_names=(" deepseek ",),
            factory=factory,
        )
    assert factory.calls == 0


def test_closed_request_cannot_release_another_requests_half_open_probe():
    now = [0.0]
    breaker = CircuitBreaker(
        "provider",
        failure_threshold=1,
        recovery_timeout=5,
        clock=lambda: now[0],
    )

    admitted, normal_token = breaker.try_acquire_with_probe()
    assert admitted is True
    assert normal_token is None
    breaker.record_failure(normal_token)

    now[0] = 6.0
    admitted, probe_token = breaker.try_acquire_with_probe()
    assert admitted is True
    assert probe_token is not None

    # A late cleanup from the original closed-state request must not clear
    # the probe reservation made by the later request.
    breaker.release_probe(normal_token)
    assert breaker.try_acquire_with_probe() == (False, None)

    breaker.release_probe(probe_token)
    assert breaker.try_acquire_with_probe()[0] is True


def test_retryable_provider_error_subclass_opens_the_circuit():
    class CustomConnectionError(ProviderConnectionError):
        pass

    class CustomFailingProvider(MockProvider):
        def generate(self, prompt: str, system_prompt: str = "", **kwargs) -> str:
            raise CustomConnectionError("custom transient outage")

    primary = CustomFailingProvider(response="unused")
    standby = FlakyProvider(response="standby")
    pool = ResilientStandbyProviderPool(
        primary_name="primary",
        providers={"primary": primary, "standby": standby},
        standby_names=("standby",),
        failure_threshold=1,
        recovery_timeout=30,
    )

    result = pool.generate_with_report("task")

    assert result.provider_name == "standby"
    assert pool.health()[0].state == "open"
    assert result.attempts[0].retryable is True


def test_persistent_circuit_state_survives_pool_recreation(tmp_path):
    now = [100.0]
    state_path = tmp_path / "provider-circuits.sqlite3"
    first_store = PersistentCircuitStateStore(state_path)
    first = CircuitBreaker(
        "primary",
        failure_threshold=1,
        recovery_timeout=30,
        clock=lambda: now[0],
        state_store=first_store,
    )

    first.record_failure()
    assert first.snapshot().state == "open"

    second_store = PersistentCircuitStateStore(state_path)
    second = CircuitBreaker(
        "primary",
        failure_threshold=1,
        recovery_timeout=30,
        clock=lambda: now[0],
        state_store=second_store,
    )
    assert second.try_acquire_with_probe() == (False, None)

    now[0] = 131.0
    admitted, token = second.try_acquire_with_probe()
    assert admitted is True
    assert isinstance(token, str)

    third = CircuitBreaker(
        "primary",
        failure_threshold=1,
        recovery_timeout=30,
        clock=lambda: now[0],
        state_store=PersistentCircuitStateStore(state_path),
    )
    assert third.try_acquire_with_probe() == (False, None)

    second.record_success(token)
    assert third.snapshot().state == "closed"


def test_persistent_circuit_state_reclaims_abandoned_probe_lease(tmp_path):
    now = [10.0]
    state_path = tmp_path / "provider-circuits.sqlite3"
    store = PersistentCircuitStateStore(state_path)
    breaker = CircuitBreaker(
        "primary",
        failure_threshold=1,
        recovery_timeout=5,
        clock=lambda: now[0],
        state_store=store,
    )
    breaker.record_failure()
    now[0] = 16.0
    admitted, abandoned_token = breaker.try_acquire_with_probe()
    assert admitted is True
    assert isinstance(abandoned_token, str)

    now[0] = 317.0
    recovered = CircuitBreaker(
        "primary",
        failure_threshold=1,
        recovery_timeout=5,
        clock=lambda: now[0],
        state_store=PersistentCircuitStateStore(state_path),
    )
    admitted, new_token = recovered.try_acquire_with_probe()
    assert admitted is True
    assert isinstance(new_token, str)
    assert new_token != abandoned_token

    # A late result from the abandoned process cannot clear the new probe.
    breaker.record_success(abandoned_token)
    assert recovered.try_acquire_with_probe() == (False, None)


def test_resilient_pool_reuses_persistent_state_across_instances(tmp_path):
    now = [100.0]
    state_path = tmp_path / "cli-circuit-state.sqlite3"
    primary = FlakyProvider(failing=True)
    standby = FlakyProvider(response="standby")

    first_pool = ResilientStandbyProviderPool(
        primary_name="primary",
        providers={"primary": primary, "standby": standby},
        standby_names=("standby",),
        failure_threshold=1,
        recovery_timeout=30,
        clock=lambda: now[0],
        state_store=PersistentCircuitStateStore(state_path),
    )
    assert first_pool.generate("first command") == "standby"
    assert len(primary.calls) == 1

    second_pool = ResilientStandbyProviderPool(
        primary_name="primary",
        providers={"primary": primary, "standby": standby},
        standby_names=("standby",),
        failure_threshold=1,
        recovery_timeout=30,
        clock=lambda: now[0],
        state_store=PersistentCircuitStateStore(state_path),
    )
    assert second_pool.generate("second command") == "standby"
    assert len(primary.calls) == 1

    now[0] = 131.0
    primary.failing = False
    recovered_pool = ResilientStandbyProviderPool(
        primary_name="primary",
        providers={"primary": primary, "standby": standby},
        standby_names=("standby",),
        failure_threshold=1,
        recovery_timeout=30,
        clock=lambda: now[0],
        state_store=PersistentCircuitStateStore(state_path),
    )
    assert recovered_pool.generate("recovery command") == "ok"
    assert len(primary.calls) == 2
    assert recovered_pool.health()[0].state == "closed"
