"""RepoBox — Isolated repository intake, inspection, creation, checkpointing, and export.

Reuses RepoForge's canonical engines (Blacksmith, CodebaseIndexer, Validator,
TestForge, ActionRunner, plan_digest, and scaffolder) inside an isolated project
store so original user directories are never silently mutated or deleted.

Important security boundary: RepoBox workspaces provide directory isolation on
the local filesystem, NOT an OS/container execution sandbox. Target test
execution remains fail-closed (`blocked_unisolated`) until a verified container
sandbox backend is added.
"""

from __future__ import annotations

import asyncio
import difflib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import fcntl as _fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    _fcntl = None  # type: ignore[assignment]

from repoforge.action_runner import ActionRunner
from repoforge.blacksmith import SKIP_DIRS, Blacksmith
from repoforge.dictionary import CodebaseIndexer
from repoforge.plan_digest import (
    build_checkpoint_manifest,
    compute_bytes_sha256,
    compute_file_sha256,
    compute_plan_digest,
    verify_plan_approval,
)
from repoforge.policy import PolicyEngine
from repoforge.scaffolder import VALID_TEMPLATES, scaffold_repository
from repoforge.target_workspace import create_repair_branch
from repoforge.testing import TestForge
from repoforge.validator import Validator

REPOBOX_SCHEMA_VERSION = "1.0"
_PROJECT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_CHECKPOINT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")
_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
_IMPORT_SKIP_DIRS = SKIP_DIRS - {".git"}
_SAFE_GIT_ARGS: tuple[str, ...] = (
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.hooksPath=/dev/null",
)


def default_box_root() -> Path:
    """Return the configured RepoBox root directory."""
    env_dir = os.environ.get("REPOFORGE_BOX_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return (Path.home() / ".repoforge" / "repobox").resolve()


def validate_project_id(project_id: str) -> str:
    """Validate a RepoBox project identifier against traversal and unsafe characters."""
    cleaned = project_id.strip()
    if (
        not cleaned
        or cleaned in {".", ".."}
        or "/" in cleaned
        or "\\" in cleaned
        or not _PROJECT_ID_RE.match(cleaned)
    ):
        raise ValueError(
            "project_id must be 1-64 safe characters (alphanumeric, '.', '_', '-') "
            "and must not contain path separators"
        )
    return cleaned


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


_REGISTRY_LOCKS_GUARD = threading.Lock()
_REGISTRY_LOCKS: dict[Path, threading.RLock] = {}


def _registry_lock_for(root: Path) -> threading.RLock:
    resolved = root.resolve()
    with _REGISTRY_LOCKS_GUARD:
        lock = _REGISTRY_LOCKS.get(resolved)
        if lock is None:
            lock = threading.RLock()
            _REGISTRY_LOCKS[resolved] = lock
        return lock


@contextmanager
def _cross_process_lock(lock_path: Path, thread_lock: threading.RLock) -> Iterator[None]:
    """Serialize registry access across both threads and separate OS processes."""
    with thread_lock:
        if _fcntl is None:
            yield
            return
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open("a+", encoding="utf-8") as lock_file:
            _fcntl.flock(lock_file.fileno(), _fcntl.LOCK_EX)
            try:
                yield
            finally:
                _fcntl.flock(lock_file.fileno(), _fcntl.LOCK_UN)


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        for attempt in range(6):
            try:
                os.replace(tmp_path, path)
                break
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.01 * (attempt + 1))
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def validate_checkpoint_id(checkpoint_id: str) -> str:
    """Validate a RepoBox checkpoint identifier against path traversal."""
    cleaned = checkpoint_id.strip()
    if (
        not cleaned
        or cleaned in {".", ".."}
        or "/" in cleaned
        or "\\" in cleaned
        or not _CHECKPOINT_ID_RE.match(cleaned)
    ):
        raise ValueError(
            "checkpoint_id must be 1-81 safe characters (alphanumeric, '.', '_', '-') "
            "and must not contain path separators"
        )
    return cleaned


def validate_plan_digest(digest: str) -> str:
    """Validate a 64-character lowercase hex SHA-256 plan digest."""
    cleaned = digest.strip().lower()
    if not _DIGEST_RE.match(cleaned):
        raise ValueError("plan digest must be a 64-character hexadecimal SHA-256 string")
    return cleaned


