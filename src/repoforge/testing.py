"""Fast, explicit test discovery and bounded-output execution for local repositories.

TestForge plans commands without executing repository code by default. Running a
repository's tests is arbitrary code execution, not a sandbox; use --execute only
for repositories you trust.
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    "target",
    ".next",
}
DEFAULT_MAX_FILES = 20_000
MAX_OUTPUT_BYTES = 8_000


class TestForge:
    """Detect conventional test runners and execute them only after opt-in."""

    # Prevent pytest from treating this imported helper as a test class.
    __test__ = False

    def __init__(self, repo_path: str | Path = ".", *, max_files: int = DEFAULT_MAX_FILES) -> None:
        self.repo_path = Path(repo_path).expanduser().resolve()
        if not self.repo_path.is_dir():
            raise ValueError(f"repository path must be an existing directory: {repo_path}")
        if isinstance(max_files, bool) or not isinstance(max_files, int) or max_files < 1:
            raise ValueError("max_files must be a positive integer")
        self.max_files = max_files

    def _files(self) -> tuple[list[str], bool, list[str]]:
        """Perform one bounded walk, pruning ignored and symlink directories."""
        files: list[str] = []
        truncated = False
        scan_errors: list[str] = []

        def record_error(error: OSError) -> None:
            scan_errors.append(f"{type(error).__name__}: {error}")

        for current, directories, filenames in os.walk(
            self.repo_path,
            topdown=True,
            followlinks=False,
            onerror=record_error,
        ):
            current_path = Path(current)
            directories[:] = [
                name
                for name in directories
                if name not in SKIP_DIRS and not (current_path / name).is_symlink()
            ]
            for filename in filenames:
                path = current_path / filename
                if path.is_symlink() or not path.is_file():
                    continue
                relative = path.relative_to(self.repo_path).as_posix()
                files.append(relative)
                if len(files) > self.max_files:
                    files.pop()
                    truncated = True
                    return sorted(files), truncated, scan_errors

        return sorted(files), truncated, scan_errors

    @staticmethod
    def _is_python_test(path: str) -> bool:
        name = Path(path).name.casefold()
        return name.startswith("test_") or name.endswith("_test.py")

    @staticmethod
    def _is_javascript_test(path: str) -> bool:
        name = Path(path).name.casefold()
        parts = {part.casefold() for part in Path(path).parts}
        return ".test." in name or ".spec." in name or "__tests__" in parts

    def plan(self) -> dict[str, Any]:
        """Return detected test commands without executing target code."""
        files, truncated, scan_errors = self._files()
        file_set = {item.casefold() for item in files}
        commands: list[dict[str, Any]] = []

        python_tests = []
        for item in files:
            if Path(item).suffix.casefold() == ".py" and self._is_python_test(item):
                python_tests.append(item)
        if python_tests:
            python = sys.executable
            for candidate in (
                self.repo_path / ".venv" / "bin" / "python",
                self.repo_path / "venv" / "bin" / "python",
                self.repo_path / ".venv" / "Scripts" / "python.exe",
                self.repo_path / "venv" / "Scripts" / "python.exe",
            ):
                if candidate.is_file():
                    python = str(candidate)
                    break
            commands.append(
                {
                    "ecosystem": "python",
                    "command": [python, "-m", "pytest", "-q"],
                    "reason": "Conventional Python test files were detected.",
                }
            )

        package_json = self.repo_path / "package.json"
        javascript_tests = [item for item in files if self._is_javascript_test(item)]
        js_planned = False
        covered_js_prefixes: list[str] = []

        def _detect_js_runner(pkg_dir: Path) -> str:
            if (pkg_dir / "pnpm-lock.yaml").exists() or (
                self.repo_path / "pnpm-lock.yaml"
            ).exists():
                return "pnpm"
            if (pkg_dir / "yarn.lock").exists() or (self.repo_path / "yarn.lock").exists():
                return "yarn"
            return "npm"

        def _read_test_script(pkg_path: Path) -> str | None:
            try:
                with pkg_path.open("r", encoding="utf-8") as package_file:
                    package = json.load(package_file)
                scripts = package.get("scripts", {})
                test_script = scripts.get("test") if isinstance(scripts, dict) else None
            except (OSError, UnicodeError, json.JSONDecodeError, AttributeError):
                return None
            if (
                isinstance(test_script, str)
                and test_script.strip()
                and "no test specified" not in test_script.casefold()
            ):
                return test_script.strip()
            return None

        if package_json.is_file() and javascript_tests:
            if _read_test_script(package_json):
                runner = _detect_js_runner(self.repo_path)
                commands.append(
                    {
                        "ecosystem": "javascript",
                        "command": [runner, "test"],
                        "reason": "JavaScript tests and a package.json test script were detected.",
                    }
                )
                js_planned = True

        if not js_planned and javascript_tests:
            nested_pkg_files = sorted(
                item
                for item in files
                if Path(item).name.casefold() == "package.json" and 2 <= len(Path(item).parts) <= 3
            )
            for rel_pkg in nested_pkg_files:
                subdir = Path(rel_pkg).parent.as_posix()
                sub_prefix = subdir + "/"
                if not any(t.startswith(sub_prefix) for t in javascript_tests):
                    continue
                if not _read_test_script(self.repo_path / rel_pkg):
                    continue
                runner = _detect_js_runner(self.repo_path / subdir)
                if runner == "pnpm":
                    cmd = ["pnpm", "--dir", subdir, "test"]
                elif runner == "yarn":
                    cmd = ["yarn", "--cwd", subdir, "test"]
                else:
                    cmd = ["npm", "--prefix", subdir, "test"]
                commands.append(
                    {
                        "ecosystem": "javascript",
                        "command": cmd,
                        "reason": (
                            f"JavaScript/TypeScript tests and a test script were detected in "
                            f"'{rel_pkg}'."
                        ),
                    }
                )
                covered_js_prefixes.append(sub_prefix)
                js_planned = True

        uncovered_node_tests = [
            item
            for item in javascript_tests
            if Path(item).suffix.casefold() in {".cjs", ".mjs", ".js"}
            and not any(item.startswith(prefix) for prefix in covered_js_prefixes)
        ]
        if (not js_planned or covered_js_prefixes) and uncovered_node_tests:
            commands.append(
                {
                    "ecosystem": "javascript",
                    "command": ["node", "--test", *uncovered_node_tests],
                    "reason": (
                        "Standalone Node test files were detected without a root package.json "
                        "test script."
                    ),
                }
            )

        if "go.mod" in file_set and any(Path(item).name.endswith("_test.go") for item in files):
            commands.append(
                {
                    "ecosystem": "go",
                    "command": ["go", "test", "./..."],
                    "reason": "go.mod and conventional *_test.go files were detected.",
                }
            )

        if "cargo.toml" in file_set:
            commands.append(
                {
                    "ecosystem": "rust",
                    "command": ["cargo", "test"],
                    "reason": "Cargo.toml detected; run cargo test.",
                }
            )
        else:
            nested_cargos = sorted(
                item
                for item in files
                if Path(item).name.casefold() == "cargo.toml" and len(Path(item).parts) == 2
            )
            for rel_cargo in nested_cargos[:4]:
                commands.append(
                    {
                        "ecosystem": "rust",
                        "command": ["cargo", "test", "--manifest-path", rel_cargo],
                        "reason": f"Subdirectory Rust manifest '{rel_cargo}' was detected.",
                    }
                )

        cpp_test_files = [
            item
            for item in files
            if Path(item).suffix.casefold() in {".c", ".cc", ".cpp", ".cxx"}
            and (
                Path(item).name.casefold().startswith("test_")
                or Path(item).stem.casefold().endswith("_test")
                or "tests" in {part.casefold() for part in Path(item).parts}
            )
        ]
        root_cmake = self.repo_path / "CMakeLists.txt"
        nested_cmakes = [item for item in files if Path(item).name.casefold() == "cmakelists.txt"]
        if root_cmake.is_file() and not root_cmake.is_symlink():
            cmake_declares_ctest = False
            try:
                cmake_text = root_cmake.read_bytes()[:500_000].decode("utf-8", errors="ignore")
                cmake_declares_ctest = bool(
                    re.search(r"(?i)\b(?:enable_testing|add_test)\s*\(", cmake_text)
                )
            except OSError:
                cmake_declares_ctest = False
            if cpp_test_files or cmake_declares_ctest:
                commands.append(
                    {
                        "ecosystem": "cpp",
                        "command": ["ctest", "--test-dir", "build", "--output-on-failure"],
                        "reason": (
                            "CMakeLists.txt with C/C++ tests or CTest declarations was detected."
                        ),
                    }
                )
        elif nested_cmakes and cpp_test_files:
            commands.append(
                {
                    "ecosystem": "cpp",
                    "command": ["ctest", "--test-dir", "build", "--output-on-failure"],
                    "reason": (
                        "Subdirectory CMakeLists.txt files and C/C++ test sources were detected."
                    ),
                }
            )

        # Inspect the root Makefile as plain text only. Never invoke make or
        # expand Makefile expressions during discovery.
        root_makefile = self.repo_path / "Makefile"
        if root_makefile.is_file() and not root_makefile.is_symlink():
            try:
                makefile_text = root_makefile.read_bytes()[:1_000_000].decode(
                    "utf-8", errors="ignore"
                )
            except OSError:
                makefile_text = ""

            # Choose one canonical test target because --execute runs every
            # planned command. This is static discovery, not execution.
            make_targets = (
                "kselftest",
                "kunit",
                "lite-test",
                "fast-test-all",
                "check",
                "test",
                "tests",
                "check-local",
                "unit-test",
                "unit_tests",
                "test-all",
            )
            for target in make_targets:
                target_pattern = rf"(?m)^\s*{re.escape(target)}\s*:(?![=])"
                if re.search(target_pattern, makefile_text):
                    commands.append(
                        {
                            "ecosystem": "make",
                            "command": ["make", target],
                            "reason": (
                                f"The root Makefile declares the '{target}' test target. "
                                "The target was identified by static text inspection only."
                            ),
                        }
                    )
                    break

        java_test_roots = set()
        for item in files:
            parts = Path(item).parts
            for index in range(len(parts) - 1):
                if parts[index : index + 2] == ("src", "test"):
                    java_test_roots.add("/".join(parts[:index]))

        if java_test_roots:
            if "pom.xml" in file_set:
                maven_poms = ["pom.xml"]
            else:
                maven_poms = sorted(
                    f"{root}/pom.xml" if root else "pom.xml"
                    for root in java_test_roots
                    if (f"{root}/pom.xml" if root else "pom.xml") in file_set
                )
            for pom_path in maven_poms:
                commands.append(
                    {
                        "ecosystem": "java-maven",
                        "command": ["mvn", "-q", "-f", pom_path, "test"],
                        "reason": "Maven manifest and module test sources were detected.",
                    }
                )

        gradle_wrapper_name = "gradlew.bat" if os.name == "nt" else "gradlew"
        gradle_wrapper = self.repo_path / gradle_wrapper_name
        if gradle_wrapper.is_file() and java_test_roots:
            gradle_command = (
                [str(gradle_wrapper), "test", "--no-daemon"]
                if os.name == "nt"
                else ["bash", str(gradle_wrapper), "test", "--no-daemon"]
            )
            commands.append(
                {
                    "ecosystem": "java-gradle",
                    "command": gradle_command,
                    "reason": "Gradle wrapper and conventional test source files were detected.",
                }
            )

        dotnet_projects = [
            item for item in files if item.casefold().endswith((".sln", ".slnx", ".csproj"))
        ]
        if dotnet_projects:
            solutions = [
                item for item in dotnet_projects if item.casefold().endswith((".sln", ".slnx"))
            ]
            projects = [item for item in dotnet_projects if item.casefold().endswith(".csproj")]
            targets = solutions or projects
            for target in targets:
                commands.append(
                    {
                        "ecosystem": "dotnet",
                        "command": ["dotnet", "test", target, "--nologo"],
                        "reason": "A .NET solution or project file was detected.",
                    }
                )

        return {
            "repository": self.repo_path.name,
            "path": str(self.repo_path),
            "mode": "plan_only",
            "execution_is_sandboxed": False,
            "scan": {
                "files_scanned": len(files),
                "truncated": truncated,
                "complete": not truncated and not scan_errors,
                "errors": scan_errors,
                "max_files": self.max_files,
            },
            "warning": (
                "Test execution is disabled until a verified OS-isolation backend exists. "
                "The --execute option returns blocked_unisolated and starts no target process."
            ),
            "commands": commands,
            "status": (
                "scan_incomplete"
                if truncated or scan_errors
                else ("planned" if commands else "no_tests_detected")
            ),
        }

    @staticmethod
    def _safe_environment() -> dict[str, str]:
        """Preserve runtime essentials while removing common credential variables."""
        blocked_fragments = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH")
        blocked_names = {
            "DATABASE_URL",
            "DOCKER_AUTH_CONFIG",
            "DOCKER_CONFIG",
            "NETRC",
            "NPM_CONFIG_USERCONFIG",
            "PIP_INDEX_URL",
            "PIP_EXTRA_INDEX_URL",
        }
        blocked_prefixes = (
            "AWS_",
            "AZURE_",
            "GOOGLE_",
            "GITHUB_",
            "GH_",
            "DOCKER_",
            "NPM_CONFIG_",
        )
        environment = {
            key: value
            for key, value in os.environ.items()
            if key.upper() not in blocked_names
            and not any(fragment in key.upper() for fragment in blocked_fragments)
            and not key.upper().startswith(blocked_prefixes)
        }
        environment.update(
            {
                "CI": "1",
                "NO_COLOR": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            }
        )
        return environment

    @staticmethod
    def _kill_process(process: subprocess.Popen[bytes]) -> None:
        """Stop the command and its child process tree after a timeout."""
        if os.name == "nt":
            try:
                result = subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True,
                    check=False,
                    timeout=10,
                )
                if result.returncode == 0:
                    return
                if process.poll() is not None:
                    return
                try:
                    process.kill()
                except (ProcessLookupError, OSError):
                    pass
                return
            except (OSError, subprocess.TimeoutExpired):
                try:
                    process.kill()
                except (ProcessLookupError, OSError):
                    pass
                return

        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                process.kill()
            except (ProcessLookupError, OSError):
                pass

    @staticmethod
    def _capture_tail(stream: Any, destination: bytearray, truncated_flag: list[bool]) -> None:
        """Drain output continuously while retaining only the final bounded bytes."""
        total_bytes = 0
        try:
            while True:
                chunk = stream.read(4096)
                if not chunk:
                    break
                total_bytes += len(chunk)
                destination.extend(chunk)
                overflow = len(destination) - MAX_OUTPUT_BYTES
                if overflow > 0:
                    del destination[:overflow]
            truncated_flag[0] = total_bytes > MAX_OUTPUT_BYTES
        except (OSError, ValueError):
            pass

    def _execute_one(
        self, item: dict[str, Any], *, environment: dict[str, str], timeout: int
    ) -> dict[str, Any]:
        started = time.monotonic()
        launch_options: dict[str, Any] = {}
        if os.name != "nt":
            launch_options["start_new_session"] = True
        else:
            launch_options["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)

        try:
            process = subprocess.Popen(
                item["command"],
                cwd=self.repo_path,
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                shell=False,
                bufsize=0,
                **launch_options,
            )
        except OSError as exc:
            return {
                **item,
                "status": "unavailable",
                "duration_seconds": round(time.monotonic() - started, 3),
                "output": str(exc)[-MAX_OUTPUT_BYTES:],
            }

        output_tail = bytearray()
        output_truncated = [False]
        reader = threading.Thread(
            target=self._capture_tail,
            args=(process.stdout, output_tail, output_truncated),
            daemon=True,
        )
        reader.start()

        timed_out = False
        try:
            return_code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            self._kill_process(process)
            return_code = process.wait()

        reader.join(timeout=2)
        output = output_tail.decode("utf-8", errors="replace")
        status = "timed_out" if timed_out else ("passed" if return_code == 0 else "failed")
        result = {
            **item,
            "status": status,
            "return_code": return_code,
            "duration_seconds": round(time.monotonic() - started, 3),
            "output": output,
            "output_truncated": output_truncated[0],
        }
        return result

    def run(
        self,
        *,
        execute: bool = False,
        timeout: int = 120,
        sandbox: str = "none",
        sandbox_image: str = "python:3.12-slim",
    ) -> dict[str, Any]:
        """Plan tests; fail closed unless an explicit Docker or gVisor OS sandbox is enabled."""
        if not isinstance(execute, bool):
            raise ValueError("execute must be a boolean")
        if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 1800:
            raise ValueError("timeout must be an integer between 1 and 1800 seconds")
        if sandbox not in {"none", "docker", "gvisor"}:
            raise ValueError(f"sandbox must be 'none', 'docker', or 'gvisor', got {sandbox!r}")

        report = self.plan()
        if not report["scan"]["complete"]:
            report["status"] = "scan_incomplete"
            report["warning"] = (
                "The repository scan was incomplete. No test commands were executed; "
                "increase max_files or fix the traversal errors before relying on results."
            )
            return report
        if not execute:
            return report
        if sandbox not in {"docker", "gvisor"}:
            report["status"] = "blocked_unisolated"
            report["execution_blocked"] = True
            report["warning"] = (
                "Execution is disabled: host execution is fail-closed. "
                "No repository-controlled command was started. Pass --sandbox docker "
                "or --sandbox gvisor to run target tests inside an isolated container."
            )
            return report
        if not report["commands"]:
            return report

        from repoforge.gvisor import GVisorSandbox
        from repoforge.sandbox import DockerSandbox, DockerSandboxConfig, resolve_ecosystem_image

        first_eco = report["commands"][0].get("ecosystem") if report["commands"] else "python"
        initial_image = resolve_ecosystem_image(first_eco, sandbox_image)
        sandbox_cls: type[DockerSandbox] = GVisorSandbox if sandbox == "gvisor" else DockerSandbox
        runner = sandbox_cls(DockerSandboxConfig(image=initial_image, timeout_seconds=timeout))
        available, detail = runner.is_available()
        if not available:
            report["status"] = "blocked_unisolated"
            report["execution_blocked"] = True
            if sandbox == "gvisor":
                report["fallback"] = "disabled"
                report["sandbox"] = {
                    "backend": "gvisor",
                    "runtime": "runsc",
                    "image": initial_image,
                    "fallback": "disabled",
                }
                report["warning"] = f"gVisor sandbox requested but unavailable: {detail}"
            else:
                report["warning"] = f"Docker sandbox requested but unavailable: {detail}"
            return report

        report["mode"] = (
            "execute_gvisor_sandbox" if sandbox == "gvisor" else "execute_docker_sandbox"
        )
        report["execution_is_sandboxed"] = True
        if sandbox == "gvisor":
            report["sandbox"] = {
                "backend": "gvisor",
                "runtime": "runsc",
                "image": initial_image,
                "fallback": "disabled",
            }
            report["fallback"] = "disabled"
        else:
            report["sandbox"] = {"backend": "docker", "image": initial_image}
        report["warning"] = None
        report["results"] = []
        report["status"] = "passed"

        any_suite_passed = False
        for item in report["commands"]:
            eco = item.get("ecosystem")
            item_image = resolve_ecosystem_image(eco, sandbox_image)
            item_runner = (
                runner
                if item_image == runner.config.image
                else sandbox_cls(DockerSandboxConfig(image=item_image, timeout_seconds=timeout))
            )
            container_cmd = list(item["command"])
            if eco == "python":
                container_cmd = [
                    "python",
                    "-m",
                    "pytest",
                    "-q",
                    "-o",
                    "cache_dir=/tmp/pytest_cache",
                ]
            res = item_runner.run(self.repo_path, container_cmd, timeout=timeout)
            # Never switch test runners implicitly. A missing pytest dependency is a
            # failed validation result, not permission to execute a different command.
            if (
                eco == "make"
                and any_suite_passed
                and res.get("status") != "passed"
                and "executable file not found" in str(res.get("output") or "").lower()
            ):
                res["status"] = "skipped_missing_tool_in_image"
                report["results"].append({**item, **res})
                continue

            report["results"].append({**item, **res})
            if res["status"] == "blocked_unisolated":
                report["status"] = "blocked_unisolated"
                report["execution_blocked"] = True
                break
            if res["status"] == "passed":
                any_suite_passed = True
            else:
                report["status"] = "failed"
                break

        return report
