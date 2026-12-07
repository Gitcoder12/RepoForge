"""Repository catalogue, bounded static audits, and isolated clone workflows.

This module never executes target-repository code. Its audit findings are heuristic
signals, not security or quality certifications.
"""

import json
import os
import re
import subprocess

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse


DEFAULT_CATALOG = Path.home() / ".repoforge" / "repository_catalog.json"
SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "vendor",
    "dist", "build", "__pycache__", ".mypy_cache", ".pytest_cache",
}
SOURCE_EXTENSIONS = {
    ".py": "Python", ".pyi": "Python", ".js": "JavaScript",
    ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".go": "Go",
    ".rs": "Rust", ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin",
    ".cs": "C#", ".cpp": "C++", ".cc": "C++", ".c": "C",
    ".h": "C/C++", ".hpp": "C++", ".rb": "Ruby", ".php": "PHP",
    ".swift": "Swift", ".dart": "Dart", ".scala": "Scala",
    ".sh": "Shell", ".ps1": "PowerShell", ".sql": "SQL",
    ".html": "HTML", ".css": "CSS", ".vue": "Vue", ".svelte": "Svelte",
    ".ex": "Elixir", ".exs": "Elixir",
}
ARCHIVE_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slug(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip("-._")
    if not value:
        raise ValueError("repository name must contain letters or numbers")
    return value[:100]


def normalize_github_url(value: str) -> tuple[str, str]:
    """Return canonical owner/name and HTTPS clone URL for a GitHub repository."""
    raw = value.strip()
    if ARCHIVE_REPO_RE.fullmatch(raw):
        owner, name = raw.split("/", 1)
        return f"{owner}/{name.removesuffix('.git')}", f"https://github.com/{owner}/{name.removesuffix('.git')}.git"
    parsed = urlparse(raw)
    if parsed.scheme != "https" or parsed.netloc.lower() not in {"github.com", "www.github.com"}:
        raise ValueError("only public HTTPS GitHub repository URLs or owner/name are supported")
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) != 2:
        raise ValueError("expected a GitHub repository URL like https://github.com/owner/repo")
    owner, name = parts
    name = name.removesuffix(".git")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", owner) or not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
        raise ValueError("invalid GitHub owner or repository name")
    return f"{owner}/{name}", f"https://github.com/{owner}/{name}.git"