def _git_current_branch(repo_dir: Path) -> str | None:
    if not (repo_dir / ".git").exists():
        return None
    res = subprocess.run(
        ["git", *_SAFE_GIT_ARGS, "branch", "--show-current"],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else None


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".bin", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _git_head_sha(repo_dir: Path) -> str:
    if not (repo_dir / ".git").exists():
        return "no-git"
    res = subprocess.run(
        ["git", *_SAFE_GIT_ARGS, "rev-parse", "HEAD"],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else "no-git"


def _quarantine_git_hooks(workspace: Path) -> int:
    """Remove any copied .git/hooks/* files so untrusted repos cannot execute host hooks."""
    hooks_dir = workspace / ".git" / "hooks"
    if hooks_dir.is_symlink():
        hooks_dir.unlink()
        return 1
    if not hooks_dir.is_dir():
        return 0
    removed = 0
    for item in list(hooks_dir.rglob("*")):
        if item.is_symlink() or item.is_file():
            item.unlink(missing_ok=True)
            removed += 1
    return removed


def _safe_copy_tree(source: Path, dest: Path, *, skip_dirs: set[str]) -> int:
    """Copy a directory tree without following symlinks that escape source."""
    src_root = source.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    copied = 0
    for current_root, dirs, files in os.walk(src_root, followlinks=False):
        current_path = Path(current_root)
        rel_dir = current_path.relative_to(src_root)
        dirs[:] = sorted(d for d in dirs if d not in skip_dirs)
        for dirname in list(dirs):
            candidate = current_path / dirname
            if candidate.is_symlink():
                dirs.remove(dirname)
                raise PermissionError(f"Refusing to import symlink directory: {rel_dir / dirname}")
        for filename in sorted(files):
            src_file = current_path / filename
            rel_file = rel_dir / filename
            if src_file.is_symlink():
                resolved = src_file.resolve()
                try:
                    resolved.relative_to(src_root)
                except ValueError as exc:
                    raise PermissionError(
                        f"Refusing to import escaping symlink: {rel_file}"
                    ) from exc
                continue
            target_file = dest / rel_file
            target_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, target_file)
            copied += 1
    return copied


class RepoBox:
    """Managed project environment storing isolated workspaces, reports, and checkpoints."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root).expanduser().resolve() if root is not None else default_box_root()
        self.projects_dir = self.root / "projects"
        self.registry_path = self.root / "registry.json"
        self._registry_lock_path = self.root / ".registry.lock"
        self._lock = _registry_lock_for(self.root)

    def _load_registry_unlocked(self) -> dict[str, Any]:
        if not self.registry_path.exists():
            return {"schema_version": REPOBOX_SCHEMA_VERSION, "projects": {}}
        payload = json.loads(self.registry_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("projects"), dict):
            raise ValueError(f"Corrupted RepoBox registry: {self.registry_path}")
        return payload

    def _save_registry_unlocked(self, registry: dict[str, Any]) -> None:
        registry["schema_version"] = REPOBOX_SCHEMA_VERSION
        _atomic_write_json(self.registry_path, registry)

    @contextmanager
    def _registry_transaction(self) -> Iterator[dict[str, Any]]:
        """Atomically load, mutate, and persist registry.json under a cross-process lock."""
        with _cross_process_lock(self._registry_lock_path, self._lock):
            registry = self._load_registry_unlocked()
            yield registry
            self._save_registry_unlocked(registry)

    def _load_registry(self) -> dict[str, Any]:
        with _cross_process_lock(self._registry_lock_path, self._lock):
            return self._load_registry_unlocked()

    def _save_registry(self, registry: dict[str, Any]) -> None:
        with _cross_process_lock(self._registry_lock_path, self._lock):
            self._save_registry_unlocked(registry)

    def _project_dir(self, project_id: str) -> Path:
        pid = validate_project_id(project_id)
        candidate = (self.projects_dir / pid).resolve()
        try:
            candidate.relative_to(self.projects_dir.resolve())
        except ValueError as exc:
            raise ValueError(f"project_id escapes RepoBox root: {project_id!r}") from exc
        return candidate

    def workspace_path(self, project_id: str) -> Path:
        project_dir = self._project_dir(project_id)
        ws = project_dir / "workspace"
        if not ws.is_dir():
            raise FileNotFoundError(f"Project not found in RepoBox: {project_id!r}")
        return ws

    def import_repo(
        self,
        source_path: str | Path,
        *,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Copy an existing local repository into an isolated RepoBox workspace."""
        src = Path(source_path).expanduser().resolve()
        if not src.is_dir():
            raise ValueError(f"source_path must be an existing directory: {source_path}")
        if project_id is None:
            try:
                pid = validate_project_id(src.name)
            except ValueError as exc:
                raise ValueError(
                    f"Folder name {src.name!r} is not a valid RepoBox project ID: {exc}. "
                    "Pass --id <safe-name> (for example: --id my-repo)."
                ) from exc
        else:
            pid = validate_project_id(project_id)
        project_dir = self._project_dir(pid)
        if project_dir.exists():
            raise FileExistsError(f"Project {pid!r} already exists in RepoBox")

        ws = project_dir / "workspace"
        try:
            copied_files = _safe_copy_tree(src, ws, skip_dirs=_IMPORT_SKIP_DIRS)
            quarantined_hooks = _quarantine_git_hooks(ws)
        except Exception:
            shutil.rmtree(project_dir, ignore_errors=True)
            raise

        (project_dir / "snapshots").mkdir(parents=True, exist_ok=True)
        (project_dir / "reports").mkdir(parents=True, exist_ok=True)
        now = _utc_now()
        base_sha = _git_head_sha(ws)
        metadata = {
            "schema_version": REPOBOX_SCHEMA_VERSION,
            "project_id": pid,
            "origin_type": "local_import",
            "origin_source": str(src),
            "base_git_sha": base_sha,
            "files_imported": copied_files,
            "quarantined_git_hooks": quarantined_hooks,
            "created_at_utc": now,
            "updated_at_utc": now,
            "checkpoints": [],
            "isolation_note": (
                "Filesystem workspace copy only; target test execution remains "
                "blocked until a verified OS container sandbox is configured."
            ),
        }
        _atomic_write_json(project_dir / "metadata.json", metadata)

        with self._registry_transaction() as registry:
            registry["projects"][pid] = {
                "project_id": pid,
                "origin_type": "local_import",
                "origin_source": str(src),
                "base_git_sha": base_sha,
                "files_imported": copied_files,
                "created_at_utc": now,
                "updated_at_utc": now,
                "checkpoint_count": 0,
                "last_inspection_passed": None,
            }
        return metadata

    def create_project(
        self,
        project_name: str,
        *,
        template: str = "python-lib",
        description: str = "",
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """Scaffold a brand-new validated repository directly inside RepoBox."""
        if template not in VALID_TEMPLATES:
            raise ValueError(f"Unknown template {template!r}; choose from {VALID_TEMPLATES}")
        pid = validate_project_id(project_id or project_name)
        project_dir = self._project_dir(pid)
        if project_dir.exists():
            raise FileExistsError(f"Project {pid!r} already exists in RepoBox")

        stage_parent = project_dir / "_stage"
        ws = project_dir / "workspace"
        try:
            stage_parent.mkdir(parents=True, exist_ok=True)
            scaffold = scaffold_repository(
                project_name,
                stage_parent,
                template=template,
                description=description,
            )
            shutil.move(scaffold["path"], ws)
            shutil.rmtree(stage_parent, ignore_errors=True)
            validation = asyncio.run(Validator(str(ws)).validate(run_tests=False))
        except Exception:
            shutil.rmtree(project_dir, ignore_errors=True)
            raise

        (project_dir / "snapshots").mkdir(parents=True, exist_ok=True)
        (project_dir / "reports").mkdir(parents=True, exist_ok=True)
        now = _utc_now()
        after_hashes = {rel: compute_file_sha256(ws / rel) for rel in scaffold["created_files"]}
        initial_digest = compute_plan_digest(
            base_git_sha="created",
            actions=[{"type": "create", "file": rel} for rel in scaffold["created_files"]],
            before_hashes={rel: None for rel in scaffold["created_files"]},
        )
        init_manifest = build_checkpoint_manifest(
            base_git_sha="created",
            plan_digest=initial_digest,
            before_hashes={rel: None for rel in scaffold["created_files"]},
            after_hashes=after_hashes,
            validation_passed=bool(validation.get("passed")),
        )
        chk_id = "chk-000-initial"
        _atomic_write_json(project_dir / "snapshots" / chk_id / "manifest.json", init_manifest)

        metadata = {
            "schema_version": REPOBOX_SCHEMA_VERSION,
            "project_id": pid,
            "origin_type": "scaffold",
            "template": template,
            "package_name": scaffold["package_name"],
            "base_git_sha": "created",
            "created_files": scaffold["created_files"],
            "initial_validation_passed": bool(validation.get("passed")),
            "created_at_utc": now,
            "updated_at_utc": now,
            "checkpoints": [chk_id],
        }
        _atomic_write_json(project_dir / "metadata.json", metadata)

        with self._registry_transaction() as registry:
            registry["projects"][pid] = {
                "project_id": pid,
                "origin_type": "scaffold",
                "template": template,
                "base_git_sha": "created",
                "files_imported": len(scaffold["created_files"]),
                "created_at_utc": now,
                "updated_at_utc": now,
                "checkpoint_count": 1,
                "last_inspection_passed": bool(validation.get("passed")),
            }
        return metadata

    def list_projects(self) -> list[dict[str, Any]]:
        """List all projects managed inside RepoBox."""
        registry = self._load_registry()
        return [registry["projects"][pid] for pid in sorted(registry["projects"])]

    def inspect_project(self, project_id: str) -> dict[str, Any]:
        """Run Blacksmith, CodebaseIndexer, Validator (static), and TestForge discovery."""
        ws = self.workspace_path(project_id)
        project_dir = self._project_dir(project_id)

        blacksmith_report = Blacksmith(ws).run(apply_fixes=False)
        index_summary = CodebaseIndexer(ws).build()["summary"]
        validation = asyncio.run(Validator(str(ws)).validate(run_tests=False))
        test_plan = TestForge(ws).run(execute=False)

        report = {
            "schema_version": REPOBOX_SCHEMA_VERSION,
            "project_id": project_id,
            "inspected_at_utc": _utc_now(),
            "workspace": str(ws),
            "base_git_sha": _git_head_sha(ws),
            "blacksmith": blacksmith_report,
            "codebase_index_summary": index_summary,
            "static_validation": validation,
            "test_discovery": test_plan,
        }
        report_path = project_dir / "reports" / "latest_inspection.json"
        _atomic_write_json(report_path, report)

        with self._registry_transaction() as registry:
            if project_id in registry["projects"]:
                registry["projects"][project_id]["updated_at_utc"] = report["inspected_at_utc"]
                registry["projects"][project_id]["last_inspection_passed"] = bool(
                    validation.get("passed")
                )
        return report

    def prepare_repair_branch(self, project_id: str, task: str) -> str:
        """Create and switch the isolated workspace onto a repoforge/repair/<task> branch."""
        ws = self.workspace_path(project_id)
        current = subprocess.run(
            ["git", *_SAFE_GIT_ARGS, "branch", "--show-current"],
            cwd=ws,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        base_ref = (
            current.stdout.strip() if current.returncode == 0 and current.stdout.strip() else None
        )
        return create_repair_branch(ws, task, base_ref=base_ref)

    def propose_modifications(
        self,
        project_id: str,
        actions: list[dict[str, Any]],
        *,
        repair_task: str | None = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        """Build a reviewable diff and cryptographic SHA-256 plan digest without mutating files."""
        if not actions:
            raise ValueError("actions must contain at least one modification")
        ws = self.workspace_path(project_id)
        project_dir = self._project_dir(project_id)
        ws_root = ws.resolve()

        # Validate ALL actions before mutating Git branch state via prepare_repair_branch().
        validated_targets: list[tuple[dict[str, Any], str, Path]] = []
        for action in actions:
            if not isinstance(action, dict):
                raise ValueError("each action must be a JSON object")
            rel_norm = PolicyEngine._normalize_path(action.get("file"))
            if rel_norm is None:
                raise ValueError(f"Invalid or unsafe action path: {action.get('file')!r}")
            lexical_target = ws / rel_norm
            target = lexical_target.resolve()
            try:
                target.relative_to(ws_root)
            except ValueError as exc:
                raise ValueError(f"Action path escapes workspace: {rel_norm}") from exc
            if target != lexical_target:
                raise PermissionError(f"Symlink traversal detected for action path: {rel_norm}")

            action_copy = dict(action)
            action_copy["file"] = rel_norm
            validated_targets.append((action_copy, rel_norm, target))

        if repair_task is not None:
            self.prepare_repair_branch(project_id, repair_task)

        base_sha = _git_head_sha(ws)
        branch = _git_current_branch(ws)
        before_hashes: dict[str, str | None] = {}
        diffs: dict[str, str] = {}
        normalized_actions: list[dict[str, Any]] = []

        for action_copy, rel_norm, target in validated_targets:
            normalized_actions.append(action_copy)
            before_hashes[rel_norm] = compute_file_sha256(target)
            old_text = (
                target.read_text(encoding="utf-8", errors="replace") if target.exists() else ""
            )
            new_text = str(action_copy.get("content", ""))
            diffs[rel_norm] = "".join(
                difflib.unified_diff(
                    old_text.splitlines(keepends=True),
                    new_text.splitlines(keepends=True),
                    fromfile=f"a/{rel_norm}",
                    tofile=f"b/{rel_norm}",
                )
            )

        digest = compute_plan_digest(
            base_git_sha=base_sha,
            actions=normalized_actions,
            before_hashes=before_hashes,
        )
        proposal = {
            "schema_version": REPOBOX_SCHEMA_VERSION,
            "project_id": validate_project_id(project_id),
            "created_at_utc": _utc_now(),
            "branch": branch,
            "base_git_sha": base_sha,
            "plan_digest": digest,
            "actions": normalized_actions,
            "before_hashes": before_hashes,
            "diffs": diffs,
        }
        if persist:
            proposals_dir = project_dir / "proposals"
            _atomic_write_json(proposals_dir / f"{digest}.json", proposal)
            _atomic_write_json(
                proposals_dir / "latest.json",
                {
                    "schema_version": REPOBOX_SCHEMA_VERSION,
                    "plan_digest": digest,
                    "created_at_utc": proposal["created_at_utc"],
                },
            )
        return proposal

    def get_proposal(self, project_id: str, digest: str | None = None) -> dict[str, Any]:
        """Load a persisted proposal by digest, or the latest proposal if digest is omitted."""
        self.workspace_path(project_id)
        project_dir = self._project_dir(project_id)
        proposals_dir = project_dir / "proposals"
        if digest is None:
            latest_path = proposals_dir / "latest.json"
            if not latest_path.is_file():
                raise FileNotFoundError(
                    f"No saved modification proposals found for project {project_id!r}"
                )
            latest_meta = json.loads(latest_path.read_text(encoding="utf-8"))
            target_digest = validate_plan_digest(str(latest_meta["plan_digest"]))
        else:
            target_digest = validate_plan_digest(digest)
        proposal_path = (proposals_dir / f"{target_digest}.json").resolve()
        try:
            proposal_path.relative_to(proposals_dir.resolve())
        except ValueError as exc:
            raise ValueError(f"Proposal path escapes RepoBox: {target_digest}") from exc
        if not proposal_path.is_file():
            raise FileNotFoundError(
                f"Proposal {target_digest!r} not found for project {project_id!r}"
            )
        payload = json.loads(proposal_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"Corrupted proposal payload: {proposal_path}")
        return payload

    def get_diff(
        self,
        project_id: str,
        *,
        digest: str | None = None,
        checkpoint_id: str | None = None,
    ) -> dict[str, Any]:
        """Return unified diff details for a saved proposal or checkpoint."""
        if digest is not None and checkpoint_id is not None:
            raise ValueError("Specify either digest or checkpoint_id, not both")
        self.workspace_path(project_id)
        project_dir = self._project_dir(project_id)

        if checkpoint_id is not None:
            chk_id = validate_checkpoint_id(checkpoint_id)
            snapshots_root = (project_dir / "snapshots").resolve()
            chk_dir = (snapshots_root / chk_id).resolve()
            try:
                chk_dir.relative_to(snapshots_root)
            except ValueError as exc:
                raise ValueError(f"checkpoint_id escapes snapshots: {checkpoint_id!r}") from exc
            manifest_path = chk_dir / "manifest.json"
            if not manifest_path.is_file():
                raise FileNotFoundError(
                    f"Checkpoint {chk_id!r} not found for project {project_id!r}"
                )
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            patch_path = chk_dir / "diff.patch"
            patch_text = patch_path.read_text(encoding="utf-8") if patch_path.is_file() else ""
            return {
                "schema_version": REPOBOX_SCHEMA_VERSION,
                "source": "checkpoint",
                "project_id": validate_project_id(project_id),
                "checkpoint_id": chk_id,
                "plan_digest": manifest.get("plan_digest"),
                "base_git_sha": manifest.get("base_git_sha"),
                "touched_paths": manifest.get("touched_paths", []),
                "unified_diff": patch_text,
            }

        proposal = self.get_proposal(project_id, digest=digest)
        diffs = dict(proposal.get("diffs", {}))
        return {
            "schema_version": REPOBOX_SCHEMA_VERSION,
            "source": "proposal",
            "project_id": proposal["project_id"],
            "plan_digest": proposal["plan_digest"],
            "base_git_sha": proposal["base_git_sha"],
            "branch": proposal.get("branch"),
            "files": sorted(diffs),
            "diffs": diffs,
            "unified_diff": "\n".join(diffs[k] for k in sorted(diffs)),
        }

    def apply_saved_proposal(
        self,
        project_id: str,
        *,
        approved_digest: str,
        proposal_digest: str | None = None,
    ) -> dict[str, Any]:
        """Load a persisted proposal and apply it only when approved_digest matches."""
        proposal = self.get_proposal(project_id, digest=proposal_digest)
        return self.apply_proposal(project_id, proposal, approved_digest=approved_digest)

    def apply_proposal(
        self,
        project_id: str,
        proposal: dict[str, Any],
        *,
        approved_digest: str,
    ) -> dict[str, Any]:
        """Verify plan digest + pre-write hashes, apply atomically, validate, and checkpoint."""
        ws = self.workspace_path(project_id)
        project_dir = self._project_dir(project_id)
        current_sha = _git_head_sha(ws)
        actions = list(proposal["actions"])
        before_hashes = dict(proposal["before_hashes"])

        check = verify_plan_approval(
            repo_root=ws,
            approved_digest=approved_digest,
            expected_base_sha=str(proposal["base_git_sha"]),
            current_base_sha=current_sha,
            actions=actions,
            expected_before_hashes=before_hashes,
        )
        if not check.valid:
            return {
                "status": "blocked",
                "reason": check.reason,
                "computed_digest": check.computed_digest,
            }

        # Capture exact raw pre-write bytes before ActionRunner writes so rollback is lossless.
        before_bytes: dict[str, bytes | None] = {}
        for rel in sorted(before_hashes):
            target = (ws / rel).resolve()
            try:
                target.relative_to(ws.resolve())
            except ValueError:
                return {"status": "blocked", "reason": f"path escapes repository root: {rel}"}
            before_bytes[rel] = target.read_bytes() if target.is_file() else None

        approved_paths = {str(a["file"]).replace("\\", "/") for a in actions}
        runner = ActionRunner(ws)
        apply_result = runner.run(actions, dry_run=False, approved_paths=approved_paths)
        if apply_result.get("status") != "completed":
            errors = apply_result.get("errors", [])
            reason = (
                str(errors[0].get("error", "action execution blocked"))
                if errors and isinstance(errors[0], dict)
                else "action execution failed"
            )
            return {"status": "failed", "reason": reason, "apply_result": apply_result}

        validation = asyncio.run(Validator(str(ws)).validate(run_tests=False))
        after_hashes = {
            rel: compute_file_sha256((ws / rel).resolve()) for rel in sorted(approved_paths)
        }
        manifest = build_checkpoint_manifest(
            base_git_sha=current_sha,
            plan_digest=check.computed_digest,
            before_hashes=before_hashes,
            after_hashes=after_hashes,
            validation_passed=bool(validation.get("passed")),
        )
        manifest["branch"] = _git_current_branch(ws)
        manifest["has_before_snapshot"] = True

        metadata = json.loads((project_dir / "metadata.json").read_text(encoding="utf-8"))
        existing_chks = list(metadata.get("checkpoints", []))
        chk_id = f"chk-{len(existing_chks):03d}-{check.computed_digest[:8]}"
        chk_dir = project_dir / "snapshots" / chk_id
        before_root = (chk_dir / "before").resolve()
        for rel, raw in before_bytes.items():
            if raw is None:
                continue
            snap_file = (before_root / rel).resolve()
            snap_file.relative_to(before_root)
            _atomic_write_bytes(snap_file, raw)
        _atomic_write_json(chk_dir / "manifest.json", manifest)
        diff_bundle = "\n".join(proposal.get("diffs", {}).values())
        (chk_dir / "diff.patch").write_text(diff_bundle, encoding="utf-8")

        now = _utc_now()
        existing_chks.append(chk_id)
        metadata["checkpoints"] = existing_chks
        metadata["updated_at_utc"] = now
        _atomic_write_json(project_dir / "metadata.json", metadata)

        with self._registry_transaction() as registry:
            if project_id in registry["projects"]:
                registry["projects"][project_id]["checkpoint_count"] = len(existing_chks)
                registry["projects"][project_id]["updated_at_utc"] = now
                registry["projects"][project_id]["last_inspection_passed"] = bool(
                    validation.get("passed")
                )

        return {
            "status": "completed",
            "checkpoint_id": chk_id,
            "manifest": manifest,
            "static_validation": validation,
        }

    def rollback_checkpoint(self, project_id: str, checkpoint_id: str) -> dict[str, Any]:
        """Restore exact before-state from a verified checkpoint snapshot inside the workspace."""
        pid = validate_project_id(project_id)
        chk_id = validate_checkpoint_id(checkpoint_id)
        ws = self.workspace_path(pid)
        project_dir = self._project_dir(pid)

        if (ws / ".git").exists():
            current_branch = _git_current_branch(ws)
            if not current_branch or not current_branch.startswith(
                PolicyEngine.REPAIR_BRANCH_PREFIX
            ):
                return {
                    "status": "blocked",
                    "reason": (
                        "rollback requires a dedicated branch named repoforge/repair/<task>; "
                        f"current branch is {current_branch!r}"
                    ),
                }

        snapshots_root = (project_dir / "snapshots").resolve()
        chk_dir = (snapshots_root / chk_id).resolve()
        try:
            chk_dir.relative_to(snapshots_root)
        except ValueError as exc:
            raise ValueError(f"checkpoint_id escapes snapshots: {checkpoint_id!r}") from exc

        manifest_path = chk_dir / "manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError(f"Checkpoint {chk_id!r} not found for project {pid!r}")

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        before_hashes = manifest.get("before_hashes")
        if not isinstance(before_hashes, dict) or not before_hashes:
            return {"status": "blocked", "reason": "checkpoint manifest has no before_hashes"}
        if not manifest.get("has_before_snapshot", False):
            return {
                "status": "blocked",
                "reason": (
                    f"checkpoint {chk_id!r} has no stored before-state snapshot "
                    "(cannot safely roll back)"
                ),
            }

        before_root = (chk_dir / "before").resolve()
        ws_root = ws.resolve()
        staged_restore: list[tuple[str, Path, bytes | None, str | None]] = []

        # Preflight and cryptographically verify every snapshot before writing anything.
        for rel, expected_hash in sorted(before_hashes.items()):
            norm_rel = PolicyEngine._normalize_path(rel)
            if norm_rel is None:
                return {"status": "blocked", "reason": f"unsafe path in manifest: {rel!r}"}
            lexical_target = ws / norm_rel
            target = lexical_target.resolve()
            try:
                target.relative_to(ws_root)
            except ValueError:
                return {
                    "status": "blocked",
                    "reason": f"manifest path escapes workspace: {norm_rel}",
                }
            if target != lexical_target:
                return {
                    "status": "blocked",
                    "reason": f"symlink traversal detected on rollback target: {norm_rel}",
                }

            if expected_hash is None:
                staged_restore.append((norm_rel, target, None, None))
                continue

            snap_lexical = before_root / norm_rel
            snap_file = snap_lexical.resolve()
            try:
                snap_file.relative_to(before_root)
            except ValueError:
                return {
                    "status": "blocked",
                    "reason": f"snapshot path escapes checkpoint directory: {norm_rel}",
                }
            if snap_file != snap_lexical or not snap_file.is_file():
                return {
                    "status": "blocked",
                    "reason": f"missing or invalid before-snapshot file for {norm_rel}",
                }
            raw = snap_file.read_bytes()
            actual_snap_hash = compute_bytes_sha256(raw)
            if actual_snap_hash != expected_hash:
                return {
                    "status": "blocked",
                    "reason": f"checkpoint snapshot integrity mismatch for {norm_rel}",
                }
            staged_restore.append((norm_rel, target, raw, expected_hash))

        restored_files: list[str] = []
        removed_files: list[str] = []
        for norm_rel, target, raw, _expected_hash in staged_restore:
            if raw is None:
                if target.exists():
                    target.unlink()
                    parent = target.parent
                    while parent != ws_root and parent.is_dir():
                        try:
                            parent.rmdir()
                        except OSError:
                            break
                        parent = parent.parent
                removed_files.append(norm_rel)
            else:
                _atomic_write_bytes(target, raw)
                restored_files.append(norm_rel)

        # Post-rollback integrity verification against manifest before_hashes.
        for norm_rel, target, _raw, expected_hash in staged_restore:
            actual_after = compute_file_sha256(target)
            if actual_after != expected_hash:
                return {
                    "status": "failed",
                    "reason": f"post-rollback verification mismatch for {norm_rel}",
                }

        now = _utc_now()
        metadata = json.loads((project_dir / "metadata.json").read_text(encoding="utf-8"))
        rollbacks = list(metadata.get("rollbacks", []))
        rollbacks.append(
            {
                "checkpoint_id": chk_id,
                "rolled_back_at_utc": now,
                "restored_files": restored_files,
                "removed_files": removed_files,
            }
        )
        metadata["rollbacks"] = rollbacks
        metadata["updated_at_utc"] = now
        _atomic_write_json(project_dir / "metadata.json", metadata)

        with self._registry_transaction() as registry:
            if pid in registry["projects"]:
                registry["projects"][pid]["updated_at_utc"] = now

        return {
            "status": "completed",
            "project_id": pid,
            "checkpoint_id": chk_id,
            "restored_files": restored_files,
            "removed_files": removed_files,
            "verified": True,
            "rolled_back_at_utc": now,
        }

    def build_graph(
        self,
        project_id: str,
        *,
        impact_file: str | None = None,
    ) -> dict[str, Any]:
        """Build or incrementally refresh the project's multi-language knowledge graph."""
        from repoforge.graph import RepoKnowledgeGraph

        ws = self.workspace_path(project_id)
        project_dir = self._project_dir(project_id)
        cache_path = project_dir / "reports" / "knowledge_graph.json"
        graph_engine = RepoKnowledgeGraph(ws, cache_path=cache_path)
        graph = graph_engine.build()
        result: dict[str, Any] = {
            "schema_version": REPOBOX_SCHEMA_VERSION,
            "project_id": validate_project_id(project_id),
            "cache_path": str(cache_path),
            "summary": graph["summary"],
        }
        if impact_file is not None:
            result["impact"] = graph_engine.analyze_impact(impact_file, graph=graph)
        return result

    def verify_project(
        self,
        project_id: str,
        *,
        sandbox: str = "none",
        sandbox_image: str = "python:3.12-slim",
        timeout: int = 120,
    ) -> dict[str, Any]:
        """Run static validation and optional Docker/gVisor tests, recording a digest."""
        if sandbox not in {"none", "docker", "gvisor"}:
            raise ValueError(f"sandbox must be 'none', 'docker', or 'gvisor', got {sandbox!r}")
        pid = validate_project_id(project_id)
        ws = self.workspace_path(pid)
        project_dir = self._project_dir(pid)

        run_tests = sandbox in {"docker", "gvisor"}
        validation = asyncio.run(
            Validator(str(ws)).validate(
                run_tests=run_tests,
                test_timeout=float(timeout),
                sandbox=sandbox,
                sandbox_image=sandbox_image,
            )
        )
        test_report = TestForge(ws).run(
            execute=run_tests,
            timeout=timeout,
            sandbox=sandbox,
            sandbox_image=sandbox_image,
        )
        now = _utc_now()
        payload: dict[str, Any] = {
            "schema_version": REPOBOX_SCHEMA_VERSION,
            "project_id": pid,
            "verified_at_utc": now,
            "sandbox": sandbox,
            "sandbox_image": sandbox_image if run_tests else None,
            "base_git_sha": _git_head_sha(ws),
            "static_validation": validation,
            "test_execution": test_report,
            "passed": bool(validation.get("passed"))
            and test_report.get("status") in {"planned", "no_tests_detected", "passed"},
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        verification_digest = compute_bytes_sha256(canonical.encode("utf-8"))
        payload["verification_digest"] = verification_digest

        _atomic_write_json(project_dir / "reports" / "latest_verification.json", payload)

        # Attach verification digest to the latest checkpoint manifest if one exists.
        meta_path = project_dir / "metadata.json"
        if meta_path.is_file():
            metadata = json.loads(meta_path.read_text(encoding="utf-8"))
            chks = list(metadata.get("checkpoints", []))
            if chks:
                latest_chk = chks[-1]
                manifest_path = project_dir / "snapshots" / latest_chk / "manifest.json"
                if manifest_path.is_file():
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    manifest["verification_digest"] = verification_digest
                    manifest["verified_at_utc"] = now
                    manifest["verification_sandbox"] = sandbox
                    _atomic_write_json(manifest_path, manifest)
                    payload["attached_checkpoint_id"] = latest_chk
            metadata["last_verification_digest"] = verification_digest
            metadata["updated_at_utc"] = now
            _atomic_write_json(meta_path, metadata)

        with self._registry_transaction() as registry:
            if pid in registry["projects"]:
                registry["projects"][pid]["last_inspection_passed"] = payload["passed"]
                registry["projects"][pid]["updated_at_utc"] = now

        return payload

    def export_project(self, project_id: str, destination: str | Path) -> dict[str, Any]:
        """Export a clean standalone copy of a RepoBox workspace without overwriting data."""
        ws = self.workspace_path(project_id)
        ws_root = ws.resolve()
        box_root = self.root.resolve()
        dest = Path(destination).expanduser().resolve()
        if dest == ws_root or dest.is_relative_to(ws_root):
            raise ValueError(f"Export destination must not be inside workspace: {dest}")
        if dest == box_root or dest.is_relative_to(box_root):
            raise ValueError(f"Export destination must not be inside RepoBox root: {dest}")
        if dest.exists() and any(dest.iterdir()):
            raise FileExistsError(f"Export destination exists and is not empty: {dest}")
        copied = _safe_copy_tree(ws, dest, skip_dirs=SKIP_DIRS - {".git"})
        return {
            "project_id": project_id,
            "exported_to": str(dest),
            "files_exported": copied,
            "exported_at_utc": _utc_now(),
        }
