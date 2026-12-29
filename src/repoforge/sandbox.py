"""Hardened opt-in Docker OS-sandbox runner for target repository test execution.

Security model and honest boundaries:
- Target repositories remain untrusted code. Host execution stays strictly
  fail-closed (`blocked_unisolated`) whenever Docker is absent or `--sandbox docker`
  is not explicitly enabled.
- When `--sandbox docker` is explicitly enabled, commands run inside an ephemeral
  container configured with `--network=none`, `--read-only`, `--cap-drop=ALL`,
  `--security-opt=no-new-privileges`, bounded `--pids-limit`, `--memory`, `--cpus`,
  a read-only workspace mount (`/workspace:ro`), zero host environment secrets,
  and a wall-clock timeout with forced container cleanup.
- Container isolation depends on the host kernel and container runtime; this does
  not claim VM-level or hardware-enforced isolation beyond the tested Docker flags.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_SANDBOX_OUTPUT_BYTES = 8_000
_IMAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:@-]{0,127}$")
_RESOURCE_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)?[kmgKMG]?$")


@dataclass(frozen=True)
class DockerSandboxConfig:
    """Hardened container resource and security limits."""

    image: str = "python:3.12-slim"
    memory: str = "512m"
    cpus: str = "1.0"
    pids_limit: int = 128
    tmpfs_size: str = "64m"
    timeout_seconds: int = 120

    def validate(self) -> None:
        if not _IMAGE_RE.match(self.image):
            raise ValueError(f"Invalid container image reference: {self.image!r}")
        if not _RESOURCE_RE.match(self.memory):
            raise ValueError(f"Invalid memory limit: {self.memory!r}")
        if not _RESOURCE_RE.match(self.cpus):
            raise ValueError(f"Invalid CPU limit: {self.cpus!r}")
        if not _RESOURCE_RE.match(self.tmpfs_size):
            raise ValueError(f"Invalid tmpfs size: {self.tmpfs_size!r}")
        if isinstance(self.pids_limit, bool) or not 8 <= self.pids_limit <= 4096:
            raise ValueError("pids_limit must be between 8 and 4096")
        if isinstance(self.timeout_seconds, bool) or not 1 <= self.timeout_seconds <= 1800:
            raise ValueError("timeout_seconds must be between 1 and 1800")


class DockerSandbox:
    """Execute a target command inside an ephemeral, hardened Docker container."""

    def __init__(self, config: DockerSandboxConfig | None = None) -> None:
        self.config = config or DockerSandboxConfig()
        self.config.validate()

    @staticmethod
    def is_available(*, timeout: float = 5.0) -> tuple[bool, str]:
        """Return (available, detail) for the local Docker daemon."""
        docker_bin = shutil.which("docker")
        if not docker_bin:
            return False, "docker CLI not found on PATH"
        try:
            probe = subprocess.run(
                [docker_bin, "info", "--format", "{{.ServerVersion}}"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return False, f"docker daemon probe failed: {type(exc).__name__}"
        if probe.returncode != 0:
            detail = (probe.stderr or probe.stdout or "docker daemon unreachable").strip()
            return False, detail[:240]
        return True, f"docker {probe.stdout.strip()}"

    def build_command(
        self,
        repo_path: str | Path,
        command: list[str],
        *,
        container_name: str | None = None,
    ) -> list[str]:
        """Build the exact hardened `docker run` CLI invocation (zero host secrets)."""
        if not command or not all(
            isinstance(arg, str) and arg and "\x00" not in arg for arg in command
        ):
            raise ValueError("command must be a non-empty list of non-empty safe strings")
        resolved_repo = Path(repo_path).expanduser().resolve()
        if not resolved_repo.is_dir():
            raise ValueError(f"repo_path must be an existing directory: {repo_path}")
        repo_str = str(resolved_repo)
        if any(ch in repo_str for ch in ("\x00", "\n", "\r")):
            raise ValueError("repo_path contains unsafe control characters")
        if os.name != "nt" and ":" in repo_str:
            raise ValueError("POSIX repo_path containing ':' cannot be safely bind-mounted")

        self.config.validate()
        name = container_name or f"repoforge-sbx-{uuid.uuid4().hex[:12]}"
        return [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--network=none",
            "--ipc=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--ulimit",
            "nofile=256:256",
            f"--pids-limit={self.config.pids_limit}",
            f"--memory={self.config.memory}",
            f"--cpus={self.config.cpus}",
            "--tmpfs",
            f"/tmp:rw,noexec,nosuid,size={self.config.tmpfs_size}",
            "--user",
            "65534:65534",
            "-e",
            "HOME=/tmp",
            "-e",
            "CI=1",
            "-e",
            "NO_COLOR=1",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "PIP_DISABLE_PIP_VERSION_CHECK=1",
            "-e",
            "PYTHONPATH=/workspace:/workspace/src",
            "-v",
            f"{repo_str}:/workspace:ro",
            "-w",
            "/workspace",
            self.config.image,
            *command,
        ]

    def run(
        self,
        repo_path: str | Path,
        command: list[str],
        *,
        timeout: int | None = None,
    ) -> dict[str, Any]:
        """Run a command inside the hardened container, failing closed if Docker is absent."""
        effective_timeout = timeout if timeout is not None else self.config.timeout_seconds
        if isinstance(effective_timeout, bool) or not 1 <= effective_timeout <= 1800:
            raise ValueError("timeout must be an integer between 1 and 1800 seconds")

        available, detail = self.is_available()
        if not available:
            return {
                "status": "blocked_unisolated",
                "sandbox": "docker",
                "sandbox_available": False,
                "reason": f"Docker sandbox unavailable: {detail}",
                "command": command,
            }

        container_name = f"repoforge-sbx-{uuid.uuid4().hex[:12]}"
        docker_cmd = self.build_command(repo_path, command, container_name=container_name)
        started = time.monotonic()
        try:
            completed = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=effective_timeout,
                check=False,
            )
            combined = ((completed.stdout or "") + (completed.stderr or ""))[
                -MAX_SANDBOX_OUTPUT_BYTES:
            ]
            return {
                "status": "passed" if completed.returncode == 0 else "failed",
                "sandbox": "docker",
                "sandbox_available": True,
                "image": self.config.image,
                "return_code": completed.returncode,
                "duration_seconds": round(time.monotonic() - started, 3),
                "output": combined,
                "command": command,
            }
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                capture_output=True,
                timeout=10,
                check=False,
            )
            return {
                "status": "timed_out",
                "sandbox": "docker",
                "sandbox_available": True,
                "image": self.config.image,
                "timeout_seconds": effective_timeout,
                "duration_seconds": round(time.monotonic() - started, 3),
                "output": "",
                "command": command,
            }
        except OSError as exc:
            return {
                "status": "blocked_unisolated",
                "sandbox": "docker",
                "sandbox_available": False,
                "reason": f"Failed to invoke Docker: {exc}",
                "command": command,
            }
