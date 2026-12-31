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
ECOSYSTEM_DEFAULT_IMAGES: dict[str, str] = {
    "python": "python:3.12-slim",
    "javascript": "node:22-slim",
    "go": "golang:1.22-alpine",
    "rust": "rust:1.80-slim",
    "cpp": "gcc:13",
}


def resolve_ecosystem_image(ecosystem: str | None, requested_image: str) -> str:
    """Resolve 'auto' or default Python image to the matching ecosystem container image."""
    eco = (ecosystem or "python").strip().lower()
    if requested_image in {"auto", ""} or (
        requested_image == "python:3.12-slim"
        and eco != "python"
        and eco in ECOSYSTEM_DEFAULT_IMAGES
    ):
        return ECOSYSTEM_DEFAULT_IMAGES.get(eco, "python:3.12-slim")
    return requested_image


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


_DANGEROUS_PIP_FLAG_RE = re.compile(
    r"(?:^|\s)(?:-i|-f|-e|-r|-c|--index-url|--extra-index-url|--find-links|--editable|"
    r"--trusted-host|--requirement|--constraint|--config-settings|--global-option|"
    r"--install-option)(?:=|\s|$)",
    re.IGNORECASE,
)
_DANGEROUS_DEP_URI_RE = re.compile(
    r"(?i)(?:^|\s|@)\s*(?:https?://|file://|ssh://|(?:git|hg|svn|bzr)\+)"
)


def _check_requirement_spec(spec: str, source: str) -> str | None:
    """Return an error reason if a requirement line/spec contains dangerous directives or URIs."""
    cleaned = spec.strip()
    if not cleaned:
        return None
    if cleaned.startswith("-"):
        return f"{source}: pip option/directive not allowed ({cleaned[:80]!r})"
    if _DANGEROUS_PIP_FLAG_RE.search(cleaned):
        return f"{source}: dangerous pip flag not allowed ({cleaned[:80]!r})"
    if _DANGEROUS_DEP_URI_RE.search(cleaned):
        return f"{source}: remote/VCS/file URL dependency not allowed ({cleaned[:80]!r})"
    if (
        cleaned.startswith(("/", "..", "./", ".\\", "~"))
        or re.match(r"^[A-Za-z]:[/\\]", cleaned)
        or "://" in cleaned
    ):
        return f"{source}: local path or URI dependency not allowed ({cleaned[:80]!r})"
    if "@" in cleaned:
        rhs = cleaned.split("@", 1)[1].strip()
        if rhs.startswith(("/", "..", "./", ".\\", "~")) or "://" in rhs:
            return f"{source}: direct reference dependency not allowed ({cleaned[:80]!r})"
    return None


def _extract_pyproject_deps_fallback(text: str) -> list[str]:
    """Minimal Python 3.10 TOML dependency extractor when tomllib/tomli is unavailable."""
    deps: list[str] = []
    section = ""
    in_array = False
    for raw_line in text.splitlines():
        line = re.sub(r"(?<!\\)#.*$", "", raw_line).strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]") and not in_array:
            section = line.strip("[]").strip()
            continue
        if section in {"project", "build-system"}:
            if not in_array and re.match(r"^(dependencies|requires)\s*=\s*\[", line):
                in_array = True
                bracket_part = line.split("[", 1)[1]
                deps.extend(re.findall(r'["\']([^"\']+)["\']', bracket_part))
                if "]" in bracket_part:
                    in_array = False
            elif in_array:
                deps.extend(re.findall(r'["\']([^"\']+)["\']', line))
                if "]" in line:
                    in_array = False
        elif section == "project.optional-dependencies":
            if not in_array and "=" in line and "[" in line:
                in_array = True
                bracket_part = line.split("[", 1)[1]
                deps.extend(re.findall(r'["\']([^"\']+)["\']', bracket_part))
                if "]" in bracket_part:
                    in_array = False
            elif in_array:
                deps.extend(re.findall(r'["\']([^"\']+)["\']', line))
                if "]" in line:
                    in_array = False
    return deps


