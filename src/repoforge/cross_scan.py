"""Read-only workspace discovery and cross-repository opportunity scan."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

IGNORED_DIRECTORIES = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
        "dist",
        "build",
    }
)


def discover_repositories(
    workspace: str | Path,
    *,
    max_repositories: int = 30,
    max_depth: int = 3,
) -> tuple[list[Path], bool]:
    """Find Git repository roots without following symlinks or entering repositories."""
    root = Path(workspace).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"workspace is not a directory: {root}")
    if isinstance(max_repositories, bool) or not isinstance(max_repositories, int):
        raise ValueError("max_repositories must be an integer")
    if not 1 <= max_repositories <= 30:
        raise ValueError("max_repositories must be between 1 and 30")
    if isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 0:
        raise ValueError("max_depth must be a non-negative integer")

    repositories: list[Path] = []
    truncated = False

    for current, directories, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        depth = len(current_path.relative_to(root).parts)
        is_repository = ".git" in directories or ".git" in filenames

        directories[:] = sorted(
            name
            for name in directories
            if name not in IGNORED_DIRECTORIES
            and not (current_path / name).is_symlink()
        )

        if is_repository:
            repositories.append(current_path)
            directories.clear()
            if len(repositories) > max_repositories:
                truncated = True
                break
            continue

        if depth >= max_depth:
            directories.clear()

    return repositories[:max_repositories], truncated


class CrossRepositoryScanner:
    """Discover local repositories and rank evidence-based integration hypotheses."""

    def scan(
        self,
        workspace: str | Path,
        *,
        max_repositories: int = 30,
        max_depth: int = 3,
        top_k: int = 10,
    ) -> dict[str, Any]:
        if (
            isinstance(top_k, bool)
            or not isinstance(top_k, int)
            or not 1 <= top_k <= 100
        ):
            raise ValueError("top_k must be an integer between 1 and 100")

        repositories, truncated = discover_repositories(
            workspace,
            max_repositories=max_repositories,
            max_depth=max_depth,
        )
        report: dict[str, Any] = {
            "schema_version": "1.0",
            "mode": "read_only_cross_repository_scan",
            "workspace": str(Path(workspace).expanduser().resolve()),
            "repositories_discovered": len(repositories),
            "repository_roots": [str(path) for path in repositories],
            "scan_truncated": truncated,
            "analysis": None,
            "notices": [
                (
                    "Repository discovery does not execute source code, tests, "
                    "hooks, or build scripts."
                ),
                "Integration scores are heuristic hypotheses, not proof of compatibility.",
                (
                    "Review APIs, dependency versions, data contracts, and licences "
                    "before integration."
                ),
                "No repository files are modified.",
            ],
        }

        if len(repositories) >= 2:
            from repoforge.megazord import MegazordEngine

            report["analysis"] = MegazordEngine().suggest(repositories, top_k=top_k)
        elif len(repositories) == 1:
            report["notices"].append(
                "Only one repository was found; at least two are required for pair analysis."
            )
        else:
            report["notices"].append(
                "No Git repositories were found within the configured depth."
            )

        if truncated:
            report["notices"].append(
                "Repository limit reached; results are incomplete. Increase --max-repositories "
                "and rerun to inspect the remaining workspace."
            )
        return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="repoforge-cross-scan",
        description=(
            "Discover local repositories and rank possible integrations "
            "without editing them."
        ),
    )
    parser.add_argument(
        "workspace",
        type=Path,
        help="Workspace directory containing Git repositories.",
    )
    parser.add_argument("--max-repositories", type=int, default=30)
    parser.add_argument("--max-depth", type=int, default=3)
    parser.add_argument("--top", type=int, default=10, dest="top_k")
    args = parser.parse_args(argv)

    try:
        report = CrossRepositoryScanner().scan(
            args.workspace,
            max_repositories=args.max_repositories,
            max_depth=args.max_depth,
            top_k=args.top_k,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
        return 2

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