class RepositoryCatalog:
    """Persistent local catalogue with optional Version Archive imports."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path).expanduser() if path else DEFAULT_CATALOG

    def _load(self) -> dict:
        if not self.path.exists():
            return {"schema_version": 1, "repositories": []}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read repository catalogue: {exc}") from exc
        if not isinstance(data, dict) or data.get("schema_version") != 1:
            raise ValueError("unsupported or invalid repository catalogue schema")
        if not isinstance(data.get("repositories"), list):
            raise ValueError("repository catalogue repositories must be a list")
        return data

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        rendered = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        temporary.write_text(rendered, encoding="utf-8")
        os.replace(temporary, self.path)

    def list(self, category: str | None = None) -> list[dict]:
        items = self._load()["repositories"]
        if category:
            items = [
                item
                for item in items
                if item.get("category", "").casefold() == category.casefold()
            ]
        return sorted(
            items,
            key=lambda item: (
                item.get("category", "").casefold(), item["name"].casefold()
            ),
        )

    def add(
        self,
        repository: str,
        *,
        name: str | None = None,
        category: str = "Uncategorized",
        description: str = "",
        source: str = "manual",
        website: str = "",
        releases_url: str = "",
    ) -> dict:
        full_name, clone_url = normalize_github_url(repository)
        data = self._load()
        existing = next(
            (
                item
                for item in data["repositories"]
                if item["full_name"].casefold() == full_name.casefold()
            ),
            None,
        )
        if existing:
            return existing
        item = {
            "full_name": full_name,
            "name": name.strip() if name else full_name.split("/", 1)[1],
            "clone_url": clone_url,
            "category": category.strip() or "Uncategorized",
            "description": description.strip(),
            "website": website.strip(),
            "releases_url": releases_url.strip(),
            "source": source,
            "added_at": _now(),
            "workspace_path": None,
            "latest_audit": None,
        }
        data["repositories"].append(item)
        self._save(data)
        return item

    def update_workspace_path(self, repository: str, workspace_path: Path | str) -> dict:
        """Record the local clone path for a catalogued repository."""
        full_name, _ = normalize_github_url(repository)
        data = self._load()
        item = next(
            (entry for entry in data["repositories"]
             if entry["full_name"].casefold() == full_name.casefold()),
            None,
        )
        if item is None:
            self.add(full_name)
            data = self._load()
            item = next(entry for entry in data["repositories"]
                        if entry["full_name"].casefold() == full_name.casefold())
        item["workspace_path"] = str(Path(workspace_path).expanduser().resolve())
        self._save(data)
        return item

    def record_audit_for_workspace(self, workspace_path: Path | str, audit: dict) -> bool:
        """Attach a bounded audit summary to the catalogue entry for this clone."""
        resolved = str(Path(workspace_path).expanduser().resolve())
        data = self._load()
        item = next(
            (entry for entry in data["repositories"]
             if entry.get("workspace_path")
             and str(Path(entry["workspace_path"]).expanduser().resolve()) == resolved),
            None,
        )
        if item is None:
            return False
        item["latest_audit"] = {
            "generated_at": audit.get("generated_at"),
            "summary": audit.get("summary", {}),
            "signals": audit.get("signals", {}),
            "recommendations_count": len(audit.get("recommendations", [])),
        }
        self._save(data)
        return True

    def import_version_archive(self, archive_path: Path | str) -> dict:
        """Import catalogue entries from Version-Archive's data/software.json."""
        source = Path(archive_path).expanduser().resolve()
        manifest = source / "data" / "software.json" if source.is_dir() else source
        if manifest.name != "software.json" or not manifest.is_file():
            raise ValueError("expected Version-Archive root or its data/software.json file")
        try:
            entries = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read Version Archive manifest: {exc}") from exc
        if not isinstance(entries, list):
            raise ValueError("Version Archive software.json must contain a JSON array")
        added = 0
        skipped = 0
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("repository"), str):
                skipped += 1
                continue
            try:
                def optional_text(key: str, default: str = "") -> str:
                    value = entry.get(key, default)
                    if value is None:
                        return default
                    if not isinstance(value, str):
                        raise ValueError(f"archive field {key!r} must be text")
                    return value

                before = len(self._load()["repositories"])
                self.add(
                    entry["repository"],
                    name=optional_text("name", "") or None,
                    category=optional_text("category", "Uncategorized"),
                    description=optional_text("description"),
                    website=optional_text("website"),
                    releases_url=optional_text("releasesUrl"),
                    source="version-archive",
                )
                after = len(self._load()["repositories"])
                added += int(after > before)
                skipped += int(after == before)
            except ValueError:
                skipped += 1
        return {
            "source": str(manifest),
            "added": added,
            "already_present_or_invalid": skipped,
            "total_in_archive": len(entries),
            "catalog_path": str(self.path),
        }


