"""Create isolated RepoForge repair branches without touching target source files.

This helper only changes Git's checked-out branch pointer. It refuses dirty trees,
detached HEADs, missing default-branch references, and existing repair branches.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

_SAFE_GIT_ARGS: tuple[str, ...] = (
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.hooksPath=/dev/null",
)


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *_SAFE_GIT_ARGS, *args],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or "unknown Git error"
        raise RuntimeError(f"git {' '.join(args)} failed: {detail}")
    return result.stdout.strip()


def _slug(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("task name must be non-empty text")
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip()).strip(".-_").lower()
    if not slug:
        raise ValueError("task name does not contain usable characters")
    return slug[:64]


def create_repair_branch(repo_path: str | Path, task: str, *, base_ref: str | None = None) -> str:
    """Create and switch to repoforge/repair/<task> from the remote default branch.

    No checkout, reset, clean, stash, commit, push, or file write is performed.
    Existing local changes are preserved by refusing to proceed when the tree is dirty.
    """
    repo = Path(repo_path).expanduser().resolve()
    if not repo.is_dir():
        raise ValueError("repository path must be an existing directory")
    root = Path(_git(repo, "rev-parse", "--show-toplevel")).resolve()
    if root != repo:
        raise ValueError("provide the Git repository root, not a nested directory")

    status = _git(repo, "status", "--porcelain", "--untracked-files=all")
    if status:
        raise RuntimeError(
            "working tree is dirty; refusing to change branches or disturb user files"
        )

    current = _git(repo, "branch", "--show-current")
    if not current:
        raise RuntimeError("detached HEAD is not supported")

    if base_ref is None:
        try:
            base_ref = _git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
        except RuntimeError as exc:
            raise RuntimeError(
                "origin/HEAD is not configured; supply an explicit verified base_ref"
            ) from exc
    if not base_ref or base_ref.startswith("-"):
        raise ValueError("base_ref must be a valid existing branch or remote-tracking ref")

    branch = f"repoforge/repair/{_slug(task)}"
    existing = subprocess.run(
        ["git", *_SAFE_GIT_ARGS, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if existing.returncode == 0:
        raise RuntimeError(f"repair branch already exists: {branch}")
    if existing.returncode not in (1,):
        raise RuntimeError("could not verify whether the repair branch already exists")

    _git(repo, "switch", "--create", branch, base_ref)
    return branch
