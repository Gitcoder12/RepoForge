"""Read-only, deterministic previews for RepoForge file-action batches."""
from __future__ import annotations

import difflib
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any


def _safe_target(root: Path, relative: str) -> tuple[str, Path]:
    if not isinstance(relative, str) or not relative.strip():
        raise ValueError("file path must be a non-empty string")
    win = PureWindowsPath(relative)
    posix = PurePosixPath(relative.replace("\\", "/"))
    if win.is_absolute() or win.drive or posix.is_absolute() or any(
        part in ("", ".", "..") for part in posix.parts
    ):
        raise ValueError("absolute, drive-qualified, or traversal paths are denied")

    lexical_target = root.joinpath(*posix.parts)
    current = root
    for part in posix.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("symlink path components are denied")

    target = lexical_target.resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("target escapes repository root") from exc
    return posix.as_posix(), target


def preview_actions(repo_path: str | Path, actions: list[dict[str, Any]]) -> dict[str, Any]:
    """Build unified diffs and risk summaries without changing repository files."""
    root = Path(repo_path).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("repository path must be a directory")
    if not isinstance(actions, list):
        raise ValueError("actions must be a list")

    previews: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    total_added = total_removed = 0

    for action in actions:
        if not isinstance(action, dict):
            raise ValueError("each action must be an object")
        kind = action.get("type")
        if not isinstance(kind, str):
            raise ValueError("action type must be a string")
        kind = kind.lower()
        if kind not in {"create", "modify", "delete"}:
            raise ValueError(f"unsupported action type: {kind!r}")

        relative, target = _safe_target(root, action.get("file"))
        identity = relative.casefold() if PureWindowsPath(relative).drive else relative
        if identity in seen_paths:
            raise ValueError(f"duplicate target in action batch: {relative}")
        seen_paths.add(identity)

        if kind == "create":
            if target.exists():
                raise FileExistsError(f"create target already exists: {relative}")
            old_text = ""
            new_text = action.get("content")
        elif kind == "modify":
            if not target.is_file():
                raise FileNotFoundError(f"modify target does not exist: {relative}")
            old_text = target.read_text(encoding="utf-8")
            new_text = action.get("content")
        else:
            if not target.is_file():
                raise FileNotFoundError(f"delete target does not exist: {relative}")
            old_text = target.read_text(encoding="utf-8")
            new_text = ""

        if kind != "delete" and not isinstance(new_text, str):
            raise ValueError("action content must be text for create/modify")

        diff = "".join(
            difflib.unified_diff(
                old_text.splitlines(keepends=True),
                new_text.splitlines(keepends=True),
                fromfile=f"a/{relative}" if kind != "create" else "/dev/null",
                tofile=f"b/{relative}" if kind != "delete" else "/dev/null",
            )
        )
        added = sum(
            1
            for line in diff.splitlines()
            if line.startswith("+") and not line.startswith("+++")
        )
        removed = sum(
            1
            for line in diff.splitlines()
            if line.startswith("-") and not line.startswith("---")
        )

        if kind == "delete" or relative.startswith(
            (".github/", "src/repoforge/policy")
        ):
            risk = "high"
        else:
            risk = "medium" if added + removed > 100 else "low"

        previews.append(
            {
                "file": relative,
                "action": kind,
                "diff": diff,
                "added_lines": added,
                "removed_lines": removed,
                "risk": risk,
                "requires_approval": True,
                "applied": False,
            }
        )
        total_added += added
        total_removed += removed

    return {
        "status": "preview_only",
        "repository": str(root),
        "files_changed": len(previews),
        "added_lines": total_added,
        "removed_lines": total_removed,
        "previews": previews,
        "mutated": False,
        "approval_required": True,
    }
