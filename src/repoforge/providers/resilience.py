"""Circuit-breaker protection for explicit model-provider standby routes."""

from __future__ import annotations

import os
import sqlite3
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from dataclasses import dataclass, replace
from typing import Any, Callable

from repoforge.providers.errors import ProviderError
from repoforge.providers.failover import (
    GenerationResult,
    ProviderAttempt,
    ProviderFailoverExhaustedError,
    StandbyProviderPool,
)


@dataclass(frozen=True)
class CircuitSnapshot:
    provider_name: str
    state: str
    consecutive_failures: int
    retry_after_seconds: float


class PersistentCircuitStateStore:
    """SQLite-backed breaker state shared by separate CLI invocations."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS provider_circuits (
                    provider_name TEXT PRIMARY KEY,
                    consecutive_failures INTEGER NOT NULL DEFAULT 0,
                    opened_at REAL,
                    probe_token TEXT,
                    probe_started_at REAL,
                    updated_at REAL NOT NULL
                )
                """
            )
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(provider_circuits)")
            }
            if "probe_started_at" not in columns:
                connection.execute(
                    "ALTER TABLE provider_circuits ADD COLUMN probe_started_at REAL"
                )
        if os.name != "nt":
            try:
                os.chmod(self.path.parent, 0o700)
                os.chmod(self.path, 0o600)
            except OSError:
                pass

    @classmethod
    def default(cls) -> "PersistentCircuitStateStore":
        """Return the per-user CLI circuit-state database."""
        return cls(Path.home() / ".repoforge" / "circuit-state.sqlite3")

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a configured SQLite connection and close it after the transaction."""
        connection = sqlite3.connect(self.path, timeout=10.0)
        try:
            connection.execute("PRAGMA busy_timeout = 10000")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def try_acquire(
        self,
        provider_name: str,
        *,
        recovery_timeout: float,
        now: float,
    ) -> tuple[bool, str | None]:
        """Atomically admit a closed call or reserve the single half-open probe."""
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                INSERT OR IGNORE INTO provider_circuits
                    (
                        provider_name,
                        consecutive_failures,
                        opened_at,
                        probe_token,
                        probe_started_at,
                        updated_at
                    )
                VALUES (?, 0, NULL, NULL, NULL, ?)
                """,
                (provider_name, now),
            )
            row = connection.execute(
                """
                SELECT opened_at, probe_token, probe_started_at
                FROM provider_circuits
                WHERE provider_name = ?
                """,
                (provider_name,),
            ).fetchone()
            opened_at, probe_token, probe_started_at = row
            if opened_at is None:
                return True, None
            if now - float(opened_at) < recovery_timeout:
                return False, None
            if probe_token is not None and probe_started_at is not None:
                probe_lease = max(300.0, recovery_timeout * 4)
                if now - float(probe_started_at) < probe_lease:
                    return False, None
            token = uuid.uuid4().hex
            connection.execute(
                """
                UPDATE provider_circuits
                SET probe_token = ?, probe_started_at = ?, updated_at = ?
                WHERE provider_name = ?
                """,
                (token, now, now, provider_name),
            )
            return True, token

    def release_probe(self, provider_name: str, token: object | None) -> None:
        if not isinstance(token, str):
            return
        with self._connection() as connection:
            connection.execute(
                """
                UPDATE provider_circuits
                SET probe_token = NULL, probe_started_at = NULL, updated_at = ?
                WHERE provider_name = ? AND probe_token = ?
                """,
                (time.time(), provider_name, token),
            )

    def record_success(self, provider_name: str, token: object | None) -> None:
        with self._connection() as connection:
            if isinstance(token, str):
                connection.execute(
                    """
                    UPDATE provider_circuits
                    SET consecutive_failures = 0, opened_at = NULL,
                        probe_token = NULL, probe_started_at = NULL, updated_at = ?
                    WHERE provider_name = ? AND probe_token = ?
                    """,
                    (time.time(), provider_name, token),
                )
            else:
                connection.execute(
                    """
                    UPDATE provider_circuits
                    SET consecutive_failures = 0, updated_at = ?
                    WHERE provider_name = ? AND opened_at IS NULL AND probe_token IS NULL
                    """,
                    (time.time(), provider_name),
                )

    def record_failure(
        self,
        provider_name: str,
        *,
        failure_threshold: int,
        token: object | None,
        now: float,
    ) -> None:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                INSERT OR IGNORE INTO provider_circuits
                    (
                        provider_name,
                        consecutive_failures,
                        opened_at,
                        probe_token,
                        probe_started_at,
                        updated_at
                    )
                VALUES (?, 0, NULL, NULL, NULL, ?)
                """,
                (provider_name, now),
            )
            row = connection.execute(
                """
                SELECT consecutive_failures, opened_at, probe_token, probe_started_at
                FROM provider_circuits
                WHERE provider_name = ?
                """,
                (provider_name,),
            ).fetchone()
            if row is None:
                return
            failures, opened_at, active_token, probe_started_at = row
            if token is not None and active_token != token:
                return
            failures = int(failures) + 1
            if token is not None or opened_at is not None or failures >= failure_threshold:
                opened_at = now
            connection.execute(
                """
                UPDATE provider_circuits
                SET consecutive_failures = ?, opened_at = ?, probe_token = ?,
                    probe_started_at = ?, updated_at = ?
                WHERE provider_name = ?
                """,
                (
                    failures,
                    opened_at,
                    None if token is not None else active_token,
                    None if token is not None else probe_started_at,
                    now,
                    provider_name,
                ),
            )

    def snapshot(
        self,
        provider_name: str,
        *,
        recovery_timeout: float,
        now: float,
    ) -> CircuitSnapshot:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT consecutive_failures, opened_at
                FROM provider_circuits
                WHERE provider_name = ?
                """,
                (provider_name,),
            ).fetchone()
        if row is None or row[1] is None:
            failures = 0 if row is None else int(row[0])
            return CircuitSnapshot(provider_name, "closed", failures, 0.0)
        failures, opened_at = int(row[0]), float(row[1])
        retry_after = max(0.0, recovery_timeout - (now - opened_at))
        return CircuitSnapshot(
            provider_name,
            "open" if retry_after > 0 else "half-open",
            failures,
            retry_after,
        )


