"""Transactional, policy-gated replacement of runtime resources.

The engine is deliberately backend-agnostic: callers provide compatibility,
state-transfer, activation, health-check, authorization, and rollback hooks.
It never starts processes, unloads models, or mutates hardware by itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock
from typing import Any, Callable


@dataclass(frozen=True, slots=True)
class SwapRequest:
    resource_id: str
    source: Any
    replacement: Any


@dataclass(frozen=True, slots=True)
class SwapResult:
    success: bool
    status: str
    resource_id: str
    reason: str
    audit_id: int


@dataclass(slots=True)
class SwapEngine:
    """Coordinate a guarded swap while preserving the current resource on failure."""

    audit_limit: int = 1000
    _active: dict[str, Any] = field(default_factory=dict, init=False, repr=False)
    _audit: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)
    _lock: RLock = field(default_factory=RLock, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.audit_limit < 1:
            raise ValueError("audit_limit must be at least 1")

    def register(self, resource_id: str, resource: Any) -> None:
        """Register an initial active resource; duplicate IDs are rejected."""
        if not isinstance(resource_id, str) or not resource_id.strip():
            raise ValueError("resource_id must be a non-empty string")
        with self._lock:
            if resource_id in self._active:
                raise ValueError(f"resource already registered: {resource_id}")
            self._active[resource_id] = resource

    def get_active(self, resource_id: str) -> Any:
        """Return the currently active resource for an ID."""
        with self._lock:
            if resource_id not in self._active:
                raise KeyError(resource_id)
            return self._active[resource_id]

    def audit_log(self) -> tuple[dict[str, Any], ...]:
        """Return an immutable snapshot of the bounded audit history."""
        with self._lock:
            return tuple(dict(event) for event in self._audit)

    def _record(self, request: SwapRequest, status: str, reason: str) -> int:
        event = {
            "audit_id": (self._audit[-1]["audit_id"] + 1) if self._audit else 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "resource_id": request.resource_id,
            "status": status,
            "reason": reason,
            "source_type": type(request.source).__name__,
            "replacement_type": type(request.replacement).__name__,
        }
        self._audit.append(event)
        if len(self._audit) > self.audit_limit:
            del self._audit[: len(self._audit) - self.audit_limit]
        return event["audit_id"]

    def swap(
        self,
        resource_id: str,
        replacement: Any,
        *,
        compatible: Callable[[Any, Any], bool],
        transfer_state: Callable[[Any, Any], Any] | None = None,
        activate: Callable[[Any, Any], bool] | None = None,
        healthy: Callable[[Any], bool] | None = None,
        authorize: Callable[[SwapRequest], bool] | None = None,
        rollback: Callable[[Any, Any, Any], None] | None = None,
    ) -> SwapResult:
        """Attempt a swap; publish the replacement only after activation and health pass.

        Callback exceptions fail closed. If activation has external side effects,
        provide a rollback callback that reverses them. The active-resource mapping
        itself is never changed until every gate succeeds.
        """
        with self._lock:
            if resource_id not in self._active:
                request = SwapRequest(resource_id, None, replacement)
                audit_id = self._record(request, "rejected", "resource is not registered")
                return SwapResult(
                    False, "rejected", resource_id, "resource is not registered", audit_id
                )

            current = self._active[resource_id]
            request = SwapRequest(resource_id, current, replacement)
            token: Any = None
            activation_started = False

            try:
                if replacement is current:
                    raise _SwapRejected("replacement is already active")
                if authorize is not None and authorize(request) is not True:
                    raise _SwapRejected("authorization denied")
                if compatible(current, replacement) is not True:
                    raise _SwapRejected("replacement is incompatible")
                if transfer_state is not None:
                    token = transfer_state(current, replacement)
                if activate is not None:
                    activation_started = True
                    if activate(replacement, token) is not True:
                        raise _SwapRejected("replacement activation failed")
                if healthy is not None and healthy(replacement) is not True:
                    raise _SwapRejected("replacement health check failed")

                self._active[resource_id] = replacement
                audit_id = self._record(request, "committed", "swap validated and committed")
                return SwapResult(
                    True, "committed", resource_id, "swap validated and committed", audit_id
                )
            except Exception as exc:
                rollback_status: str | None = None
                rollback_error: str | None = None
                if activation_started:
                    if rollback is None:
                        rollback_status = "rollback_unavailable"
                    else:
                        try:
                            rollback(current, replacement, token)
                        except Exception as rollback_exc:  # preserve original failure
                            rollback_error = type(rollback_exc).__name__
                            rollback_status = "rollback_failed"
                        else:
                            rollback_status = "rolled_back"
                if isinstance(exc, _SwapRejected):
                    reason = str(exc)
                else:
                    reason = f"callback failed: {type(exc).__name__}"
                if rollback_status == "rollback_unavailable":
                    reason = f"{reason}; no rollback callback was provided"
                elif rollback_error:
                    reason = f"{reason}; rollback callback failed: {rollback_error}"
                status = "rejected" if not activation_started else rollback_status
                audit_id = self._record(request, status, reason)
                return SwapResult(False, status, resource_id, reason, audit_id)


class _SwapRejected(Exception):
    """Expected fail-closed swap rejection."""