def validate_python_dependency_manifests(manifests: list[tuple[str, bytes]]) -> list[str]:
    """Validate requirements*.txt and pyproject.toml against dangerous pip directives/URLs."""
    toml_loader: Any = None
    try:
        import tomllib as _tomllib

        toml_loader = _tomllib
    except ModuleNotFoundError:
        try:
            import tomli as _tomli  # type: ignore[import-not-found]

            toml_loader = _tomli
        except ModuleNotFoundError:
            toml_loader = None

    violations: list[str] = []
    for name, data in manifests:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            violations.append(f"{name}: non-UTF-8 manifest is not allowed")
            continue
        if name.endswith(".txt"):
            logical_lines: list[str] = []
            buf = ""
            for raw_line in text.splitlines():
                stripped = raw_line.strip()
                if stripped.endswith("\\"):
                    buf += stripped[:-1] + " "
                    continue
                logical_lines.append((buf + stripped).strip())
                buf = ""
            if buf.strip():
                logical_lines.append(buf.strip())
            for line_no, line in enumerate(logical_lines, 1):
                no_comment = re.sub(r"(?:^|\s)#.*$", "", line).strip()
                if not no_comment:
                    continue
                err = _check_requirement_spec(no_comment, f"{name}:{line_no}")
                if err:
                    violations.append(err)
        elif name == "pyproject.toml":
            deps: list[Any] = []
            if toml_loader is not None:
                try:
                    parsed = toml_loader.loads(text)
                except Exception as exc:
                    violations.append(f"{name}: invalid TOML ({exc})")
                    continue
                project = parsed.get("project") if isinstance(parsed, dict) else None
                if isinstance(project, dict):
                    deps.extend(project.get("dependencies") or [])
                    opt = project.get("optional-dependencies")
                    if isinstance(opt, dict):
                        for group_deps in opt.values():
                            if isinstance(group_deps, list):
                                deps.extend(group_deps)
                build_sys = parsed.get("build-system") if isinstance(parsed, dict) else None
                if isinstance(build_sys, dict):
                    deps.extend(build_sys.get("requires") or [])
            else:
                deps = _extract_pyproject_deps_fallback(text)
            for dep in deps:
                if not isinstance(dep, str):
                    violations.append(f"{name}: non-string dependency entry")
                    continue
                err = _check_requirement_spec(dep, name)
                if err:
                    violations.append(err)
    return violations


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
            "COVERAGE_FILE=/tmp/.coverage",
            "-e",
            "RUFF_CACHE_DIR=/tmp/.ruff_cache",
            "-e",
            "MYPY_CACHE_DIR=/tmp/.mypy_cache",
            "-e",
            "NPM_CONFIG_CACHE=/tmp/.npm",
            "-e",
            "CARGO_TARGET_DIR=/tmp/cargo-target",
            "-e",
            "GOCACHE=/tmp/gocache",
            "-e",
            "PYTHONPATH=/workspace:/workspace/src",
            "-v",
            f"{repo_str}:/workspace:ro",
            "-w",
            "/workspace",
            self.config.image,
            *command,
        ]

    def _execute_container(
        self,
        repo_path: str | Path,
        command: list[str],
        *,
        effective_timeout: int,
        sandbox_label: str = "docker",
    ) -> dict[str, Any]:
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
                "sandbox": sandbox_label,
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
                "sandbox": sandbox_label,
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
                "sandbox": sandbox_label,
                "sandbox_available": False,
                "reason": f"Failed to invoke Docker: {exc}",
                "command": command,
            }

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
        return self._execute_container(
            repo_path,
            command,
            effective_timeout=effective_timeout,
            sandbox_label="docker",
        )

    @staticmethod
    def prepare_dependency_image(
        repo_path: str | Path,
        *,
        base_image: str = "python:3.12-slim",
        timeout: int = 180,
    ) -> dict[str, Any]:
        """Build or reuse a cached local Docker image with the repo's Python deps preinstalled.

        Test execution STILL runs inside `--network=none --read-only --cap-drop=ALL` using
        the resulting tag; network access happens only during this explicit opt-in build step.
        """
        if not _IMAGE_RE.match(base_image):
            raise ValueError(f"Invalid base_image: {base_image!r}")
        resolved = Path(repo_path).expanduser().resolve()
        if not resolved.is_dir():
            raise ValueError(f"repo_path must be an existing directory: {repo_path}")

        py_manifests = ("pyproject.toml", "requirements.txt", "requirements-dev.txt")
        node_manifests = ("package.json", "package-lock.json")
        py_present: list[tuple[str, bytes]] = []
        node_present: list[tuple[str, bytes]] = []
        for name in py_manifests:
            fp = resolved / name
            if fp.is_file() and not fp.is_symlink():
                py_present.append((name, fp.read_bytes()))
        for name in node_manifests:
            fp = resolved / name
            if fp.is_file() and not fp.is_symlink():
                node_present.append((name, fp.read_bytes()))

        if py_present:
            violations = validate_python_dependency_manifests(py_present)
            if violations:
                raise ValueError(
                    "Unsafe dependency manifest rejected before docker build: "
                    + "; ".join(violations)
                )

        available, detail = DockerSandbox.is_available()
        if not available:
            return {"ready": False, "image": base_image, "cached": False, "detail": detail}

        if py_present:
            eco = "python"
            present = py_present
            effective_base = base_image
        elif node_present:
            eco = "javascript"
            present = node_present
            effective_base = resolve_ecosystem_image("javascript", base_image)
        else:
            return {
                "ready": True,
                "image": base_image,
                "cached": True,
                "detail": "no_dependency_manifests_using_base_image",
            }

        import hashlib
        import tempfile

        hasher = hashlib.sha256(f"{eco}:{effective_base}".encode("utf-8"))
        for name, data in present:
            hasher.update(name.encode("utf-8"))
            hasher.update(b"\x00")
            hasher.update(data)
        tag = f"repoforge-deps:{hasher.hexdigest()[:12]}"

        probe = subprocess.run(
            ["docker", "image", "inspect", tag],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if probe.returncode == 0:
            return {
                "ready": True,
                "image": tag,
                "ecosystem": eco,
                "cached": True,
                "detail": "reused_cached_image",
            }

        with tempfile.TemporaryDirectory(prefix="repoforge-depimg-") as tmp:
            ctx = Path(tmp)
            if eco == "javascript":
                lines = [f"FROM {effective_base}", "WORKDIR /deps"]
                for name, data in present:
                    (ctx / name).write_bytes(data)
                    lines.append(f"COPY {name} /deps/{name}")
                has_lock = any(name == "package-lock.json" for name, _ in present)
                install_cmd = (
                    "npm ci --ignore-scripts --no-audit --no-fund"
                    if has_lock
                    else "npm install --ignore-scripts --no-audit --no-fund"
                )
                lines.append(f"RUN {install_cmd}")
                lines.append("ENV NODE_PATH=/deps/node_modules PATH=/deps/node_modules/.bin:$PATH")
            else:
                lines = [
                    f"FROM {effective_base}",
                    "WORKDIR /deps",
                    "RUN pip install --no-cache-dir pytest",
                ]
                for name, data in present:
                    (ctx / name).write_bytes(data)
                    lines.append(f"COPY {name} /deps/{name}")
                if any(name == "requirements.txt" for name, _ in present):
                    lines.append("RUN pip install --no-cache-dir -r /deps/requirements.txt")
                if any(name == "requirements-dev.txt" for name, _ in present):
                    lines.append("RUN pip install --no-cache-dir -r /deps/requirements-dev.txt")
                if any(name == "pyproject.toml" for name, _ in present):
                    lines.append(
                        'RUN python -c "import pathlib,subprocess,sys,tomllib;'
                        "d=tomllib.loads(pathlib.Path('/deps/pyproject.toml').read_text());"
                        "p=d.get('project',{});"
                        "deps=list(p.get('dependencies',[]))"
                        "+list(p.get('optional-dependencies',{}).get('dev',[]));"
                        "deps=[x for x in deps if isinstance(x,str) and x.strip()];"
                        "subprocess.check_call([sys.executable,'-m','pip','install',"
                        "'--no-cache-dir',*deps]) if deps else None\""
                    )
            (ctx / "Dockerfile").write_text("\n".join(lines) + "\n", encoding="utf-8")

            try:
                build = subprocess.run(
                    ["docker", "build", "-q", "-t", tag, str(ctx)],
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                return {
                    "ready": False,
                    "image": effective_base,
                    "ecosystem": eco,
                    "cached": False,
                    "detail": f"docker build failed: {type(exc).__name__}",
                }
            if build.returncode != 0:
                err = (build.stderr or build.stdout or "docker build failed").strip()[:400]
                return {
                    "ready": False,
                    "image": effective_base,
                    "ecosystem": eco,
                    "cached": False,
                    "detail": err,
                }

        return {
            "ready": True,
            "image": tag,
            "ecosystem": eco,
            "cached": False,
            "detail": "built_dependency_image",
        }
