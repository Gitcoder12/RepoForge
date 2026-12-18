"""Fail-closed policy primitives for isolated repository execution.

This module describes and validates a sandbox request. It deliberately does
not launch containers: a policy object is not a security boundary until a
trusted runtime enforces every field.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import FrozenSet


@dataclass(frozen=True)
class IronBoxPolicy:
    """Least-privilege execution limits for one untrusted task."""

    network_enabled: bool = False
    read_only_root: bool = True
    allow_host_home: bool = False
    allow_docker_socket: bool = False
    cpu_limit: float = 1.0
    memory_mb: int = 512
    pids_limit: int = 128
    timeout_seconds: int = 120
    writable_paths: tuple[str, ...] = field(default_factory=tuple)
    allowed_environment: FrozenSet[str] = frozenset(
        {"PATH", "LANG", "LC_ALL", "PYTHONPATH", "CI"}
    )

    def validate(self) -> None:
        """Reject unsafe or nonsensical policy values."""
        if self.network_enabled:
            raise ValueError("network access requires an explicit future capability")
        if not self.read_only_root:
            raise ValueError("root filesystem must remain read-only")
        if self.allow_host_home or self.allow_docker_socket:
            raise ValueError("host home and container socket mounts are forbidden")
        if not 0 < self.cpu_limit <= 8:
            raise ValueError("cpu_limit must be in (0, 8]")
        if not 64 <= self.memory_mb <= 32768:
            raise ValueError("memory_mb must be between 64 and 32768")
        if not 16 <= self.pids_limit <= 4096:
            raise ValueError("pids_limit must be between 16 and 4096")
        if not 1 <= self.timeout_seconds <= 3600:
            raise ValueError("timeout_seconds must be between 1 and 3600")
        for raw in self.writable_paths:
            path = PurePosixPath(raw)
            if path.is_absolute() or ".." in path.parts or not raw.strip():
                raise ValueError(f"writable path must be relative and traversal-free: {raw!r}")
            if raw == ".":
                raise ValueError("the entire workspace cannot be writable by default")

    def to_runtime_spec(self) -> dict[str, object]:
        """Return an explicit runtime-neutral spec for a trusted adapter."""
        self.validate()
        return {
            "network": "none",
            "rootfs_read_only": True,
            "mount_host_home": False,
            "mount_container_socket": False,
            "cpu_limit": self.cpu_limit,
            "memory_mb": self.memory_mb,
            "pids_limit": self.pids_limit,
            "timeout_seconds": self.timeout_seconds,
            "writable_paths": list(self.writable_paths),
            "allowed_environment": sorted(self.allowed_environment),
        }