class CircuitBreaker:
    """Thread-safe per-provider breaker with a single half-open probe."""

    def __init__(
        self,
        provider_name: str,
        *,
        failure_threshold: int = 2,
        recovery_timeout: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
        state_store: PersistentCircuitStateStore | None = None,
    ) -> None:
        if not provider_name.strip():
            raise ValueError("provider_name must not be empty")
        if (
            isinstance(failure_threshold, bool)
            or not isinstance(failure_threshold, int)
            or failure_threshold < 1
        ):
            raise ValueError("failure_threshold must be a positive integer")
        if (
            isinstance(recovery_timeout, bool)
            or not isinstance(recovery_timeout, (int, float))
            or recovery_timeout <= 0
        ):
            raise ValueError("recovery_timeout must be positive")
        self.provider_name = provider_name
        self.failure_threshold = int(failure_threshold)
        self.recovery_timeout = float(recovery_timeout)
        self._clock = clock
        self._state_store = state_store
        self._failures = 0
        self._opened_at: float | None = None
        self._probe_token: object | None = None
        self._legacy_probe_token: object | None = None
        self._lock = threading.Lock()

    def try_acquire_with_probe(self) -> tuple[bool, object | None]:
        """Admit a call and return a token only when this call reserves a probe."""
        if self._state_store is not None:
            return self._state_store.try_acquire(
                self.provider_name,
                recovery_timeout=self.recovery_timeout,
                now=self._clock(),
            )
        with self._lock:
            if self._opened_at is None:
                return True, None
            if self._clock() - self._opened_at < self.recovery_timeout:
                return False, None
            if self._probe_token is not None:
                return False, None
            token = object()
            self._probe_token = token
            return True, token

    def try_acquire(self) -> bool:
        """Compatibility wrapper for callers that only need an admission boolean."""
        allowed, token = self.try_acquire_with_probe()
        if token is not None:
            with self._lock:
                self._legacy_probe_token = token
        return allowed

    def release_probe(self, token: object | None = None) -> None:
        """Release only the half-open probe reserved by the matching request."""
        if self._state_store is not None:
            reservation = token if token is not None else self._legacy_probe_token
            self._state_store.release_probe(self.provider_name, reservation)
            if reservation is self._legacy_probe_token:
                self._legacy_probe_token = None
            return
        with self._lock:
            reservation = token if token is not None else self._legacy_probe_token
            if reservation is not None and reservation is self._probe_token:
                self._probe_token = None
            if reservation is self._legacy_probe_token:
                self._legacy_probe_token = None

    def record_success(self, token: object | None = None) -> None:
        if self._state_store is not None:
            reservation = token if token is not None else self._legacy_probe_token
            self._state_store.record_success(self.provider_name, reservation)
            if reservation is self._legacy_probe_token:
                self._legacy_probe_token = None
            return
        with self._lock:
            reservation = token if token is not None else self._legacy_probe_token
            if reservation is not None:
                if reservation is not self._probe_token:
                    return
                self._probe_token = None
                self._legacy_probe_token = None
                self._failures = 0
                self._opened_at = None
                return
            # A late success from a normal closed-state request must not close
            # a circuit opened by another request or clear its reserved probe.
            if self._opened_at is not None or self._probe_token is not None:
                return
            self._failures = 0

    def record_failure(self, token: object | None = None) -> None:
        if self._state_store is not None:
            reservation = token if token is not None else self._legacy_probe_token
            self._state_store.record_failure(
                self.provider_name,
                failure_threshold=self.failure_threshold,
                token=reservation,
                now=self._clock(),
            )
            if reservation is self._legacy_probe_token:
                self._legacy_probe_token = None
            return
        with self._lock:
            reservation = token if token is not None else self._legacy_probe_token
            if reservation is not None and reservation is not self._probe_token:
                return
            self._failures += 1
            if (
                self._failures >= self.failure_threshold
                or self._opened_at is not None
                or reservation is not None
            ):
                self._opened_at = self._clock()
            if reservation is not None:
                self._probe_token = None
                self._legacy_probe_token = None

    def snapshot(self) -> CircuitSnapshot:
        if self._state_store is not None:
            return self._state_store.snapshot(
                self.provider_name,
                recovery_timeout=self.recovery_timeout,
                now=self._clock(),
            )
        with self._lock:
            if self._opened_at is None:
                state, retry_after = "closed", 0.0
            else:
                retry_after = max(
                    0.0,
                    self.recovery_timeout - (self._clock() - self._opened_at),
                )
                state = "open" if retry_after > 0 else "half-open"
            return CircuitSnapshot(
                provider_name=self.provider_name,
                state=state,
                consecutive_failures=self._failures,
                retry_after_seconds=retry_after,
            )


