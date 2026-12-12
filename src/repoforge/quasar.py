"""QUASAR: bounded, read-only repository quality analysis and feedback.

QUASAR never executes target code, installs dependencies, changes files, or
rewrites its own rules. Feedback changes prioritization only; code changes
remain explicit, reviewable RepoForge actions.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
    "target",
    ".tox",
    ".next",
    ".nuxt",
    ".idea",
    ".vscode",
}
LANGUAGE_EXTENSIONS = {
    ".py": "Python",
    ".pyi": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".cs": "C#",
    ".cpp": "C++",
    ".cc": "C++",
    ".c": "C",
    ".h": "C/C++",
    ".hpp": "C++",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".dart": "Dart",
    ".scala": "Scala",
    ".sh": "Shell",
    ".ps1": "PowerShell",
    ".sql": "SQL",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".json": "JSON",
    ".md": "Markdown",
}
SIGNALS = {
    "readme": {"README.md", "README.rst", "README.txt"},
    "license": {"LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"},
    "tests": {"tests", "test", "__tests__"},
    "ci": {
        ".github/workflows",
        ".gitlab-ci.yml",
        "azure-pipelines.yml",
        "Jenkinsfile",
        ".circleci/config.yml",
    },
    "dependency_manifest": {
        "pyproject.toml",
        "requirements.txt",
        "Pipfile",
        "package.json",
        "Cargo.toml",
        "go.mod",
        "pom.xml",
        "build.gradle",
        "Gemfile",
    },
    "lockfile": {
        "poetry.lock",
        "uv.lock",
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "Cargo.lock",
        "go.sum",
        "Pipfile.lock",
    },
    "security_policy": {"SECURITY.md", ".github/SECURITY.md"},
    "contribution_guide": {"CONTRIBUTING.md"},
    "codeowners": {"CODEOWNERS", ".github/CODEOWNERS"},
}


class QuasarError(ValueError):
    """Raised when a QUASAR input violates a safety or resource bound."""


def _safe_root(path: str | Path) -> Path:
    raw = Path(path).expanduser()
    if raw.is_symlink():
        raise QuasarError("repository root must not be a symlink")
    root = raw.resolve(strict=True)
    if not root.is_dir():
        raise QuasarError("repository root must be a directory")
    return root


def _signal_present(root: Path, relative_paths: set[str], signal: str) -> bool:
    candidates = SIGNALS[signal]
    for candidate in candidates:
        target = root / candidate
        if candidate in relative_paths:
            return True
        if target.exists() and not target.is_symlink():
            return True
    return False


class QuasarEngine:
    """Produce deterministic repository quality reports without executing code."""

    def __init__(
        self,
        repository: str | Path,
        *,
        max_files: int = 20_000,
        max_file_bytes: int = 2_000_000,
        max_depth: int = 12,
    ) -> None:
        if not 1 <= max_files <= 200_000:
            raise QuasarError("max_files must be between 1 and 200000")
        if not 1 <= max_file_bytes <= 20_000_000:
            raise QuasarError("max_file_bytes must be between 1 and 20000000")
        if not 0 <= max_depth <= 30:
            raise QuasarError("max_depth must be between 0 and 30")
        self.root = _safe_root(repository)
        self.max_files = max_files
        self.max_file_bytes = max_file_bytes
        self.max_depth = max_depth

    def run(self) -> dict[str, Any]:
        files: list[Path] = []
        skipped = 0
        limit_reached = False
        for current, dirs, filenames in os.walk(self.root, followlinks=False):
            current_path = Path(current)
            try:
                depth = len(current_path.relative_to(self.root).parts)
            except ValueError:
                dirs[:] = []
                continue
            dirs[:] = (
                sorted(
                    d for d in dirs if d not in SKIP_DIRS and not (current_path / d).is_symlink()
                )
                if depth < self.max_depth
                else []
            )
            for filename in sorted(filenames):
                if len(files) >= self.max_files:
                    limit_reached = True
                    break
                candidate = current_path / filename
                if candidate.is_symlink() or not candidate.is_file():
                    skipped += 1
                    continue
                try:
                    relative = candidate.relative_to(self.root)
                    if candidate.stat().st_size > self.max_file_bytes:
                        skipped += 1
                        continue
                except (OSError, ValueError):
                    skipped += 1
                    continue
                files.append(relative)
            if limit_reached:
                break

        relative_paths = {p.as_posix() for p in files}
        root_names = {p.name for p in files if len(p.parts) == 1}
        signals = {
            key: _signal_present(self.root, relative_paths | root_names, key) for key in SIGNALS
        }
        languages = Counter(
            LANGUAGE_EXTENSIONS[p.suffix.lower()]
            for p in files
            if p.suffix.lower() in LANGUAGE_EXTENSIONS
        )
        findings: list[dict[str, str]] = []
        recommendations: list[str] = []

        def missing(signal: str, title: str, severity: str, recommendation: str) -> None:
            if not signals[signal]:
                findings.append(
                    {
                        "id": f"missing_{signal}",
                        "severity": severity,
                        "title": title,
                        "evidence": (
                            f"No recognized {signal.replace('_', ' ')} file or directory found."
                        ),
                    }
                )
                recommendations.append(recommendation)

        missing(
            "readme",
            "Project overview is missing",
            "medium",
            "Add a README describing purpose, setup, usage, and current status.",
        )
        missing(
            "license",
            "License metadata is missing",
            "low",
            "Choose and document an appropriate project license.",
        )
        missing(
            "tests",
            "No conventional test directory detected",
            "high",
            "Add automated tests for critical behavior and regression cases.",
        )
        missing(
            "ci",
            "No recognized CI configuration detected",
            "medium",
            "Add CI for supported operating systems and runtime versions.",
        )
        missing(
            "dependency_manifest",
            "No recognized dependency manifest detected",
            "medium",
            "Document runtime and development dependencies reproducibly.",
        )
        missing(
            "security_policy",
            "No security reporting policy detected",
            "low",
            "Add a SECURITY.md explaining responsible vulnerability reporting.",
        )
        if signals["dependency_manifest"] and not signals["lockfile"]:
            findings.append(
                {
                    "id": "missing_lockfile",
                    "severity": "low",
                    "title": "No recognized dependency lockfile detected",
                    "evidence": "A dependency manifest exists but no common lockfile was found.",
                }
            )
            recommendations.append(
                "Consider a lockfile where the ecosystem supports reproducible installs."
            )

        score = 100
        weights = {"high": 18, "medium": 9, "low": 3}
        for finding in findings:
            score -= weights[finding["severity"]]
        score = max(0, score)
        fingerprint_payload = {
            "files": sorted(relative_paths),
            "signals": signals,
            "findings": findings,
            "languages": dict(sorted(languages.items())),
        }
        fingerprint = hashlib.sha256(
            json.dumps(fingerprint_payload, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return {
            "schema_version": SCHEMA_VERSION,
            "engine": "QUASAR",
            "repository": str(self.root),
            "mode": "read_only_static",
            "execution_performed": False,
            "dependencies_installed": False,
            "files_scanned": len(files),
            "files_skipped": skipped,
            "file_limit_reached": limit_reached,
            "languages": dict(sorted(languages.items())),
            "signals": signals,
            "findings": findings,
            "recommendations": recommendations,
            "quality_score": score,
            "status": "review_required" if findings else "no_static_gaps_detected",
            "fingerprint": fingerprint,
        }


class QuasarFeedback:
    """Persist bounded run summaries and learn prioritization, never code."""

    def __init__(self, history_path: str | Path, *, max_records: int = 200) -> None:
        if not 1 <= max_records <= 5000:
            raise QuasarError("max_records must be between 1 and 5000")
        self.path = Path(history_path).expanduser()
        if self.path.is_symlink():
            raise QuasarError("history path must not be a symlink")
        self.max_records = max_records

    def observe(self, report: dict[str, Any]) -> dict[str, Any]:
        if report.get("engine") != "QUASAR" or report.get("schema_version") != SCHEMA_VERSION:
            raise QuasarError("unsupported QUASAR report schema")
        if not isinstance(report.get("fingerprint"), str):
            raise QuasarError("report fingerprint is required")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_symlink():
            raise QuasarError("history path must not be a symlink")
        history: list[dict[str, Any]] = []
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise QuasarError(f"cannot read feedback history: {exc}") from exc
            if not isinstance(loaded, list) or any(not isinstance(x, dict) for x in loaded):
                raise QuasarError("feedback history must be a JSON array of objects")
            history = loaded
        record = {
            "fingerprint": report["fingerprint"],
            "quality_score": int(report.get("quality_score", 0)),
            "finding_ids": sorted(
                str(item.get("id"))
                for item in report.get("findings", [])
                if isinstance(item, dict) and item.get("id")
            ),
        }
        history.append(record)
        history = history[-self.max_records :]
        payload = json.dumps(history, indent=2, sort_keys=True) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".quasar-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

        counts: Counter[str] = Counter()
        for item in history:
            counts.update(item.get("finding_ids", []))
        recurring = [
            {"finding_id": finding_id, "occurrences": count}
            for finding_id, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
        ]
        return {
            "engine": "QUASAR",
            "feedback_engine": "NEUTRON",
            "records": len(history),
            "recurring_findings": recurring,
            "learning_mode": "prioritization_only",
            "source_mutation": False,
            "self_modification": False,
            "next_focus": recurring[0]["finding_id"] if recurring else None,
        }
