"""Canonical RepoForge Action Runner with constitutional mutation checks."""

from __future__ import annotations

import logging
import os
import stat
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from repoforge.policy import PolicyEngine

logger = logging.getLogger("RepoForge.ActionRunner")


class ActionRunner:
    """Execute a preflighted batch of approved repository file actions."""

    def __init__(self, repo_path: str | Path) -> None:
        self.repo_path = Path(repo_path).resolve()
        self.executed: list[dict[str, Any]] = []
        self.errors: list[dict[str, Any]] = []
        self.policy = PolicyEngine(self.repo_path)

    def run(
        self,
        actions: list[dict[str, Any]],
        dry_run: bool = True,
        *,
        approved_paths: set[str] | None = None,
        allow_delete: bool = False,
    ) -> dict[str, Any]:
        self.executed = []
        self.errors = []
        if not actions:
            return {"status": "no_actions", "executed": [], "errors": [], "completed": 0}

        if not dry_run:
            repository_result = self.policy.check_repository()
            if not repository_result.allowed:
                self.errors.append(
                    {"policy": repository_result.rule_id, "error": repository_result.reason}
                )
                return self._result("blocked")

        # Validate every action before the first write. A single denial or
        # duplicate target blocks the batch before any filesystem mutation.
        seen_paths: set[str] = set()
        for action in actions:
            policy_result = self.policy.evaluate_action(
                action,
                approved_paths=approved_paths,
                allow_delete=allow_delete,
                dry_run=dry_run,
            )
            if not policy_result.allowed:
                self.errors.append(
                    {
                        "policy": policy_result.rule_id,
                        "path": policy_result.path,
                        "error": policy_result.reason,
                    }
                )
                continue
            if policy_result.path in seen_paths:
                self.errors.append(
                    {
                        "policy": "RF-12",
                        "path": policy_result.path,
                        "error": "duplicate target path in action batch",
                    }
                )
                continue
            seen_paths.add(policy_result.path or "")
            try:
                self._preflight_file_action(action)
            except Exception as exc:
                self.errors.append({"path": policy_result.path, "error": str(exc)})

        if self.errors:
            return self._result("blocked")

        snapshots = self._snapshot_actions(actions) if not dry_run else {}
        try:
            for action in actions:
                self._execute_dict_action(action, dry_run)
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Action batch failed; restoring original file state: %s", exc)
            self.errors.append({"action": str(action)[:200], "error": str(exc)})
            if not dry_run:
                try:
                    self._rollback_actions(snapshots)
                    self.executed = [
                        {"action": "Restore original batch state", "status": "rolled_back"}
                    ]
                    return self._result("rolled_back")
                except OSError as rollback_error:
                    self.errors.append({"rollback_error": type(rollback_error).__name__})
                    return self._result("rollback_failed")
            return self._result("failed")

        return self._result("completed")

    def _snapshot_actions(self, actions: list[dict[str, Any]]) -> dict[Path, dict[str, Any]]:
        """Capture bytes and permissions for every target before the first write."""
        snapshots: dict[Path, dict[str, Any]] = {}
        for action in actions:
            target = self._resolve_target(action.get("file", ""))
            if target in snapshots:
                continue
            if target.is_file():
                snapshots[target] = {
                    "exists": True,
                    "content": target.read_bytes(),
                    "mode": stat.S_IMODE(target.stat().st_mode),
                }
            else:
                snapshots[target] = {"exists": False, "content": None, "mode": None}
        return snapshots

    def _rollback_actions(self, snapshots: dict[Path, dict[str, Any]]) -> None:
        """Restore original bytes/modes and remove files created by the failed batch."""
        created_directories: set[Path] = set()
        for target in snapshots:
            parent = target.parent
            while parent != self.repo_path and self.repo_path in parent.parents:
                if not parent.exists():
                    created_directories.add(parent)
                parent = parent.parent

        for target, snapshot in snapshots.items():
            if snapshot["exists"]:
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary_path: str | None = None
                try:
                    with tempfile.NamedTemporaryFile(
                        mode="wb",
                        dir=target.parent,
                        prefix=".repoforge-rollback-",
                        delete=False,
                    ) as stream:
                        temporary_path = stream.name
                        stream.write(snapshot["content"])
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.replace(temporary_path, target)
                    os.chmod(target, snapshot["mode"])
                finally:
                    if temporary_path and os.path.exists(temporary_path):
                        os.unlink(temporary_path)
            elif target.exists() and target.is_file():
                target.unlink()

        for directory in sorted(
            created_directories, key=lambda item: len(item.parts), reverse=True
        ):
            try:
                directory.rmdir()
            except OSError:
                # Keep non-empty directories; rollback must never delete unrelated data.
                pass

    def _result(self, status: str) -> dict[str, Any]:
        completed = sum(
            1 for item in self.executed if item.get("status") in ("created", "modified", "ok")
        )
        return {
            "status": status,
            "executed": self.executed,
            "errors": self.errors,
            "completed": completed,
            "policy_audit": list(self.policy.audit_events),
        }

    def _resolve_target(self, filepath: str) -> Path:
        """Resolve a relative path and reject traversal or symlink escapes."""
        if not isinstance(filepath, str) or not filepath.strip():
            raise ValueError("action file path must be a non-empty string")
        normalized = filepath.replace("\\", "/")
        relative = PurePosixPath(normalized)
        windows = PureWindowsPath(filepath)
        if relative.is_absolute() or windows.is_absolute() or windows.drive:
            raise ValueError("absolute paths are not allowed")
        if any(part in {"..", ""} for part in relative.parts):
            raise ValueError("path traversal is not allowed")
        for part in relative.parts:
            if ":" in part or part.endswith((".", " ")) or PureWindowsPath(part).is_reserved():
                raise ValueError(
                    "Windows alternate data stream, reserved, or aliased "
                    "path components are not allowed"
                )
        candidate = self.repo_path.joinpath(*relative.parts)
        cursor = self.repo_path
        for part in relative.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise ValueError("symlink paths are not allowed")
        target = candidate.resolve()
        try:
            target.relative_to(self.repo_path)
        except ValueError as exc:
            raise ValueError("action path escapes the repository root") from exc
        return target

    def _preflight_file_action(self, action: dict[str, Any]) -> None:
        if not isinstance(action, dict):
            raise ValueError("action must be an object")
        action_type = str(action.get("type", "")).lower()
        filepath = action.get("file", "")
        target = self._resolve_target(filepath)
        if action_type in ("modify", "delete") and target.is_file():
            target_info = target.stat(follow_symlinks=False)
            if target_info.st_nlink > 1:
                raise ValueError("hard-linked mutation targets are not allowed")

        if action_type in ("create", "modify"):
            if not isinstance(action.get("content", ""), str):
                raise ValueError("action content must be a string")
            if target.exists() and target.is_dir():
                raise ValueError("action target must be a file, not a directory")
            if action_type == "create" and target.exists():
                raise FileExistsError(f"create action will not overwrite existing file: {filepath}")
            if action_type == "modify" and not target.is_file():
                raise FileNotFoundError(f"modify action target does not exist: {filepath}")
        elif action_type == "delete" and target.exists() and not target.is_file():
            raise ValueError("delete action may only remove regular files")
        elif action_type not in ("create", "modify", "delete"):
            raise ValueError(f"unsupported or incomplete action type: {action_type!r}")

    def _execute_dict_action(self, action: dict[str, Any], dry_run: bool) -> None:
        action_type = str(action.get("type", "")).lower()
        filepath = action.get("file", "")
        content = action.get("content", "")
        if action_type in ("create", "modify"):
            self._write_file(filepath, content, dry_run, mode=action_type)
        elif action_type == "delete":
            self._delete_file(filepath, dry_run)

    def _write_file(
        self,
        filepath: str,
        content: str,
        dry_run: bool,
        *,
        mode: str,
    ) -> None:
        target = self._resolve_target(filepath)
        if target.exists() and target.is_dir():
            raise ValueError("action target must be a file, not a directory")
        if mode == "create" and target.exists():
            raise FileExistsError(f"create action will not overwrite existing file: {filepath}")
        if mode == "modify" and not target.is_file():
            raise FileNotFoundError(f"modify action target does not exist: {filepath}")
        if mode == "modify" and target.stat(follow_symlinks=False).st_nlink > 1:
            raise ValueError("hard-linked mutation targets are not allowed")
        if not isinstance(content, str):
            raise ValueError("action content must be a string")
        if dry_run:
            logger.info("[DRY RUN] Would %s %s", mode, target)
            self.executed.append({"action": f"{mode.title()} {filepath}", "status": "dry_run"})
            return

        target.parent.mkdir(parents=True, exist_ok=True)
        payload = content.encode("utf-8")
        if mode == "create":
            with target.open("xb") as stream:
                stream.write(payload)
            status = "created"
        else:
<<<<<<< HEAD
            temporary_path: str | None = None
            try:
                # Write beside the destination so os.replace stays on one filesystem.
                # The destination remains intact until the complete payload is flushed.
                with tempfile.NamedTemporaryFile(
                    mode="wb",
                    dir=target.parent,
                    prefix=".repoforge-write-",
                    delete=False,
                ) as stream:
                    temporary_path = stream.name
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())

                # Re-resolve immediately before replacement to catch path redirection.
                if self._resolve_target(filepath) != target:
                    raise ValueError("action target changed during write")
                if not target.is_file() or target.stat(follow_symlinks=False).st_nlink > 1:
                    raise ValueError("modify target changed or became unsafe during write")
                os.replace(temporary_path, target)
                temporary_path = None
            finally:
                if temporary_path and os.path.exists(temporary_path):
                    os.unlink(temporary_path)
=======
            # Replace the file atomically so a crash or disk error cannot leave
            # a truncated target. Keep the existing permission bits.
            original_mode = stat.S_IMODE(target.stat().st_mode)
            temporary_path: str | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=target.parent,
                    prefix=f".{target.name}.repoforge-",
                    delete=False,
                ) as stream:
                    temporary_path = stream.name
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                # The handle is closed before replacement (required on Windows).
                if self._resolve_target(filepath) != target or not target.is_file():
                    raise SecurityError("mutation target changed during atomic write")
                os.chmod(temporary_path, original_mode)
                os.replace(temporary_path, target)
                temporary_path = None
            finally:
                if temporary_path:
                    Path(temporary_path).unlink(missing_ok=True)
>>>>>>> 78b3a42 (Make approved file modifications atomic)
            status = "modified"
        logger.info("%s: %s", status.title(), target)
        self.executed.append({"action": f"{mode.title()} {filepath}", "status": status})

    def _delete_file(self, filepath: str, dry_run: bool) -> None:
        target = self._resolve_target(filepath)
        if not target.exists():
            raise FileNotFoundError(f"delete target does not exist: {filepath}")
        if not target.is_file():
            raise ValueError("delete action may only remove regular files")
        if dry_run:
            logger.info("[DRY RUN] Would delete %s", target)
            self.executed.append({"action": f"Delete {filepath}", "status": "dry_run"})
            return
        target.unlink()
        logger.info("Deleted: %s", target)
        self.executed.append({"action": f"Delete {filepath}", "status": "ok"})
