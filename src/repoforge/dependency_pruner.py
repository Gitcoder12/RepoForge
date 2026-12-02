"""Conservative dependency pruning for Python container build contexts.

Only dependencies proven unused by a static import scan are candidates for removal.
Unknown imports, dynamic imports, editable/local dependencies, and unsupported manifests
force conservative retention. This produces a candidate manifest; it does not build images.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path, PureWindowsPath

IMPORT_TO_DISTRIBUTION = {
    "yaml": "pyyaml",
    "dotenv": "python-dotenv",
    "PIL": "pillow",
    "cv2": "opencv-python",
    "sklearn": "scikit-learn",
    "bs4": "beautifulsoup4",
    "dateutil": "python-dateutil",
    "Crypto": "pycryptodome",
}


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _safe_repository_path(
    root: Path,
    value: str | Path,
    *,
    label: str,
    must_exist: bool,
) -> Path:
    """Resolve a repository-relative file path without allowing traversal or symlinks."""
    raw = str(value)
    if not raw or not raw.strip():
        raise ValueError(f"{label} path must be a non-empty relative path")

    relative = Path(raw)
    windows_relative = PureWindowsPath(raw)
    if (
        relative.is_absolute()
        or windows_relative.is_absolute()
        or windows_relative.drive
        or ".." in relative.parts
        or ".." in windows_relative.parts
        or not relative.parts
    ):
        raise ValueError(f"{label} path must stay inside the repository")

    cursor = root
    for part in relative.parts:
        if part in ("", "."):
            continue
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError(f"{label} path must not traverse symlinks")

    resolved = (root / relative).resolve(strict=must_exist)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"{label} path escapes the repository root") from exc

    if must_exist and not resolved.is_file():
        raise ValueError(f"{label} path must be an existing file")
    return resolved


def _requirements(path: Path) -> list[tuple[str, str]]:
    """Read direct runtime dependencies from requirements.txt or PEP 621 pyproject.toml."""
    if path.name.casefold() == "pyproject.toml":
        try:
            import tomllib
        except ImportError:
            try:
                import tomli as tomllib
            except ImportError as exc:
                raise ValueError(
                    "Python 3.10 requires tomli to parse pyproject.toml"
                ) from exc

        data = tomllib.loads(path.read_text(encoding="utf-8"))
        dependencies = data.get("project", {}).get("dependencies", [])
        if not isinstance(dependencies, list) or not all(
            isinstance(item, str) for item in dependencies
        ):
            raise ValueError(
                "pyproject.toml project.dependencies must be an array of strings"
            )

        entries: list[tuple[str, str]] = []
        for requirement in dependencies:
            match = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9_.-]*)", requirement)
            if not match:
                raise ValueError(f"Unsupported PEP 508 requirement: {requirement}")
            entries.append((match.group(1), requirement))
        return entries

    entries = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-"):
            raise ValueError(
                "Requirements directives/includes require full dependency retention."
            )
        if line.startswith((".", "/")) or " @ " in line:
            raise ValueError(
                "Editable, local, and direct-URL requirements require full retention."
            )
        match = re.match(r"([A-Za-z0-9][A-Za-z0-9_.-]*)", line)
        if not match:
            raise ValueError(f"Unsupported requirement syntax: {line}")
        entries.append((match.group(1), line))
    return entries


def _imports(root: Path) -> tuple[set[str], bool]:
    found: set[str] = set()
    uncertain = False
    ignored = {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        "build",
        "dist",
    }

    for path in root.rglob("*.py"):
        if any(part in ignored for part in path.parts) or path.is_symlink():
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, UnicodeError, SyntaxError):
            uncertain = True
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                found.add(node.module.split(".", 1)[0])
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id == "__import__":
                    uncertain = True
                elif (
                    isinstance(node.func, ast.Attribute)
                    and node.func.attr == "import_module"
                ):
                    uncertain = True

    return found, uncertain


def prune_requirements(
    repository: str | Path,
    manifest: str = "requirements.txt",
) -> dict[str, object]:
    """Return a conservative candidate requirements list and audit metadata."""
    root = Path(repository).expanduser().resolve()
    if not root.is_dir():
        raise ValueError("repository must be an existing directory")

    manifest_path = _safe_repository_path(
        root, manifest, label="manifest", must_exist=True
    )
    requirements = _requirements(manifest_path)
    imports, uncertain = _imports(root)
    required_imports = {item.casefold() for item in imports}

    mapped_distributions = {
        _canonical(distribution): import_name.casefold()
        for import_name, distribution in IMPORT_TO_DISTRIBUTION.items()
    }
    retained = []
    removed = []

    for distribution, original in requirements:
        normalized = _canonical(distribution)
        import_name = mapped_distributions.get(normalized, distribution.casefold())
        known_mapping = (
            normalized in mapped_distributions
            or distribution.casefold() in required_imports
        )
        used = import_name in required_imports

        if uncertain or not known_mapping or used:
            retained.append(original)
        else:
            removed.append(original)

    return {
        "manifest": manifest,
        "mode": "conservative_static_candidate",
        "imports": sorted(imports),
        "dynamic_imports_detected": uncertain,
        "retained": retained,
        "removal_candidates": removed,
        "requires_human_review": True,
        "warning": (
            "Review candidate output and run clean-image tests; static imports "
            "miss plugins and runtime-loaded dependencies."
        ),
    }


def write_pruned_requirements(
    repository: str | Path,
    output: str = "requirements.pruned.txt",
    manifest: str = "requirements.txt",
) -> dict[str, object]:
    """Write a candidate manifest without overwriting the source or escaping the repo."""
    root = Path(repository).expanduser().resolve()
    if not root.is_dir():
        raise ValueError("repository must be an existing directory")

    manifest_path = _safe_repository_path(
        root, manifest, label="manifest", must_exist=True
    )
    destination = _safe_repository_path(
        root, output, label="output", must_exist=False
    )
    if destination == manifest_path:
        raise ValueError("output must not overwrite the source dependency manifest")

    result = prune_requirements(root, manifest=manifest)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        "\n".join(result["retained"]) + "\n",
        encoding="utf-8",
    )
    result["output"] = destination.relative_to(root).as_posix()
    return result