class ResilientStandbyProviderPool:
    """Standby routing that temporarily removes repeatedly failing providers.

    The wrapped StandbyProviderPool remains responsible for classifying errors:
    authentication/configuration/request errors do not trigger provider fallback.
    This layer adds cooldown and one-at-a-time recovery probes.
    """

    def __init__(
        self,
        *,
        primary_name: str,
        providers: dict[str, Any],
        standby_names: tuple[str, ...] = (),
        allow_rate_limit_fallback: bool = False,
        failure_threshold: int = 2,
        recovery_timeout: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
        state_store: PersistentCircuitStateStore | None = None,
    ) -> None:
        raw_route = (primary_name,) + tuple(standby_names)
        if any(not isinstance(name, str) or not name.strip() for name in raw_route):
            raise ValueError("provider route names must be non-empty strings")
        route = tuple(name.strip().casefold() for name in raw_route)
        if len(route) != len(set(route)):
            raise ValueError("provider route cannot contain duplicates after normalization")
        normalized_providers = {
            name.strip().casefold(): provider for name, provider in providers.items()
        }
        missing = [name for name in route if name not in normalized_providers]
        if missing:
            raise ValueError(
                "provider route references unregistered providers: " + ", ".join(missing)
            )
        if not route:
            raise ValueError("at least one provider is required")
        self.route = route
        self.providers = {name: normalized_providers[name] for name in route}
        self.allow_rate_limit_fallback = allow_rate_limit_fallback
        self.breakers = {
            name: CircuitBreaker(
                name,
                failure_threshold=failure_threshold,
                recovery_timeout=recovery_timeout,
                clock=clock,
                state_store=state_store,
            )
            for name in route
        }

    @classmethod
    def from_factory(
        cls,
        *,
        primary_name: str,
        standby_names: tuple[str, ...] = (),
        model_overrides: dict[str, str] | None = None,
        timeout: float = 45.0,
        allow_rate_limit_fallback: bool = False,
        failure_threshold: int = 2,
        recovery_timeout: float = 30.0,
        factory: Any = None,
        state_store: PersistentCircuitStateStore | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> "ResilientStandbyProviderPool":
        """Build only explicitly named providers from the configured factory."""
        if factory is None:
            from repoforge.providers.factory import ProviderFactory

            factory = ProviderFactory()
        raw_names = (primary_name,) + tuple(standby_names)
        if any(not isinstance(name, str) or not name.strip() for name in raw_names):
            raise ValueError("provider route names must be non-empty strings")
        names = tuple(name.strip().casefold() for name in raw_names)
        if len(names) != len(set(names)):
            raise ValueError("provider route cannot contain duplicates after normalization")
        overrides = {
            key.strip().casefold(): value
            for key, value in (model_overrides or {}).items()
            if isinstance(key, str)
        }
        providers = {
            name: factory.get(name, model=overrides.get(name), timeout=timeout) for name in names
        }
        return cls(
            primary_name=names[0],
            providers=providers,
            standby_names=names[1:],
            allow_rate_limit_fallback=allow_rate_limit_fallback,
            failure_threshold=failure_threshold,
            recovery_timeout=recovery_timeout,
            state_store=state_store,
            clock=clock,
        )

    def _record_attempts(
        self,
        attempts: tuple[Any, ...],
        eligible: list[str],
        probe_tokens: dict[str, object],
    ) -> None:
        attempted = {attempt.provider_name for attempt in attempts}
        for name in eligible:
            if name not in attempted:
                self.breakers[name].release_probe(probe_tokens.get(name))
        for attempt in attempts:
            breaker = self.breakers[attempt.provider_name]
            token = probe_tokens.get(attempt.provider_name)
            if attempt.status == "success":
                breaker.record_success(token)
            elif attempt.retryable:
                breaker.record_failure(token)
            else:
                # A terminal provider error must not strand this request's probe.
                breaker.release_probe(token)

    def generate_with_report(
        self,
        prompt: str,
        system_prompt: str = "",
        **kwargs: Any,
    ) -> GenerationResult:
        eligible: list[str] = []
        probe_tokens: dict[str, object] = {}
        for name in self.route:
            allowed, token = self.breakers[name].try_acquire_with_probe()
            if allowed:
                eligible.append(name)
                if token is not None:
                    probe_tokens[name] = token
        if not eligible:
            snapshots = [self.breakers[name].snapshot() for name in self.route]
            raise ProviderFailoverExhaustedError(
                tuple(
                    ProviderAttempt(
                        provider_name=item.provider_name,
                        model="unknown",
                        status="skipped",
                        error_type="CircuitOpen",
                    )
                    for item in snapshots
                )
            ) from None

        pool = StandbyProviderPool(
            primary_name=eligible[0],
            providers=self.providers,
            standby_names=tuple(eligible[1:]),
            allow_rate_limit_fallback=self.allow_rate_limit_fallback,
        )
        try:
            result = pool.generate_with_report(prompt, system_prompt, **kwargs)
        except ProviderFailoverExhaustedError as exc:
            self._record_attempts(exc.attempts, eligible, probe_tokens)
            raise
        except ProviderError as exc:
            # Record transient failures that preceded a terminal provider error.
            attempts = getattr(exc, "attempts", ())
            if attempts:
                self._record_attempts(tuple(attempts), eligible, probe_tokens)
            else:
                for name in eligible:
                    self.breakers[name].release_probe(probe_tokens.get(name))
            raise
        except Exception:
            # Unexpected adapter/programming errors must release every reserved probe.
            for name in eligible:
                self.breakers[name].release_probe()
            raise
        self._record_attempts(result.attempts, eligible, probe_tokens)

        if eligible[0] != self.route[0]:
            skipped: list[ProviderAttempt] = []
            for name in self.route:
                if name == eligible[0]:
                    break
                if name not in eligible:
                    skipped.append(
                        ProviderAttempt(
                            provider_name=name,
                            model="unknown",
                            status="skipped",
                            error_type="CircuitOpen",
                        )
                    )
            if skipped:
                result = replace(result, attempts=tuple(skipped) + result.attempts)
        return result

    def generate(self, prompt: str, system_prompt: str = "", **kwargs: Any) -> str:
        return self.generate_with_report(prompt, system_prompt, **kwargs).text

    def health(self) -> list[CircuitSnapshot]:
        return [self.breakers[name].snapshot() for name in self.route]
