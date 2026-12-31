"""RF-06.2: opt-in gVisor runtime for the existing hardened Docker sandbox.

The backend requires Docker's runsc runtime to be explicitly registered. It
never falls back to runc; missing runtime returns blocked_unisolated.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from repoforge.sandbox import DockerSandbox


class GVisorSandbox(DockerSandbox):
    """DockerSandbox variant that requires and explicitly selects runsc."""

    runtime_name = "runsc"

    @staticmethod
    def is_gvisor_available(*, timeout: float = 5.0) -> tuple[bool, str]:
        docker_bin = shutil.which("docker")
        if not docker_bin:
            return False, "docker CLI not found on PATH"
        try:
            probe = subprocess.run(
                [docker_bin, "info", "--format", "{{json .Runtimes}}"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, f"Docker runtime probe failed: {type(exc).__name__}"
        if probe.returncode != 0:
            return False, "Docker runtime inventory unavailable"
        try:
            runtimes = json.loads(probe.stdout or "{}")
        except json.JSONDecodeError:
            return False, "Docker returned malformed runtime inventory"
        if not isinstance(runtimes, dict) or "runsc" not in runtimes:
            return False, "gVisor runsc runtime is not registered with Docker"
        runsc_entry = runtimes["runsc"]
        if not isinstance(runsc_entry, dict) or not runsc_entry:
            return False, "gVisor runsc runtime entry is empty or malformed"
        has_valid_value = any(
            isinstance(val, str) and bool(val.strip()) for val in runsc_entry.values()
        )
        if not has_valid_value:
            return False, "gVisor runsc runtime entry has no valid executable or runtimeType"
        return True, "gVisor runsc runtime available"

    @staticmethod
    def is_available(*, timeout: float = 5.0) -> tuple[bool, str]:
        return GVisorSandbox.is_gvisor_available(timeout=timeout)

    def build_command(
        self,
        repo_path: str | Path,
        command: list[str],
        *,
        container_name: str | None = None,
    ) -> list[str]:
        docker_command = super().build_command(repo_path, command, container_name=container_name)
        docker_command[2:2] = ["--runtime=runsc"]
        return docker_command

    def run(
        self,
        repo_path: str | Path,
        command: list[str],
        *,
        timeout: int | None = None,
    ) -> dict[str, Any]:
        effective_timeout = timeout if timeout is not None else self.config.timeout_seconds
        if isinstance(effective_timeout, bool) or not 1 <= effective_timeout <= 1800:
            raise ValueError("timeout must be an integer between 1 and 1800 seconds")
        available, detail = self.is_gvisor_available()
        if not available:
            return {
                "status": "blocked_unisolated",
                "sandbox": "gvisor",
                "sandbox_available": False,
                "reason": detail,
                "fallback": "disabled",
                "command": command,
            }
        result = self._execute_container(
            repo_path,
            command,
            effective_timeout=effective_timeout,
            sandbox_label="gvisor",
        )
        result["sandbox"] = "gvisor"
        result["runtime"] = self.runtime_name
        result["fallback"] = "disabled"
        return result
