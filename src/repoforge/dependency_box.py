"""Shared pip download cache with isolated per-repository environments.

DependencyBox shares immutable pip download artifacts, never site-packages.
Each target repository must own its own .venv or venv.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Sequence


class DependencyBoxError(RuntimeError):
    """Raised when a dependency operation cannot be performed safely."""


def default_cache_dir() -> Path:
    """Return a user-scoped cache path without requiring third-party packages."""
    if os.name == "nt":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return root / "RepoForge" / "DependencyBox" / "pip"
    root = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return root / "repoforge" / "dependency-box" / "pip"


def resolve_repository(path: str | Path) -> Path:
    """Resolve an existing repository directory and reject symlink targets."""
    candidate = Path(path).expanduser()
    if candidate.is_symlink():
        raise DependencyBoxError("Repository path must not be a symlink.")
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise DependencyBoxError(f"Cannot resolve repository: {exc}") from exc
    if not resolved.is_dir():
        raise DependencyBoxError("Target must be a repository directory.")
    if not (resolved / ".git").exists():
        raise DependencyBoxError("Target directory does not contain a .git entry.")
    return resolved


def find_venv_python(repo: Path) -> Path:
    """Find an existing repository-local virtual environment; never use global Python."""
    candidates = (
        repo / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"),
        repo / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"),
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise DependencyBoxError(
        "No repository virtual environment found. Create .venv first; "
        "DependencyBox will not install into global Python."
    )


class DependencyBox:
    """Route pip operations through one shared cache while preserving repo isolation."""

    def __init__(self, cache_dir: str | Path | None = None) -> None:
        self.cache_dir = Path(cache_dir or default_cache_dir()).expanduser().resolve()

    def _run(self, command: Sequence[str], *, timeout: int = 600) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PIP_CACHE_DIR"] = str(self.cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        try:
            return subprocess.run(
                list(command),
                env=env,
                text=True,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise DependencyBoxError(f"Package operation timed out after {timeout}s.") from exc
        except OSError as exc:
            raise DependencyBoxError(f"Could not start package manager: {exc}") from exc

    def install(
        self,
        repository: str | Path,
        requirements: str | Path = "requirements.txt",
        *,
        dry_run: bool = False,
        timeout: int = 600,
    ) -> subprocess.CompletedProcess[str]:
        """Install declared requirements into the target's own venv using shared pip cache."""
        repo = resolve_repository(repository)
        requirements_path = Path(requirements)
        if not requirements_path.is_absolute():
            requirements_path = repo / requirements_path
        if requirements_path.is_symlink() or not requirements_path.is_file():
            raise DependencyBoxError("Requirements file is missing or is a symlink.")
        try:
            requirements_path.resolve(strict=True).relative_to(repo)
        except ValueError as exc:
            raise DependencyBoxError("Requirements file must remain inside the target repo.") from exc

        python = find_venv_python(repo)
        command = [str(python), "-m", "pip", "install", "--cache-dir", str(self.cache_dir)]
        if dry_run:
            command.append("--dry-run")
        command.extend(["-r", str(requirements_path)])
        return self._run(command, timeout=timeout)

    def cache_info(self) -> subprocess.CompletedProcess[str]:
        """Report shared pip cache usage."""
        return self._run([sys.executable, "-m", "pip", "cache", "info"])

    def cache_list(self) -> subprocess.CompletedProcess[str]:
        """List cached package artifacts."""
        return self._run([sys.executable, "-m", "pip", "cache", "list"])

    def clean(self, *, confirm: bool = False) -> subprocess.CompletedProcess[str]:
        """Purge the shared pip cache only after explicit confirmation."""
        if not confirm:
            raise DependencyBoxError("Cache purge requires explicit confirmation.")
        return self._run([sys.executable, "-m", "pip", "cache", "purge"])
