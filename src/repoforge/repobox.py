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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repoforge.action_runner import ActionRunner
from repoforge.blacksmith import SKIP_DIRS, Blacksmith
from repoforge.dictionary import CodebaseIndexer
from repoforge.plan_digest import (
    build_checkpoint_manifest,
    compute_file_sha256,
    compute_plan_digest,
    verify_plan_approval,
)
from repoforge.scaffolder import VALID_TEMPLATES, scaffold_repository
from repoforge.target_workspace import create_repair_branch
from repoforge.testing import TestForge
from repoforge.validator import Validator

REPOBOX_SCHEMA_VERSION = "1.0"
_PROJECT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_IMPORT_SKIP_DIRS = SKIP_DIRS - {".git"}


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


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _git_head_sha(repo_dir: Path) -> str:
    if not (repo_dir / ".git").exists():
        return "no-git"
    res = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else "no-git"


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

    def _load_registry(self) -> dict[str, Any]:
        if not self.registry_path.exists():
            return {"schema_version": REPOBOX_SCHEMA_VERSION, "projects": {}}
        payload = json.loads(self.registry_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("projects"), dict):
            raise ValueError(f"Corrupted RepoBox registry: {self.registry_path}")
        return payload

    def _save_registry(self, registry: dict[str, Any]) -> None:
        registry["schema_version"] = REPOBOX_SCHEMA_VERSION
        _atomic_write_json(self.registry_path, registry)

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
        pid = validate_project_id(project_id or src.name)
        project_dir = self._project_dir(pid)
        if project_dir.exists():
            raise FileExistsError(f"Project {pid!r} already exists in RepoBox")

        ws = project_dir / "workspace"
        try:
            copied_files = _safe_copy_tree(src, ws, skip_dirs=_IMPORT_SKIP_DIRS)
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
            "created_at_utc": now,
            "updated_at_utc": now,
            "checkpoints": [],
            "isolation_note": (
                "Filesystem workspace copy only; target test execution remains "
                "blocked until a verified OS container sandbox is configured."
            ),
        }
        _atomic_write_json(project_dir / "metadata.json", metadata)

        registry = self._load_registry()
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
        self._save_registry(registry)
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

        registry = self._load_registry()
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
        self._save_registry(registry)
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

        registry = self._load_registry()
        if project_id in registry["projects"]:
            registry["projects"][project_id]["updated_at_utc"] = report["inspected_at_utc"]
            registry["projects"][project_id]["last_inspection_passed"] = bool(
                validation.get("passed")
            )
            self._save_registry(registry)
        return report

    def prepare_repair_branch(self, project_id: str, task: str) -> str:
        """Create and switch the isolated workspace onto a repoforge/repair/<task> branch."""
        ws = self.workspace_path(project_id)
        current = subprocess.run(
            ["git", "branch", "--show-current"],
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
    ) -> dict[str, Any]:
        """Build a reviewable diff and cryptographic SHA-256 plan digest without mutating files."""
        ws = self.workspace_path(project_id)
        base_sha = _git_head_sha(ws)
        before_hashes: dict[str, str | None] = {}
        diffs: dict[str, str] = {}

        for action in actions:
            rel = str(action["file"]).replace("\\", "/")
            target = (ws / rel).resolve()
            try:
                target.relative_to(ws.resolve())
            except ValueError as exc:
                raise ValueError(f"Action path escapes workspace: {rel}") from exc
            before_hashes[rel] = compute_file_sha256(target)
            old_text = (
                target.read_text(encoding="utf-8", errors="replace") if target.exists() else ""
            )
            new_text = str(action.get("content", ""))
            diffs[rel] = "".join(
                difflib.unified_diff(
                    old_text.splitlines(keepends=True),
                    new_text.splitlines(keepends=True),
                    fromfile=f"a/{rel}",
                    tofile=f"b/{rel}",
                )
            )

        digest = compute_plan_digest(
            base_git_sha=base_sha,
            actions=actions,
            before_hashes=before_hashes,
        )
        return {
            "schema_version": REPOBOX_SCHEMA_VERSION,
            "project_id": project_id,
            "base_git_sha": base_sha,
            "plan_digest": digest,
            "actions": actions,
            "before_hashes": before_hashes,
            "diffs": diffs,
        }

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

        approved_paths = {str(a["file"]).replace("\\", "/") for a in actions}
        runner = ActionRunner(ws)
        apply_result = runner.run(actions, dry_run=False, approved_paths=approved_paths)
        if apply_result.get("status") != "completed":
            return {"status": "failed", "apply_result": apply_result}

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

        metadata = json.loads((project_dir / "metadata.json").read_text(encoding="utf-8"))
        existing_chks = list(metadata.get("checkpoints", []))
        chk_id = f"chk-{len(existing_chks):03d}-{check.computed_digest[:8]}"
        chk_dir = project_dir / "snapshots" / chk_id
        _atomic_write_json(chk_dir / "manifest.json", manifest)
        diff_bundle = "\n".join(proposal.get("diffs", {}).values())
        (chk_dir / "diff.patch").write_text(diff_bundle, encoding="utf-8")

        now = _utc_now()
        existing_chks.append(chk_id)
        metadata["checkpoints"] = existing_chks
        metadata["updated_at_utc"] = now
        _atomic_write_json(project_dir / "metadata.json", metadata)

        registry = self._load_registry()
        if project_id in registry["projects"]:
            registry["projects"][project_id]["checkpoint_count"] = len(existing_chks)
            registry["projects"][project_id]["updated_at_utc"] = now
            registry["projects"][project_id]["last_inspection_passed"] = bool(
                validation.get("passed")
            )
            self._save_registry(registry)

        return {
            "status": "completed",
            "checkpoint_id": chk_id,
            "manifest": manifest,
            "static_validation": validation,
        }

    def export_project(self, project_id: str, destination: str | Path) -> dict[str, Any]:
        """Export a clean standalone copy of a RepoBox workspace without overwriting data."""
        ws = self.workspace_path(project_id)
        dest = Path(destination).expanduser().resolve()
        if dest.exists() and any(dest.iterdir()):
            raise FileExistsError(f"Export destination exists and is not empty: {dest}")
        copied = _safe_copy_tree(ws, dest, skip_dirs=SKIP_DIRS - {".git"})
        return {
            "project_id": project_id,
            "exported_to": str(dest),
            "files_exported": copied,
            "exported_at_utc": _utc_now(),
        }