def inspect_repository(
    repository_path: Path | str,
    *,
    max_files: int = 20_000,
    max_file_bytes: int = 2_000_000,
) -> dict:
    """Perform a bounded, read-only filesystem inventory; never execute repository code."""
    root = Path(repository_path).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("repository path must be a directory")
    if max_files < 1 or max_files > 100_000:
        raise ValueError("max_files must be between 1 and 100000")
    if max_file_bytes < 1:
        raise ValueError("max_file_bytes must be positive")

    extensions: Counter[str] = Counter()
    source_files = 0
    scanned = 0
    skipped_large = 0
    skipped_symlinks = 0
    paths: set[str] = set()
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(
            name for name in dirs
            if name not in SKIP_DIRS and not (Path(current) / name).is_symlink()
        )
        for filename in sorted(files):
            path = Path(current) / filename
            if path.is_symlink():
                skipped_symlinks += 1
                continue
            try:
                relative = path.relative_to(root).as_posix()
                size = path.stat().st_size
            except OSError:
                continue
            if scanned >= max_files:
                break
            scanned += 1
            if size > max_file_bytes:
                skipped_large += 1
                continue
            paths.add(relative)
            language = SOURCE_EXTENSIONS.get(path.suffix.lower())
            if language:
                extensions[language] += 1
                source_files += 1
        if scanned >= max_files:
            break

    readme_names = {"readme", "readme.md", "readme.rst", "readme.txt"}
    has_readme = any(name.lower() in readme_names for name in paths)
    has_license = any(
        Path(name).parent == Path(".") and Path(name).name.lower().startswith("license")
        for name in paths
    )
    has_tests = any(
        part.lower() in {"tests", "test", "__tests__", "spec"}
        for name in paths for part in Path(name).parts[:-1]
    ) or any(Path(name).name.lower().startswith(("test_", "spec_")) for name in paths)
    has_ci = any(name.startswith(".github/workflows/") for name in paths) or any(
        name in {".gitlab-ci.yml", "azure-pipelines.yml", "Jenkinsfile"} for name in paths
    )
    has_contributing = any(Path(name).name.lower() == "contributing.md" for name in paths)
    signals = {
        "readme": has_readme,
        "license": has_license,
        "tests_detected": has_tests,
        "ci_detected": has_ci,
        "contributing_guide": has_contributing,
    }
    recommendations = []
    for key, title, detail in (
        ("readme", "Review project documentation", "No common README file was detected."),
        ("license", "Review licensing clarity", "No root-level LICENSE file was detected."),
        (
            "tests_detected",
            "Review automated test coverage",
            "No conventional test directory or test_*/spec_* files were detected.",
        ),
        (
            "ci_detected",
            "Review continuous integration",
            "No common CI configuration was detected.",
        ),
        (
            "contributing_guide",
            "Review contributor onboarding",
            "No CONTRIBUTING.md file was detected.",
        ),
    ):
        if not signals[key]:
            recommendations.append(
                {"id": key, "priority": "normal", "title": title, "reason": detail}
            )

    return {
        "schema_version": 1,
        "repository_path": str(root),
        "generated_at": _now(),
        "scope": "bounded filesystem inventory; no source execution",
        "limits": {"max_files": max_files, "max_file_bytes": max_file_bytes},
        "summary": {
            "files_scanned": scanned,
            "source_files": source_files,
            "languages": dict(sorted(extensions.items(), key=lambda pair: (-pair[1], pair[0]))),
            "skipped_large_files": skipped_large,
            "skipped_symlinks": skipped_symlinks,
            "file_limit_reached": scanned >= max_files,
        },
        "signals": signals,
        "recommendations": recommendations,
        "limitations": [
            "Signals are heuristic and do not measure correctness, security, "
            "maintainability, or performance.",
            "No test, build, install, script, hook, or target-repository command was executed.",
            "A missing signal may be a false positive for projects using non-standard layouts.",
        ],
    }


def clone_repository(repository: str, workspace: Path | str, *, timeout: int = 300) -> dict:
    """Clone a public GitHub repository into a new child directory without running its code."""
    full_name, clone_url = normalize_github_url(repository)
    root = Path(workspace).expanduser()
    if root.is_symlink():
        raise ValueError("workspace must not be a symlink")
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    destination = root / _slug(full_name.replace("/", "-"))
    if destination.exists():
        raise FileExistsError(f"clone destination already exists: {destination}")
    if not destination.parent.resolve() == root:
        raise ValueError("clone destination escaped the workspace")
    try:
        result = subprocess.run(
            ["git", "clone", "--depth", "1", "--no-tags", "--", clone_url, str(destination)],
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"git clone failed: {exc}") from exc
    if result.returncode != 0:
        raise ValueError(f"git clone failed: {(result.stderr or result.stdout)[-4000:]}")
    return {
        "repository": full_name,
        "clone_url": clone_url,
        "workspace_path": str(destination),
        "status": "cloned",
        "code_executed": False,
        "note": (
            "Clone only. Do not run build scripts or tests until the repository "
            "has been reviewed and isolated."
        ),
    }


def build_evolution_plan(audit: dict) -> dict:
    """Turn static signals into a review-only, evidence-bounded improvement backlog."""
    recommendations = audit.get("recommendations", [])
    return {
        "repository_path": audit.get("repository_path"),
        "generated_at": _now(),
        "mode": "plan-only",
        "items": [
            {
                **item,
                "action": "inspect upstream conventions and propose a minimal change",
                "mutation_allowed": False,
                "verification_required": True,
            }
            for item in recommendations
        ],
        "automatic_fixes": 0,
        "note": (
            "This is a starting backlog, not a complete issue detector. Human "
            "review and repository-specific tests are required."
        ),
    }
