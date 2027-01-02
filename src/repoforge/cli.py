"""Stable, credential-free command-line entry point."""

import json
import os
import re
from pathlib import Path

import typer

from repoforge import __version__
from repoforge.validator import Validator

_REMOTE_URL_PREFIXES = ("http://", "https://", "git@", "ssh://", "git://")
_SHORTHAND_REPO_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*(?:\.git)?$"
)
_BOX_DIR_HELP = (
    "Optional RepoBox root directory for box:<project_id> targets "
    "(defaults to REPOFORGE_BOX_DIR or ~/.repoforge/repobox)."
)


def _suggested_repo_name_and_id(raw_ref: str) -> tuple[str, str]:
    """Derive a local clone folder name and safe RepoBox project ID from a remote reference."""
    cleaned = raw_ref.strip().rstrip("/")
    tail = cleaned.rsplit("/", 1)[-1].rsplit(":", 1)[-1]
    if tail.endswith(".git"):
        tail = tail[:-4]
    repo_name = tail or "my-repo"
    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "-", repo_name).strip("._-")
    if not safe_id or not safe_id[0].isalnum():
        safe_id = "my-repo"
    return repo_name, safe_id[:64]


def _resolve_target_repo(
    raw_path: str,
    *,
    box_dir: Path | None = None,
    allow_box_ref: bool = True,
) -> Path:
    """Resolve a local repository directory or a 'box:<project_id>' RepoBox workspace."""
    from repoforge.repobox import RepoBox

    raw = raw_path.strip()
    if not raw:
        typer.echo(
            "Target repository path cannot be empty. Pass a local directory or box:<project_id>.",
            err=True,
        )
        raise typer.Exit(code=2)

    if raw.startswith("box:"):
        project_id = raw[4:].strip()
        if not allow_box_ref:
            hint_id = project_id or "<project_id>"
            typer.echo(
                f"Target '{raw}' is already a RepoBox reference.\n"
                "Pass a local directory path to 'repoforge box import', or run commands "
                f"directly on '{raw}' (for example: repoforge box inspect {hint_id}).",
                err=True,
            )
            raise typer.Exit(code=2)
        if not project_id:
            typer.echo(
                "Invalid RepoBox target 'box:'. Pass 'box:<project_id>' "
                "(run 'repoforge box list' to see imported projects).",
                err=True,
            )
            raise typer.Exit(code=2)
        try:
            return RepoBox(box_dir).workspace_path(project_id)
        except (ValueError, FileNotFoundError, OSError) as exc:
            typer.echo(
                f"Could not resolve RepoBox target '{raw}': {exc}\n"
                "Run 'repoforge box list' to see available projects, or import a local clone:\n"
                "  repoforge box import /path/to/repo --id my-repo",
                err=True,
            )
            raise typer.Exit(code=2) from exc

    candidate = Path(raw).expanduser()
    if candidate.exists():
        if not candidate.is_dir():
            typer.echo(f"Target path must be a directory, not a file: {candidate}", err=True)
            raise typer.Exit(code=2)
        if not os.access(candidate, os.R_OK):
            typer.echo(f"Target directory is not readable: {candidate}", err=True)
            raise typer.Exit(code=2)
        return candidate

    lowered = raw.lower()
    is_url = lowered.startswith(_REMOTE_URL_PREFIXES)
    is_shorthand = not is_url and bool(_SHORTHAND_REPO_RE.fullmatch(raw))
    if is_url or is_shorthand:
        repo_name, safe_id = _suggested_repo_name_and_id(raw)
        if is_url:
            clone_url = raw.rstrip("/")
            header = f"Target '{raw}' looks like a remote repository URL, not a local directory."
        else:
            slug = raw[:-4] if raw.endswith(".git") else raw
            clone_url = f"https://github.com/{slug}.git"
            header = (
                f"Target '{raw}' does not exist locally "
                "(looks like a remote 'owner/repo' shorthand)."
            )
        typer.echo(
            f"{header}\n"
            "RepoForge operates on local clones rather than fetching remote URLs automatically.\n"
            "Next steps:\n"
            f"  git clone {clone_url} ./{repo_name}\n"
            f"  repoforge box import ./{repo_name} --id {safe_id}\n"
            f"  # then target it as box:{safe_id}, or pass ./{repo_name} directly",
            err=True,
        )
        raise typer.Exit(code=2)

    try:
        known_ids = {item["project_id"] for item in RepoBox(box_dir).list_projects()}
    except (ValueError, OSError):
        known_ids = set()
    if raw in known_ids:
        typer.echo(
            f"Local directory not found: {raw}\n"
            f"Found RepoBox project '{raw}'. Target it with:\n"
            f"  box:{raw}\n"
            f"Or inspect it directly with:\n"
            f"  repoforge box inspect {raw}",
            err=True,
        )
        raise typer.Exit(code=2)

    typer.echo(
        f"Target repository directory does not exist: {raw}\n"
        "Pass an existing local repository path (for example: ./my-repo or /path/to/repo),\n"
        "target a managed RepoBox project as box:<project_id> (run 'repoforge box list'),\n"
        "or import a local clone into RepoBox first:\n"
        "  repoforge box import /path/to/repo --id my-repo",
        err=True,
    )
    raise typer.Exit(code=2)


app = typer.Typer(
    name="repoforge",
    help=(
        "Inspect, index, and validate local software repositories. "
        "Target either a local directory path (e.g. ./my-repo) or a managed RepoBox project "
        "(box:<project_id>, stored under REPOFORGE_BOX_DIR or ~/.repoforge/repobox)."
    ),
    no_args_is_help=True,
    add_completion=False,
)

credential_app = typer.Typer(
    name="credentials",
    help="Manage provider API keys in the operating-system credential store.",
    no_args_is_help=True,
)
app.add_typer(credential_app, name="credentials")

box_app = typer.Typer(
    name="box",
    help=(
        "RepoBox: import, create, list, inspect, plan, diff, apply, rollback, "
        "and export isolated managed repositories (stored under REPOFORGE_BOX_DIR, "
        "default ~/.repoforge/repobox; use box:<project_id> with top-level commands)."
    ),
    no_args_is_help=True,
)
app.add_typer(box_app, name="box")


@box_app.command("import")
def box_import(
    source_path: str = typer.Argument(
        ...,
        help=(
            "Existing local repository directory to copy into an isolated RepoBox workspace "
            "(clone remote URLs with 'git clone' first)."
        ),
    ),
    project_id: str | None = typer.Option(
        None,
        "--id",
        help="Optional safe RepoBox project ID (required if folder name has spaces or symbols).",
    ),
    box_dir: Path | None = typer.Option(None, "--box-dir", help=_BOX_DIR_HELP),
) -> None:
    """Import an existing local repository into RepoBox without mutating the original."""
    from repoforge.repobox import RepoBox

    resolved_source = _resolve_target_repo(source_path, box_dir=box_dir, allow_box_ref=False)
    try:
        result = RepoBox(box_dir).import_repo(resolved_source, project_id=project_id)
    except (ValueError, FileExistsError, PermissionError, OSError) as exc:
        typer.echo(f"RepoBox import failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))


@box_app.command("list")
def box_list(
    box_dir: Path | None = typer.Option(None, "--box-dir", help=_BOX_DIR_HELP),
) -> None:
    """List all repositories stored in RepoBox."""
    from repoforge.repobox import RepoBox

    try:
        box = RepoBox(box_dir)
        projects = box.list_projects()
    except (ValueError, OSError) as exc:
        typer.echo(f"RepoBox list failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    payload: dict[str, object] = {
        "box_dir": str(box.root),
        "projects": projects,
        "count": len(projects),
    }
    if not projects:
        payload["hint"] = (
            "Import a local repository with: repoforge box import /path/to/repo --id my-repo"
        )
    typer.echo(json.dumps(payload, indent=2))


@box_app.command("inspect")
def box_inspect(
    project_id: str = typer.Argument(..., help="Managed RepoBox project ID."),
    box_dir: Path | None = typer.Option(None, "--box-dir", help="Optional RepoBox root directory."),
) -> None:
    """Run Blacksmith, CodebaseIndexer, static Validator, and TestForge discovery on a project."""
    from repoforge.repobox import RepoBox

    try:
        report = RepoBox(box_dir).inspect_project(project_id)
    except (ValueError, FileNotFoundError, OSError) as exc:
        typer.echo(f"RepoBox inspect failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(report, indent=2))


@box_app.command("create")
def box_create(
    project_name: str = typer.Argument(..., help="New repository name."),
    template: str = typer.Option(
        "python-lib",
        "--template",
        "-t",
        help="Starter template: python-lib, fastapi-api, or cli-tool.",
    ),
    description: str = typer.Option("", "--description", "-d", help="Short repository summary."),
    project_id: str | None = typer.Option(None, "--id", help="Optional RepoBox project ID."),
    box_dir: Path | None = typer.Option(None, "--box-dir", help="Optional RepoBox root directory."),
) -> None:
    """Create and validate a new repository directly inside RepoBox."""
    from repoforge.repobox import RepoBox

    try:
        result = RepoBox(box_dir).create_project(
            project_name,
            template=template,
            description=description,
            project_id=project_id,
        )
    except (ValueError, FileExistsError, OSError) as exc:
        typer.echo(f"RepoBox create failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))


@box_app.command("export")
def box_export(
    project_id: str = typer.Argument(..., help="Managed RepoBox project ID."),
    to: Path = typer.Option(..., "--to", help="Empty or non-existent target export directory."),
    box_dir: Path | None = typer.Option(None, "--box-dir", help="Optional RepoBox root directory."),
) -> None:
    """Export a clean standalone copy of a RepoBox project without overwriting existing files."""
    from repoforge.repobox import RepoBox

    try:
        result = RepoBox(box_dir).export_project(project_id, to)
    except (ValueError, FileNotFoundError, FileExistsError, PermissionError, OSError) as exc:
        typer.echo(f"RepoBox export failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))


@box_app.command("plan")
def box_plan(
    project_id: str = typer.Argument(..., help="Managed RepoBox project ID."),
    actions_file: Path | None = typer.Option(
        None,
        "--actions-file",
        exists=True,
        dir_okay=False,
        readable=True,
        help="JSON file containing a list of action objects or {'actions': [...]}.",
    ),
    file: str | None = typer.Option(
        None,
        "--file",
        help="Single repository-relative file path to create or modify.",
    ),
    content: str | None = typer.Option(
        None,
        "--content",
        help="New file content for --file.",
    ),
    action_type: str | None = typer.Option(
        None,
        "--type",
        help="Explicit action type ('modify' or 'create') for --file; auto-detected if omitted.",
    ),
    repair_task: str | None = typer.Option(
        None,
        "--repair-task",
        help="Switch workspace to repoforge/repair/<task> before hashing the plan (RF-03).",
    ),
    box_dir: Path | None = typer.Option(None, "--box-dir", help="Optional RepoBox root directory."),
) -> None:
    """Create a reviewable modification plan with a SHA-256 digest without editing files."""
    from repoforge.repobox import RepoBox

    try:
        box = RepoBox(box_dir)
        if actions_file is not None and (file is not None or content is not None):
            raise ValueError("Specify either --actions-file or --file/--content, not both")
        if actions_file is not None:
            raw_payload = json.loads(actions_file.read_text(encoding="utf-8"))
            if isinstance(raw_payload, dict) and isinstance(raw_payload.get("actions"), list):
                actions = raw_payload["actions"]
            elif isinstance(raw_payload, list):
                actions = raw_payload
            else:
                raise ValueError("--actions-file must contain a JSON array or {'actions': [...]}")
        elif file is not None:
            if content is None:
                raise ValueError("--file requires --content")
            ws = box.workspace_path(project_id)
            detected_type = action_type or ("modify" if (ws / file).exists() else "create")
            actions = [{"type": detected_type, "file": file, "content": content}]
        else:
            raise ValueError("Provide either --actions-file or --file with --content")

        proposal = box.propose_modifications(
            project_id,
            actions,
            repair_task=repair_task,
            persist=True,
        )
    except (
        ValueError,
        FileNotFoundError,
        PermissionError,
        RuntimeError,
        OSError,
        json.JSONDecodeError,
    ) as exc:
        typer.echo(f"RepoBox plan failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(proposal, indent=2))


@box_app.command("diff")
def box_diff(
    project_id: str = typer.Argument(..., help="Managed RepoBox project ID."),
    digest: str | None = typer.Option(
        None,
        "--digest",
        help="Specific 64-char SHA-256 plan digest (defaults to latest saved proposal).",
    ),
    checkpoint: str | None = typer.Option(
        None,
        "--checkpoint",
        help="Show the recorded diff patch for a specific checkpoint ID instead of a proposal.",
    ),
    raw: bool = typer.Option(
        False,
        "--raw",
        help="Output plain unified diff text instead of JSON.",
    ),
    box_dir: Path | None = typer.Option(None, "--box-dir", help="Optional RepoBox root directory."),
) -> None:
    """Inspect the unified diff of a planned modification or recorded checkpoint."""
    from repoforge.repobox import RepoBox

    try:
        result = RepoBox(box_dir).get_diff(
            project_id,
            digest=digest,
            checkpoint_id=checkpoint,
        )
    except (ValueError, FileNotFoundError, OSError) as exc:
        typer.echo(f"RepoBox diff failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    if raw:
        typer.echo(result["unified_diff"], nl=False)
    else:
        typer.echo(json.dumps(result, indent=2))


@box_app.command("apply")
def box_apply(
    project_id: str = typer.Argument(..., help="Managed RepoBox project ID."),
    digest: str = typer.Option(
        ...,
        "--digest",
        help="Approved 64-character SHA-256 plan digest required to authorize writes.",
    ),
    proposal_digest: str | None = typer.Option(
        None,
        "--proposal",
        help="Optional saved proposal digest to load (defaults to latest saved proposal).",
    ),
    box_dir: Path | None = typer.Option(None, "--box-dir", help="Optional RepoBox root directory."),
) -> None:
    """Apply a planned modification only after verifying digest, HEAD, hashes, and RF-03 branch."""
    from repoforge.repobox import RepoBox

    try:
        result = RepoBox(box_dir).apply_saved_proposal(
            project_id,
            approved_digest=digest,
            proposal_digest=proposal_digest,
        )
    except (ValueError, FileNotFoundError, PermissionError, OSError) as exc:
        typer.echo(f"RepoBox apply failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))
    if result.get("status") != "completed":
        raise typer.Exit(code=2)


@box_app.command("rollback")
def box_rollback(
    project_id: str = typer.Argument(..., help="Managed RepoBox project ID."),
    checkpoint: str = typer.Option(
        ...,
        "--checkpoint",
        help="Checkpoint ID to restore exact before-state from.",
    ),
    box_dir: Path | None = typer.Option(None, "--box-dir", help="Optional RepoBox root directory."),
) -> None:
    """Restore a workspace's exact pre-modification files from a verified checkpoint snapshot."""
    from repoforge.repobox import RepoBox

    try:
        result = RepoBox(box_dir).rollback_checkpoint(project_id, checkpoint)
    except (ValueError, FileNotFoundError, PermissionError, OSError) as exc:
        typer.echo(f"RepoBox rollback failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))
    if result.get("status") != "completed":
        raise typer.Exit(code=2)


@box_app.command("graph")
def box_graph(
    project_id: str = typer.Argument(..., help="Managed RepoBox project ID."),
    impact: str | None = typer.Option(
        None,
        "--impact",
        help="Optional repository-relative file path to rank impacted modules and tests.",
    ),
    box_dir: Path | None = typer.Option(None, "--box-dir", help="Optional RepoBox root directory."),
) -> None:
    """Build or refresh a project's multi-language knowledge graph and optional impact report."""
    from repoforge.repobox import RepoBox

    try:
        result = RepoBox(box_dir).build_graph(project_id, impact_file=impact)
    except (ValueError, FileNotFoundError, OSError) as exc:
        typer.echo(f"RepoBox graph failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))


@box_app.command("verify")
def box_verify(
    project_id: str = typer.Argument(..., help="Managed RepoBox project ID."),
    sandbox: str = typer.Option(
        "none",
        "--sandbox",
        help="Isolation backend: 'none' (static + discovery), 'docker', or 'gvisor' (runsc).",
    ),
    sandbox_image: str = typer.Option(
        "python:3.12-slim",
        "--sandbox-image",
        help="Container image used when --sandbox docker or gvisor is enabled.",
    ),
    timeout: int = typer.Option(120, "--timeout", min=1, max=1800),
    box_dir: Path | None = typer.Option(None, "--box-dir", help="Optional RepoBox root directory."),
) -> None:
    """Validate a RepoBox project and attach a SHA-256 verification digest to its checkpoint."""
    from repoforge.repobox import RepoBox

    try:
        result = RepoBox(box_dir).verify_project(
            project_id,
            sandbox=sandbox,
            sandbox_image=sandbox_image,
            timeout=timeout,
        )
    except (ValueError, FileNotFoundError, OSError) as exc:
        typer.echo(f"RepoBox verify failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))
    if not result.get("passed"):
        raise typer.Exit(code=2)


@credential_app.command("set")
def credentials_set(
    provider: str = typer.Argument(..., help="Provider name, e.g. sarvam."),
) -> None:
    """Save a provider token to the secure OS keyring without exposing it in shell history."""
    from repoforge.credentials import CredentialStore
    from repoforge.providers.factory import PROVIDER_DEFINITIONS

    _load_environment()
    try:
        name = provider.strip().lower()
        if name not in PROVIDER_DEFINITIONS:
            raise ValueError(
                "OS-keyring credentials are supported only for built-in providers; "
                "custom providers must use their dedicated environment variable."
            )
        token = typer.prompt("API token (input hidden)", hide_input=True, confirmation_prompt=True)
        CredentialStore().set(name, token)
    except (ValueError, RuntimeError) as exc:
        typer.echo(f"Credential error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Credential saved securely for provider '{name}'.")


@credential_app.command("remove")
def credentials_remove(
    provider: str = typer.Argument(..., help="Provider name whose saved token should be removed."),
) -> None:
    """Remove a provider token from the secure OS keyring."""
    from repoforge.credentials import CredentialStore

    try:
        name = provider.strip().lower()
        if not typer.confirm(f"Remove the saved credential for '{name}'?", default=False):
            raise typer.Abort()
        removed = CredentialStore().delete(name)
    except (ValueError, RuntimeError) as exc:
        typer.echo(f"Credential error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    message = (
        f"Credential removed for '{name}'."
        if removed
        else f"No saved credential found for '{name}'."
    )
    typer.echo(message)


@credential_app.command("list")
def credentials_list() -> None:
    """List provider credential readiness without displaying secrets."""
    _load_environment()
    from repoforge.providers.factory import ProviderFactory

    typer.echo("Provider credential status (secret values are never displayed)")
    for item in ProviderFactory().list_status():
        if item["kind"] == "local":
            state = "local endpoint"
        elif item.get("environment_configured"):
            state = "environment"
        elif item.get("keyring_configured"):
            state = "OS keyring"
        else:
            state = "not configured"
        typer.echo(f"  {item['name']}: {state}")


@app.command()
def version() -> None:
    """Print the installed RepoForge version."""
    typer.echo(f"RepoForge {__version__}")


@app.command("create")
def create_command(
    project_name: str = typer.Argument(..., help="New repository name (e.g. my-service)."),
    output_dir: Path = typer.Option(
        Path("."),
        "--output",
        "-o",
        help="Parent directory where the new repository folder will be created.",
    ),
    template: str = typer.Option(
        "python-lib",
        "--template",
        "-t",
        help="Starter template: python-lib, fastapi-api, or cli-tool.",
    ),
    description: str = typer.Option("", "--description", "-d", help="Short repository summary."),
) -> None:
    """Scaffold a clean, tested, CI-ready repository from a verified template."""
    from repoforge.scaffolder import scaffold_repository

    try:
        result = scaffold_repository(
            project_name,
            output_dir,
            template=template,
            description=description,
        )
    except (ValueError, FileExistsError, OSError) as exc:
        typer.echo(f"Create failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    typer.echo(json.dumps(result, indent=2))


@app.command("index")
def index_command(
    repo_path: str = typer.Argument(
        ...,
        help="Local repository directory or RepoBox target (box:<project_id>) to index.",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="JSON destination; defaults to <repository>/repo_dictionary.json.",
    ),
    max_files: int = typer.Option(10_000, "--max-files", min=1, max=100_000),
    max_file_bytes: int = typer.Option(1_000_000, "--max-file-bytes", min=1),
    box_dir: Path | None = typer.Option(None, "--box-dir", help=_BOX_DIR_HELP),
) -> None:
    """Build a JSON dictionary of files, symbols, and imports for a local path or box:<id>."""
    from repoforge.dictionary import CodebaseIndexer

    resolved_repo = _resolve_target_repo(repo_path, box_dir=box_dir)
    try:
        indexer = CodebaseIndexer(
            resolved_repo,
            max_files=max_files,
            max_file_bytes=max_file_bytes,
        )
        index = indexer.build()
        destination = output or (resolved_repo / "repo_dictionary.json")
        written = indexer.write_json(index, destination)
    except (OSError, ValueError) as exc:
        typer.echo(f"Index failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    summary = index["summary"]
    typer.echo(
        f"Indexed {summary['indexed_files']} files, {summary['symbols']} symbols, "
        f"{summary['dependency_edges']} local dependency edges."
    )
    if summary["skipped_files"]:
        typer.echo(f"Skipped {summary['skipped_files']} files (limits or unsupported content).")
    if summary["parse_errors"]:
        typer.echo(f"Source parse errors: {summary['parse_errors']}.")
    typer.echo(f"Dictionary written: {written}")


@app.command()
def validate(
    repo_path: str = typer.Argument(
        ".",
        help="Local repository directory or RepoBox target (box:<project_id>). Defaults to '.'.",
    ),
    run_tests: bool = typer.Option(
        False,
        "--run-tests",
        help=(
            "Request target pytest execution (requires --sandbox docker|gvisor; host fails closed)."
        ),
    ),
    sandbox: str = typer.Option(
        "none",
        "--sandbox",
        help="Isolation backend for --run-tests: 'none' (fail closed), 'docker', or 'gvisor'.",
    ),
    sandbox_image: str = typer.Option(
        "python:3.12-slim",
        "--sandbox-image",
        help="Container image used when --sandbox docker or gvisor is enabled.",
    ),
    test_timeout: int = typer.Option(
        120,
        "--test-timeout",
        min=1,
        max=1800,
        help="Maximum seconds to wait when --run-tests is enabled.",
    ),
    box_dir: Path | None = typer.Option(None, "--box-dir", help=_BOX_DIR_HELP),
) -> None:
    """Validate a local repo or box:<project_id>; tests require --run-tests --sandbox docker."""
    import asyncio

    resolved_repo = _resolve_target_repo(repo_path, box_dir=box_dir)
    try:
        if sandbox != "none":
            result = asyncio.run(
                Validator(str(resolved_repo)).validate(
                    run_tests=run_tests,
                    test_timeout=test_timeout,
                    sandbox=sandbox,
                    sandbox_image=sandbox_image,
                )
            )
        else:
            result = asyncio.run(
                Validator(str(resolved_repo)).validate(
                    run_tests=run_tests,
                    test_timeout=test_timeout,
                )
            )
    except ValueError as exc:
        typer.echo(f"Validation error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    if result.get("test_run", {}).get("status") == "blocked_unisolated":
        typer.echo(
            "Target test execution is blocked: no verified OS isolation backend.",
            err=True,
        )
        raise typer.Exit(code=2)

    if result.get("passed"):
        typer.echo("Static validation passed.")
        test_status = result.get("test_run", {}).get("status")
        if test_status == "passed":
            typer.echo("Target test suite passed.")
        elif test_status == "skipped":
            typer.echo(
                "Target tests were not executed. "
                "Use --run-tests --sandbox docker to run tests in an isolated container."
            )
        return

    typer.echo(f"Validation failed: {result.get('reason')}", err=True)
    for item in result.get("results", []):
        if not isinstance(item, dict) or item.get("passed") is True:
            continue
        if item.get("passed") is not False and not item.get("error") and not item.get("threats"):
            continue
        location = item.get("file", "unknown")
        threats = item.get("threats", [])
        if isinstance(threats, list) and threats:
            for threat in threats:
                typer.echo(f"  {location}: {threat}", err=True)
        else:
            detail = item.get("error", item.get("reason", "validation failed"))
            typer.echo(f"  {location}: {detail}", err=True)

    for item in result.get("invalid_paths", []):
        if isinstance(item, dict):
            location = item.get("file", item.get("path", "unknown"))
            detail = item.get("error", item.get("reason", "invalid path"))
            typer.echo(f"  {location}: {detail}", err=True)
    output = result.get("output")
    if isinstance(output, str) and output.strip():
        typer.echo("Test output:", err=True)
        typer.echo(output[-8000:], err=True)
    raise typer.Exit(code=1)


def _load_environment() -> None:
    """Load a local .env file without overriding variables from the shell."""
    try:
        from dotenv import dotenv_values
    except ImportError:
        return
    # Repository .env is untrusted. Load only the one non-secret setting the
    # provider factory needs; ignore proxy, TLS, credentials, and all other knobs.
    allowed_names = {"REPOFORGE_PROVIDER_CONFIG"}
    for name, value in dotenv_values(Path.cwd() / ".env", interpolate=False).items():
        if value is None or name not in allowed_names:
            continue
        os.environ.setdefault(name, value)


@app.command()
def providers() -> None:
    """Show provider configuration without displaying API keys."""
    from repoforge.providers.factory import ProviderFactory

    _load_environment()
    typer.echo("RepoForge model providers")
    for item in ProviderFactory().list_status():
        if item["kind"] == "local":
            state = "local endpoint (connectivity not checked)"
        else:
            state = "configured" if item["configured"] else f"missing {item['credential_variable']}"
        typer.echo(f"  {item['name']}: {state}")


@app.command()
def generate(
    prompt: str = typer.Argument(..., help="Prompt to send to the selected model."),
    provider: str | None = typer.Option(
        None, "--provider", "-p", help="Primary provider name; selection is explicit."
    ),
    model: str | None = typer.Option(
        None, "--model", help="Override the primary provider's default model."
    ),
    standby: list[str] = typer.Option(
        [],
        "--standby",
        help="Explicit standby provider; repeat the option to declare an ordered route.",
    ),
    route_config: Path | None = typer.Option(
        None,
        "--route-config",
        exists=True,
        dir_okay=False,
        readable=True,
        help="Load the explicit provider route from a JSON config file.",
    ),
    allow_rate_limit_fallback: bool = typer.Option(
        False,
        "--allow-rate-limit-fallback",
        help="Permit standby after quota/rate-limit failures; may incur additional charges.",
    ),
    timeout: float = typer.Option(45.0, "--timeout", min=1.0, max=180.0),
    max_tokens: int | None = typer.Option(None, "--max-tokens", min=1, max=32768),
) -> None:
    """Generate with one explicit provider or a declared primary/standby route."""
    from repoforge.orchestrator import AIOrchestrator
    from repoforge.providers.errors import ProviderError

    _load_environment()

    def output_budget(provider_names: tuple[str, ...]) -> int:
        if max_tokens is not None:
            return max_tokens
        return 8192 if any(name.casefold() == "sarvam" for name in provider_names) else 2048

    try:
        if route_config is not None:
            if provider is not None or standby or allow_rate_limit_fallback:
                raise ValueError(
                    "Use either --route-config or explicit --provider/--standby options, not both"
                )
            from repoforge.providers.failover import StandbyProviderPool

            config = json.loads(route_config.read_text(encoding="utf-8"))
            primary = config.get("primary")
            if not isinstance(primary, dict) or not isinstance(primary.get("provider"), str):
                raise ValueError("route config requires primary.provider")
            standby_entries = config.get("standby", [])
            if not isinstance(standby_entries, list):
                raise ValueError("route config standby must be a JSON array")
            standby_names = []
            model_overrides = {}
            for entry in standby_entries:
                if not isinstance(entry, dict) or not isinstance(entry.get("provider"), str):
                    raise ValueError("each standby entry requires a provider name")
                if entry.get("enabled", True):
                    name = entry["provider"].strip().lower()
                    standby_names.append(name)
                    override = entry.get("model_override")
                    if override is not None:
                        if not isinstance(override, str) or not override.strip():
                            raise ValueError("standby model_override must be a non-empty string")
                        model_overrides[name] = override
            primary_name = primary["provider"].strip().lower()
            primary_model = primary.get("model_override")
            if primary_model is not None:
                if not isinstance(primary_model, str) or not primary_model.strip():
                    raise ValueError("primary model_override must be a non-empty string")
                model_overrides[primary_name] = primary_model
            policy = config.get("policy", {})
            if not isinstance(policy, dict):
                raise ValueError("route config policy must be a JSON object")
            rate_limit_fallback = policy.get("fallback_on_rate_limit", False)
            if not isinstance(rate_limit_fallback, bool):
                raise ValueError("fallback_on_rate_limit must be a boolean")
            token_budget = output_budget((primary_name, *standby_names))
            route = StandbyProviderPool.from_factory(
                primary_name=primary_name,
                standby_names=tuple(standby_names),
                model_overrides=model_overrides,
                timeout=timeout,
                allow_rate_limit_fallback=rate_limit_fallback,
            )
            result = route.generate_with_report(prompt, max_tokens=token_budget)
            response = result.text
            for attempt in result.attempts:
                typer.echo(
                    f"Route: {attempt.provider_name} / {attempt.model} — {attempt.status}"
                    + (f" ({attempt.error_type})" if attempt.error_type else ""),
                    err=True,
                )
        elif provider is not None:
            if standby:
                from repoforge.providers.failover import StandbyProviderPool

                token_budget = output_budget(
                    (provider.strip().lower(), *(name.strip().lower() for name in standby))
                )
                route = StandbyProviderPool.from_factory(
                    primary_name=provider.strip().lower(),
                    standby_names=tuple(name.strip().lower() for name in standby),
                    model_overrides={provider.strip().lower(): model} if model else {},
                    timeout=timeout,
                    allow_rate_limit_fallback=allow_rate_limit_fallback,
                )
                result = route.generate_with_report(prompt, max_tokens=token_budget)
                response = result.text
                for attempt in result.attempts:
                    typer.echo(
                        f"Route: {attempt.provider_name} / {attempt.model} — {attempt.status}"
                        + (f" ({attempt.error_type})" if attempt.error_type else ""),
                        err=True,
                    )
            else:
                if allow_rate_limit_fallback:
                    raise ValueError("--allow-rate-limit-fallback requires at least one --standby")
                token_budget = output_budget((provider.strip().lower(),))
                orchestrator = AIOrchestrator()
                orchestrator.register_real_provider(provider, model=model, timeout=timeout)
                response = orchestrator.generate(
                    prompt,
                    provider=provider.strip().lower(),
                    max_tokens=token_budget,
                )
        else:
            raise ValueError("Specify --provider or --route-config")
    except (ProviderError, ValueError, OSError, json.JSONDecodeError) as exc:
        typer.echo(f"Provider error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    typer.echo(response)


@app.command("blacksmith")
def blacksmith_command(
    repo_path: str = typer.Argument(
        ".",
        help="Local repository directory or RepoBox target (box:<project_id>). Defaults to '.'.",
    ),
    max_files: int = typer.Option(
        20_000,
        "--max-files",
        min=1,
        max=500_000,
        help="Maximum number of repository files to inspect (1–500,000).",
    ),
    apply_fixes: bool = typer.Option(
        False,
        "--apply",
        help="Apply safe create-if-absent repairs. The default is a dry run.",
    ),
    box_dir: Path | None = typer.Option(None, "--box-dir", help=_BOX_DIR_HELP),
) -> None:
    """Rank a local repository or box:<project_id> and report bounded repairs and upgrades."""
    from repoforge.blacksmith import Blacksmith

    resolved_repo = _resolve_target_repo(repo_path, box_dir=box_dir)
    try:
        result = Blacksmith(resolved_repo, max_files=max_files).run(apply_fixes=apply_fixes)
    except ValueError as exc:
        typer.echo(f"Blacksmith error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2, ensure_ascii=False))


@app.command("upgrade")
def upgrade_command(
    repo_path: str = typer.Argument(
        ".",
        help="Local repository directory or RepoBox target (box:<project_id>). Defaults to '.'.",
    ),
    profile: str = typer.Option(
        "all",
        "--profile",
        help="Upgrade path: all, foundation, security, quality, delivery, or maintainability.",
    ),
    select: str | None = typer.Option(
        None,
        "--select",
        help="Comma-separated option IDs to select from the generated upgrade catalogue.",
    ),
    box_dir: Path | None = typer.Option(None, "--box-dir", help=_BOX_DIR_HELP),
) -> None:
    """Rank available upgrades for a local repository or box:<project_id> (review-only plan)."""
    from repoforge.blacksmith import Blacksmith
    from repoforge.upgrades import UpgradePlanner

    resolved_repo = _resolve_target_repo(repo_path, box_dir=box_dir)
    try:
        snapshot = Blacksmith(resolved_repo).inspect()
        planner = UpgradePlanner()
        report = planner.build(snapshot)
        option_ids = (
            [item.strip() for item in select.split(",") if item.strip()] if select else None
        )
        result = planner.select(report, profile=profile, option_ids=option_ids)
    except ValueError as exc:
        typer.echo(f"UpgradeForge error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2, ensure_ascii=False))


@app.command("megazords")
def megazords_command(
    repo_paths: list[Path] = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        readable=True,
        help="Two or more local repositories to compare.",
    ),
    top_k: int = typer.Option(10, "--top", min=1, max=100),
) -> None:
    """Suggest complementary repository combinations without modifying them."""
    from repoforge.megazord import MegazordEngine

    try:
        result = MegazordEngine().suggest(repo_paths, top_k=top_k)
    except ValueError as exc:
        typer.echo(f"Megazord error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2, ensure_ascii=False))


@app.command("reponet")
def reponet_command(
    repo_paths: list[Path] = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        readable=True,
        help="Two or more local repositories to cluster by similarity.",
    ),
    min_similarity: float = typer.Option(
        0.55,
        "--min-similarity",
        min=0.05,
        max=1.0,
        help="Minimum pairwise similarity (0.05–1.0) required to group repos into a cluster.",
    ),
    markdown: bool = typer.Option(
        False,
        "--markdown",
        help="Print a human-readable Markdown report instead of JSON.",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        help="Optional file path to save the RepoNet report.",
    ),
) -> None:
    """RF-03.1: Cluster similar repos, verify licenses, and plan safe strengthening (dry-run)."""
    from repoforge.reponet import RepoNetEngine, render_reponet_markdown

    try:
        result = RepoNetEngine().analyze(repo_paths, min_similarity=min_similarity)
    except ValueError as exc:
        typer.echo(f"RepoNet error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    rendered = (
        render_reponet_markdown(result)
        if markdown
        else json.dumps(result, indent=2, ensure_ascii=False)
    )
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered + "\n", encoding="utf-8")
        typer.echo(f"RepoNet report written to {output}", err=True)
    typer.echo(rendered)


@app.command("repair-bench")
def repair_bench_command(
    model: str = typer.Option(
        "mock",
        "--model",
        help="Model spec: 'mock' or 'provider:model' (e.g. groq:openai/gpt-oss-120b).",
    ),
    sandbox: str = typer.Option(
        "docker",
        "--sandbox",
        help="Isolation backend: 'docker', 'gvisor' (runsc), or 'none' (fail-closed check).",
    ),
    sandbox_image: str = typer.Option(
        "python:3.12-slim",
        "--sandbox-image",
        help="Container image used when --sandbox docker or gvisor is enabled.",
    ),
    seed: int = typer.Option(42, "--seed", min=0, help="Deterministic seed for LLM & ledger."),
    max_attempts: int = typer.Option(
        3,
        "--max-attempts",
        min=1,
        max=10,
        help="Maximum autonomous repair attempts per defect in live LLM mode.",
    ),
    limit: int | None = typer.Option(
        None,
        "--limit",
        min=1,
        help="Optional limit on number of corpus cases to execute.",
    ),
    timeout: int = typer.Option(60, "--timeout", min=5, max=600),
    markdown: bool = typer.Option(
        False,
        "--markdown",
        help="Print a human-readable Markdown scorecard instead of JSON.",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        help="Optional file path to write the benchmark report.",
    ),
) -> None:
    """RF-09 / RF-06.1: Run autonomous LLM or mock Docker Fail->Pass repair & safety benchmark."""
    from repoforge.benchmarks.repair_bench import (
        render_repair_benchmark_markdown,
        run_repair_benchmark,
    )

    try:
        report = run_repair_benchmark(
            model=model,
            sandbox=sandbox,
            sandbox_image=sandbox_image,
            seed=seed,
            max_attempts=max_attempts,
            limit=limit,
            timeout=timeout,
        )
    except ValueError as exc:
        typer.echo(f"Repair benchmark error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    rendered = (
        render_repair_benchmark_markdown(report)
        if markdown
        else json.dumps(report, indent=2, ensure_ascii=False)
    )
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered + "\n", encoding="utf-8")
        typer.echo(f"Benchmark report written to {output}", err=True)
    typer.echo(rendered)


@app.command("repair")
def repair_command(
    repo_path: str = typer.Argument(
        ".",
        help="Target local repository directory or RepoBox project (box:<project_id>).",
    ),
    model: str = typer.Option(
        "groq:qwen/qwen3.8-27b",
        "--model",
        help="Primary model spec (`provider:model`, e.g. groq:qwen/qwen3.8-27b).",
    ),
    standby: list[str] | None = typer.Option(
        None,
        "--standby",
        help="Optional standby failover model(s) (`provider:model`), repeatable.",
    ),
    sandbox: str = typer.Option(
        "docker",
        "--sandbox",
        help="Isolation backend: 'docker', 'gvisor' (runsc), or 'none'.",
    ),
    sandbox_image: str = typer.Option(
        "python:3.12-slim",
        "--sandbox-image",
        help="Container image used when --sandbox docker or gvisor is enabled.",
    ),
    auto_deps: bool = typer.Option(
        False,
        "--auto-deps",
        help="Build/reuse a cached local Docker image with the repo's Python deps preinstalled.",
    ),
    ark_gate: bool = typer.Option(
        True,
        "--ark-gate/--no-ark-gate",
        help="Run inline ARK IronBox safety audit on proposed patches before Docker execution.",
    ),
    tier: str = typer.Option(
        "splinter",
        "--tier",
        help="RepoBand surgical tier: nail, splinter, fracture, or amputation.",
    ),
    seed: int = typer.Option(42, "--seed", min=0, help="Deterministic seed for LLM & ledger."),
    max_attempts: int = typer.Option(
        3,
        "--max-attempts",
        min=1,
        max=10,
        help="Maximum autonomous repair attempts on RepoHistory cache miss.",
    ),
    timeout: int = typer.Option(60, "--timeout", min=5, max=600),
    history_path: Path | None = typer.Option(
        None,
        "--history-path",
        help="Optional RepoHistory JSONL store path (defaults to .repoforge/repohistory.jsonl).",
    ),
    no_history: bool = typer.Option(
        False,
        "--no-history",
        help="Skip RepoHistory cache lookup before calling the LLM.",
    ),
    no_save_history: bool = typer.Option(
        False,
        "--no-save-history",
        help="Do not auto-save the verified repair into RepoHistory.",
    ),
    apply_patch: bool = typer.Option(
        False,
        "--apply",
        help="Write the sandbox-verified patch back to the target working tree.",
    ),
    create_branch: bool = typer.Option(
        False,
        "--create-branch",
        help="Commit the sandbox-verified patch on a new `repoforge/repair/fix-*` git branch.",
    ),
    open_pr: bool = typer.Option(
        False,
        "--open-pr",
        help=(
            "Push the `repoforge/repair/fix-*` branch and open a draft PR "
            "(requires --create-branch)."
        ),
    ),
    markdown: bool = typer.Option(
        False,
        "--markdown",
        help="Print a human-readable Markdown summary instead of JSON.",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        help="Optional file path to save the repair evidence report.",
    ),
    box_dir: Path | None = typer.Option(None, "--box-dir", help=_BOX_DIR_HELP),
) -> None:
    """RF-10: Repair any local repo (RepoHistory cache -> LLM + failover -> ARK gate -> Docker)."""
    from repoforge.repair_live import render_live_repair_markdown, repair_repository
    from repoforge.repohistory import DEFAULT_HISTORY_PATH

    _load_environment()
    resolved_repo = _resolve_target_repo(repo_path, box_dir=box_dir)
    try:
        report = repair_repository(
            resolved_repo,
            model=model,
            standby_models=standby or [],
            sandbox=sandbox,
            sandbox_image=sandbox_image,
            auto_deps=auto_deps,
            ark_gate=ark_gate,
            tier=tier,
            seed=seed,
            max_attempts=max_attempts,
            timeout=timeout,
            history_path=history_path or DEFAULT_HISTORY_PATH,
            use_history=not no_history,
            save_history=not no_save_history,
            apply_patch=apply_patch,
            create_branch=create_branch,
            open_pr=open_pr,
        )
    except ValueError as exc:
        typer.echo(f"Repair error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    rendered = (
        render_live_repair_markdown(report)
        if markdown
        else json.dumps(report, indent=2, ensure_ascii=False)
    )
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered + "\n", encoding="utf-8")
        typer.echo(f"Repair report written to {output}", err=True)
    typer.echo(rendered)


@app.command("repair-all")
def repair_all_command(
    repo_paths: list[Path] | None = typer.Argument(
        None,
        help="One or more local repository directories to check/repair.",
    ),
    scan_dir: Path | None = typer.Option(
        None,
        "--scan-dir",
        help="Optional parent directory whose immediate git repo subdirectories will be scanned.",
    ),
    model: str = typer.Option(
        "groq:qwen/qwen3.8-27b",
        "--model",
        help="Primary model spec (`provider:model`).",
    ),
    standby: list[str] | None = typer.Option(
        None,
        "--standby",
        help="Optional standby failover model(s) (`provider:model`), repeatable.",
    ),
    sandbox: str = typer.Option("docker", "--sandbox"),
    sandbox_image: str = typer.Option("python:3.12-slim", "--sandbox-image"),
    auto_deps: bool = typer.Option(False, "--auto-deps"),
    ark_gate: bool = typer.Option(True, "--ark-gate/--no-ark-gate"),
    tier: str = typer.Option("splinter", "--tier"),
    seed: int = typer.Option(42, "--seed", min=0),
    max_attempts: int = typer.Option(3, "--max-attempts", min=1, max=10),
    timeout: int = typer.Option(60, "--timeout", min=5, max=600),
    history_path: Path | None = typer.Option(None, "--history-path"),
    create_branch: bool = typer.Option(False, "--create-branch"),
    markdown: bool = typer.Option(False, "--markdown"),
    output: Path | None = typer.Option(None, "--output"),
) -> None:
    """RF-10: Batch check & repair a portfolio of repositories with one SHA-256 scorecard."""
    from repoforge.repair_live import render_portfolio_markdown, repair_portfolio
    from repoforge.repohistory import DEFAULT_HISTORY_PATH

    _load_environment()
    targets: list[Path] = list(repo_paths or [])
    if scan_dir is not None:
        root = scan_dir.expanduser().resolve()
        if not root.is_dir():
            typer.echo(f"Repair-all error: scan-dir not found: {root}", err=True)
            raise typer.Exit(code=2)
        for child in sorted(root.iterdir()):
            if child.is_dir() and (child / ".git").exists():
                targets.append(child)
    if not targets:
        typer.echo("Repair-all error: provide repository paths or --scan-dir.", err=True)
        raise typer.Exit(code=2)

    try:
        portfolio = repair_portfolio(
            targets,
            model=model,
            standby_models=standby or [],
            sandbox=sandbox,
            sandbox_image=sandbox_image,
            auto_deps=auto_deps,
            ark_gate=ark_gate,
            tier=tier,
            seed=seed,
            max_attempts=max_attempts,
            timeout=timeout,
            history_path=history_path or DEFAULT_HISTORY_PATH,
            create_branch=create_branch,
        )
    except ValueError as exc:
        typer.echo(f"Repair-all error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    rendered = (
        render_portfolio_markdown(portfolio)
        if markdown
        else json.dumps(portfolio, indent=2, ensure_ascii=False)
    )
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered + "\n", encoding="utf-8")
        typer.echo(f"Portfolio report written to {output}", err=True)
    typer.echo(rendered)


@app.command("test")
def test_command(
    repo_path: str = typer.Argument(
        ".",
        help="Local repository directory or RepoBox target (box:<project_id>). Defaults to '.'.",
    ),
    max_files: int = typer.Option(
        20_000,
        "--max-files",
        min=1,
        max=500_000,
        help="Maximum number of repository files to inspect (1–500,000).",
    ),
    execute: bool = typer.Option(
        False,
        "--execute",
        help="Execute planned tests (requires --sandbox docker|gvisor; host fails closed).",
    ),
    sandbox: str = typer.Option(
        "none",
        "--sandbox",
        help="Isolation backend for --execute: 'none' (fail closed), 'docker', or 'gvisor'.",
    ),
    sandbox_image: str = typer.Option(
        "python:3.12-slim",
        "--sandbox-image",
        help="Container image used when --sandbox docker or gvisor is enabled.",
    ),
    timeout: int = typer.Option(120, "--timeout", min=1, max=1800),
    box_dir: Path | None = typer.Option(None, "--box-dir", help=_BOX_DIR_HELP),
) -> None:
    """Discover tests for a local path or box:<project_id>; execution requires --sandbox docker."""
    from repoforge.testing import TestForge

    resolved_repo = _resolve_target_repo(repo_path, box_dir=box_dir)
    try:
        if sandbox != "none":
            result = TestForge(resolved_repo, max_files=max_files).run(
                execute=execute,
                timeout=timeout,
                sandbox=sandbox,
                sandbox_image=sandbox_image,
            )
        else:
            result = TestForge(resolved_repo, max_files=max_files).run(
                execute=execute,
                timeout=timeout,
            )
    except ValueError as exc:
        typer.echo(f"TestForge error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    typer.echo(json.dumps(result, indent=2, ensure_ascii=False))
    if execute and result["status"] in {"failed", "scan_incomplete", "blocked_unisolated"}:
        raise typer.Exit(code=1)


@app.command("model-lab")
def model_lab_command(
    target: list[str] = typer.Option(
        [],
        "--target",
        "-t",
        help="Explicit provider:model target; repeat to compare several models.",
    ),
    catalog: bool = typer.Option(
        False,
        "--catalog",
        help="Show suggested model targets and provider configuration status.",
    ),
    timeout: float = typer.Option(45.0, "--timeout", min=1.0, max=180.0),
    output: Path | None = typer.Option(
        None,
        "--output",
        help="Optional path for the JSON evaluation report.",
    ),
) -> None:
    """Compare selected model endpoints on the deterministic Model Lab smoke suite."""
    from repoforge.model_lab import ModelLab, ModelTarget, suggested_models

    _load_environment()
    if catalog:
        from repoforge.providers.factory import ProviderFactory

        typer.echo("Suggested model starting points")
        for item in suggested_models():
            typer.echo(f"  {item['role']}: {item['target']}")
            typer.echo(f"    {item['reason']} {item['cost_note']}")
        typer.echo("\nProvider configuration")
        for item in ProviderFactory().list_status():
            state = (
                "local endpoint (connectivity not checked)"
                if item["kind"] == "local"
                else "configured"
                if item["configured"]
                else f"missing {item['credential_variable']}"
            )
            typer.echo(f"  {item['name']}: {state}")
        return

    if not target:
        typer.echo("Select at least one model with --target provider:model.", err=True)
        raise typer.Exit(code=2)

    try:
        selected = [ModelTarget.parse(item) for item in target]
        report = ModelLab().run(selected, timeout=timeout)
        rendered = json.dumps(report, indent=2, ensure_ascii=False)
        if output is not None:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered + "\n", encoding="utf-8")
            typer.echo(f"Report written to {output}")
        typer.echo(rendered)
    except (ValueError, OSError) as exc:
        typer.echo(f"Model Lab error: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@app.command("forge")
def forge_command(
    repo_path: str = typer.Argument(
        ...,
        help=(
            "Local Git repository directory or RepoBox target (box:<project_id>) "
            "to inspect and improve."
        ),
    ),
    request: str = typer.Argument(..., help="Requested repository improvement."),
    provider: str | None = typer.Option(
        None, "--provider", help="Explicit model provider; omitted means read-only inspection."
    ),
    model: str | None = typer.Option(None, "--model", help="Optional model override."),
    apply: bool = typer.Option(
        False, "--apply", help="Apply proposed changes after exact path approvals."
    ),
    approve: list[str] = typer.Option(
        [], "--approve", help="Exact repository-relative path to approve; repeat as needed."
    ),
    run_tests: bool = typer.Option(
        False,
        "--run-tests",
        help=(
            "Run target tests after approved apply (host execution is disabled in forge; "
            "requires --sandbox docker or --sandbox gvisor)."
        ),
    ),
    sandbox: str = typer.Option(
        "none",
        "--sandbox",
        help="Isolation backend for --run-tests: 'none' (fail closed), 'docker', or 'gvisor'.",
    ),
    sandbox_image: str = typer.Option(
        "python:3.12-slim",
        "--sandbox-image",
        help="Container image used when --run-tests with --sandbox docker|gvisor is enabled.",
    ),
    timeout: int = typer.Option(120, "--timeout", min=1, max=1800),
    output: Path | None = typer.Option(None, "--output", help="Optional JSON report path."),
    memory_context_name: str | None = typer.Option(
        None,
        "--memory-context",
        help="Use this repository-specific memory context; otherwise use the active context.",
    ),
    box_dir: Path | None = typer.Option(None, "--box-dir", help=_BOX_DIR_HELP),
) -> None:
    """Run inspect → plan → propose → approve → validate on a local path or box:<project_id>."""
    from repoforge.forge import ForgeWorkflow

    _load_environment()
    resolved_repo = _resolve_target_repo(repo_path, box_dir=box_dir)
    try:
        report = ForgeWorkflow().run(
            resolved_repo,
            request,
            provider=provider,
            model=model,
            apply=apply,
            approved_paths=set(approve),
            run_tests=run_tests,
            sandbox=sandbox,
            sandbox_image=sandbox_image,
            timeout=timeout,
            memory_context_name=memory_context_name,
        )
        rendered = json.dumps(report, indent=2, ensure_ascii=False, default=str)
        if output is not None:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered + "\n", encoding="utf-8")
            typer.echo(f"Report written to {output}")
        typer.echo(rendered)
    except (ValueError, OSError, RuntimeError) as exc:
        typer.echo(f"Forge failed safely: {exc}", err=True)
        raise typer.Exit(code=2) from exc


memory_app = typer.Typer(
    name="memory",
    help="Manage isolated, local project memory contexts.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(memory_app, name="memory")


@memory_app.command("list")
def memory_list(
    repo_path: Path = typer.Argument(..., exists=True, file_okay=False, readable=True),
) -> None:
    """List memory contexts for exactly this repository path."""
    from repoforge.memory import MemoryContextStore

    try:
        result = MemoryContextStore().list_contexts(repo_path)
    except (OSError, ValueError) as exc:
        typer.echo(f"Memory error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2, ensure_ascii=False))


@memory_app.command("create")
def memory_create(
    repo_path: Path = typer.Argument(..., exists=True, file_okay=False, readable=True),
    name: str = typer.Argument(..., help="Context name, e.g. backend-audit or research."),
    activate: bool = typer.Option(True, "--activate/--no-activate"),
) -> None:
    """Create a separate project context and optionally make it active."""
    from repoforge.memory import MemoryContextStore

    try:
        result = MemoryContextStore().create(repo_path, name, switch=activate)
    except (FileExistsError, OSError, ValueError) as exc:
        typer.echo(f"Memory error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(
        json.dumps(
            {"repository": result["repository"], "context": name, "active": activate},
            indent=2,
        )
    )


@memory_app.command("switch")
def memory_switch(
    repo_path: Path = typer.Argument(..., exists=True, file_okay=False, readable=True),
    name: str = typer.Argument(..., help="Existing context to activate for this repository."),
) -> None:
    """Switch the active context for one repository without affecting any other project."""
    from repoforge.memory import MemoryContextStore

    try:
        result = MemoryContextStore().switch(repo_path, name)
    except (OSError, ValueError) as exc:
        typer.echo(f"Memory error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2))


@memory_app.command("note")
def memory_note(
    repo_path: Path = typer.Argument(..., exists=True, file_okay=False, readable=True),
    note: str = typer.Argument(..., help="User-authored note to remember for this project."),
    context: str | None = typer.Option(
        None, "--context", help="Context name; defaults to this repository's active context."
    ),
) -> None:
    """Append a note to one repository's active or explicitly named context."""
    from repoforge.memory import MemoryContextStore

    try:
        result = MemoryContextStore().add_note(repo_path, note, name=context)
    except (OSError, ValueError) as exc:
        typer.echo(f"Memory error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps({"saved": True, **result}, indent=2, ensure_ascii=False))


@memory_app.command("show")
def memory_show(
    repo_path: Path = typer.Argument(..., exists=True, file_okay=False, readable=True),
    context: str | None = typer.Option(
        None, "--context", help="Context name; defaults to this repository's active context."
    ),
) -> None:
    """Show only the selected repository's active or named context."""
    from repoforge.memory import MemoryContextStore

    try:
        result = MemoryContextStore().show(repo_path, name=context)
    except (OSError, ValueError) as exc:
        typer.echo(f"Memory error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    if result is None:
        typer.echo("No active memory context for this repository.")
        return
    typer.echo(json.dumps(result, indent=2, ensure_ascii=False))


@app.command("random-check")
def random_check_command(
    workspace: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        readable=True,
        help="Workspace containing local Git repositories to sample.",
    ),
    count: int = typer.Option(3, "--count", "-n", min=1, max=100),
    seed: int | None = typer.Option(None, "--seed", help="Integer seed for a reproducible sample."),
    max_depth: int = typer.Option(5, "--max-depth", min=0, max=12),
    max_files: int = typer.Option(20_000, "--max-files", min=1, max=100_000),
    remember: bool = typer.Option(
        False, "--remember", help="Save a short audit summary in each repository's isolated memory."
    ),
    context: str = typer.Option(
        "random-audits", "--context", help="Per-repository memory context used with --remember."
    ),
    output: Path | None = typer.Option(
        None, "--output", help="Optional JSON report path outside every discovered Git repository."
    ),
) -> None:
    """Randomly sample local Git repositories and run static, read-only checks only."""
    from repoforge.random_audit import discover_repositories, run_random_audit

    try:
        if output is not None:
            destination = output.expanduser()
            if destination.is_symlink():
                raise ValueError("report output must not be a symlink")
            destination = destination.resolve(strict=False)
            candidates = discover_repositories(workspace, max_depth=max_depth)
            for repository in candidates:
                try:
                    destination.relative_to(repository)
                except ValueError:
                    continue
                raise ValueError(
                    f"report output must be outside scanned repositories: {repository}"
                )

        report = run_random_audit(
            workspace,
            count=count,
            seed=seed,
            max_depth=max_depth,
            max_files=max_files,
            remember=remember,
            memory_context=context,
        )
        rendered = json.dumps(report, indent=2, ensure_ascii=False)
        if output is not None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists() and destination.is_symlink():
                raise ValueError("report output must not be a symlink")
            destination.write_text(rendered + "\n", encoding="utf-8")
            typer.echo(f"Report written to {destination}")
        if output is None:
            typer.echo(rendered)
        else:
            typer.echo(f"Audited {report['selected_count']} repositories.")
    except (OSError, ValueError) as exc:
        typer.echo(f"Random audit failed safely: {exc}", err=True)
        raise typer.Exit(code=2) from exc


favorite_app = typer.Typer(
    name="favorite",
    help="Save and manage favourite model endpoints and repositories.",
    no_args_is_help=True,
)
app.add_typer(favorite_app, name="favorite")


@favorite_app.command("add")
def favorite_add(
    kind: str = typer.Argument(..., help="Item type: model or repo."),
    target: str = typer.Argument(
        ..., help="Model reference (provider:model) or repository URL/path."
    ),
    label: str | None = typer.Option(None, "--label", help="Short display name."),
    note: str | None = typer.Option(
        None, "--note", help="Personal note; never used as an instruction."
    ),
    tag: list[str] = typer.Option([], "--tag", help="Optional tag; repeat for multiple tags."),
) -> None:
    """Save a model or repository to the local favourites library."""
    from repoforge.favorites import FavoritesStore

    try:
        item = FavoritesStore().add(kind, target, label=label, note=note, tags=tag)
    except (OSError, ValueError) as exc:
        typer.echo(f"Could not save favourite: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Saved {item['kind']}: {item['label'] or item['target']}")


@favorite_app.command("list")
def favorite_list(
    kind: str | None = typer.Option(None, "--kind", help="Filter by model or repo."),
    tag: str | None = typer.Option(None, "--tag", help="Show only items with this tag."),
) -> None:
    """List saved models and repositories."""
    from repoforge.favorites import FavoritesStore

    try:
        items = FavoritesStore().list(kind=kind, tag=tag)
    except (OSError, ValueError) as exc:
        typer.echo(f"Could not read favourites: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    if not items:
        typer.echo("No favourites saved.")
        return
    for item in items:
        title = item["label"] or item["target"]
        tags = f" [{', '.join(item['tags'])}]" if item["tags"] else ""
        typer.echo(f"{item['kind']:5}  {title}  —  {item['target']}{tags}")
        if item["note"]:
            typer.echo(f"       Note: {item['note']}")


@favorite_app.command("remove")
def favorite_remove(
    kind: str = typer.Argument(..., help="Item type: model or repo."),
    target: str = typer.Argument(..., help="Exact saved model reference or repository URL/path."),
) -> None:
    """Remove a model or repository from the local favourites library."""
    from repoforge.favorites import FavoritesStore

    try:
        removed = FavoritesStore().remove(kind, target)
    except (OSError, ValueError) as exc:
        typer.echo(f"Could not remove favourite: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo("Favourite removed." if removed else "Favourite not found.")


@app.command("repos")
def repos_command(
    query: str = typer.Argument(..., help="GitHub repository search expression."),
    output: Path = typer.Option(
        Path.home() / ".repoforge" / "repositories.json",
        "--output",
        help="Local metadata inventory destination.",
    ),
    token: str | None = typer.Option(
        None,
        "--token",
        envvar="GITHUB_TOKEN",
        help="Optional GitHub token; never written to the inventory.",
    ),
    max_pages: int = typer.Option(3, "--max-pages", min=1, max=10),
    per_page: int = typer.Option(100, "--per-page", min=1, max=100),
    timeout: float = typer.Option(15.0, "--timeout", min=1.0, max=60.0),
) -> None:
    """Discover public GitHub repositories and merge metadata into the local Repos Box."""
    from repoforge.repo_inventory import (
        discover_github_repositories,
        load_repository_inventory,
        merge_repository_inventory,
        save_repository_inventory,
    )

    try:
        discovered = discover_github_repositories(
            query,
            token=token,
            timeout=timeout,
            max_pages=max_pages,
            per_page=per_page,
        )
        existing = load_repository_inventory(output)
        merged = merge_repository_inventory(existing, discovered["repositories"])
        save_repository_inventory(output, merged)
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Repository discovery failed safely: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    report = {
        "query": discovered["query"],
        "discovered_count": discovered.get("returned_count", len(discovered["repositories"])),
        "inventory_total": len(merged),
        "pages_fetched": discovered["pages_fetched"],
        "total_count_reported": discovered["total_count_reported"],
        "partial": discovered["partial"],
        "output": str(output.expanduser()),
        "repositories": merged,
    }
    typer.echo(json.dumps(report, indent=2, ensure_ascii=False))


@app.command("feed")
def feed_command(
    query: str = typer.Argument("", help="Optional name/description/topic search filter."),
    category: str | None = typer.Option(
        None, "--category", help="Filter repositories by category name."
    ),
    owner: list[str] | None = typer.Option(
        None,
        "--owner",
        help="GitHub owner(s) to index when --refresh is set (optional public owner inventory).",
    ),
    include_public: bool = typer.Option(
        True,
        "--include-public/--no-public",
        help="Include bounded public GitHub category discovery when --refresh is set.",
    ),
    refresh: bool = typer.Option(
        False,
        "--refresh",
        help="Refresh from GitHub APIs; offline read from --json-out unless --refresh is set.",
    ),
    json_out: Path = typer.Option(
        Path("data/repo_feed.json"),
        "--json-out",
        help="RepoFeed JSON path.",
    ),
    md_out: Path = typer.Option(
        Path("docs/repo-feed.md"),
        "--md-out",
        help="Categorized Markdown catalogue path written on --refresh.",
    ),
    token: str | None = typer.Option(
        None,
        "--token",
        envvar="GITHUB_TOKEN",
        help="Optional GitHub token; never written to disk.",
    ),
    timeout: float = typer.Option(15.0, "--timeout", min=1.0, max=60.0),
) -> None:
    """Browse or refresh the categorized RepoFeed repository catalogue."""
    from repoforge.repo_feed import (
        DEFAULT_PUBLIC_QUERIES,
        collect_repo_feed,
        load_repo_feed,
        save_repo_feed,
    )

    try:
        if refresh:
            target_owners = owner if owner else []
            public_queries = DEFAULT_PUBLIC_QUERIES if include_public else ()
            payload = collect_repo_feed(
                owners=target_owners,
                public_queries=public_queries,
                token=token,
                public_max_pages=1,
                public_per_page=100,
                timeout=timeout,
            )
            save_repo_feed(json_out, md_out, payload)
        else:
            payload = load_repo_feed(json_out)
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"RepoFeed operation failed safely: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    rows = payload.get("repositories", [])
    if category:
        needle_cat = category.strip().casefold()
        rows = [r for r in rows if needle_cat in str(r.get("category", "")).casefold()]
    if query.strip():
        needle = query.strip().casefold()
        rows = [
            r
            for r in rows
            if needle in str(r.get("full_name", "")).casefold()
            or needle in str(r.get("description", "")).casefold()
            or needle in " ".join(r.get("topics") or []).casefold()
            or needle in str(r.get("language") or "").casefold()
        ]

    report = {
        "generated_at": payload.get("generated_at"),
        "total_in_feed": payload.get("total_repositories", len(payload.get("repositories", []))),
        "matched_count": len(rows),
        "partial": payload.get("partial", False),
        "category_counts": payload.get("category_counts", {}),
        "json_out": str(json_out.expanduser()),
        "repositories": rows,
    }
    typer.echo(json.dumps(report, indent=2, ensure_ascii=False))


@app.command("rea")
def rea_command(
    target: str = typer.Argument(
        ".", help="Local repository path (or box:<id>) to reverse-engineer."
    ),
    sparse_url: str | None = typer.Option(
        None,
        "--sparse-url",
        help="Optional https:// repo URL to generate a storage-saving sparse-clone plan.",
    ),
    focus: list[str] | None = typer.Option(
        None,
        "--focus",
        help="Specific relative directory/file(s) to target in the sparse-clone plan.",
    ),
    max_files: int = typer.Option(2000, "--max-files", min=1, max=20000),
) -> None:
    """Reverse-engineer a repository's architecture, interfaces, hubs, and sparse-clone plan."""
    import time

    from repoforge.rea import reverse_engineer_repo
    from repoforge.repologs import record_event

    started = time.perf_counter()
    resolved = _resolve_target_repo(target)
    try:
        report = reverse_engineer_repo(
            resolved,
            max_files=max_files,
            sparse_url=sparse_url,
            focus_paths=focus,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        record_event(
            "rea",
            status="error",
            repo_name=resolved.name,
            duration_ms=(time.perf_counter() - started) * 1000.0,
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
        typer.echo(f"REA analysis failed safely: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    record_event(
        "rea",
        status="ok",
        repo_name=report.get("repository"),
        repo_class=report.get("repo_class"),
        duration_ms=(time.perf_counter() - started) * 1000.0,
        metadata={"source_files": report["surfaces"]["source_files_scanned"]},
    )
    typer.echo(json.dumps(report, indent=2, ensure_ascii=False))


@app.command("band")
def band_command(
    target: str = typer.Argument(
        ".", help="Local repository path (or box:<id>) to classify and evaluate under RepoBand."
    ),
    tier: str = typer.Option(
        "nail",
        "--tier",
        help="Intended surgical repair tier: nail, splinter, fracture, or amputation.",
    ),
    base_ref: str = typer.Option("HEAD", "--base-ref", help="Git ref to diff against."),
    task: str = typer.Option("bandaid-fix", "--task", help="Task slug for repoforge/repair/*."),
) -> None:
    """Evaluate a repository's RepoClass and enforce proportional RepoBand surgical budgets."""
    import time

    from repoforge.repoband import inspect_repo_band
    from repoforge.repologs import record_event

    started = time.perf_counter()
    resolved = _resolve_target_repo(target)
    try:
        report = inspect_repo_band(resolved, intended_tier=tier, base_ref=base_ref, task_slug=task)
    except (OSError, ValueError, RuntimeError) as exc:
        record_event(
            "band",
            status="error",
            repo_name=resolved.name,
            duration_ms=(time.perf_counter() - started) * 1000.0,
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
        typer.echo(f"RepoBand check failed safely: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    verdict = report["evaluation"]["verdict"]
    log_status = "ok" if verdict == "allowed" else "blocked"
    record_event(
        "band",
        status=log_status,
        repo_name=report["repository"],
        repo_class=report["repo_class"],
        duration_ms=(time.perf_counter() - started) * 1000.0,
        error_type=None if log_status == "ok" else verdict,
        metadata={
            "intended_tier": tier,
            "actual_tier": report["evaluation"]["actual_tier"],
            "changed_lines": report["evaluation"]["total_changed_lines"],
        },
    )
    typer.echo(json.dumps(report, indent=2, ensure_ascii=False))


@app.command("logs")
def logs_command(
    limit: int = typer.Option(50, "--limit", min=1, max=1000, help="Max recent events to load."),
    status: str | None = typer.Option(
        None, "--status", help="Filter events by status: ok, error, or blocked."
    ),
    log_file: Path | None = typer.Option(
        None, "--log-file", help="Optional custom RepoLogs JSONL file path."
    ),
) -> None:
    """Inspect local RepoLogs and show data-backed RepoForge upgrade recommendations."""
    from repoforge.repologs import load_events, summarize_logs_for_upgrades

    loaded = load_events(log_file, limit=limit, status_filter=status)
    summary = summarize_logs_for_upgrades(loaded["events"])
    report = {
        "log_path": loaded["log_path"],
        "malformed_lines": loaded["malformed_lines"],
        "summary": summary,
        "recent_events": loaded["events"][-10:],
    }
    typer.echo(json.dumps(report, indent=2, ensure_ascii=False))


@app.command("history")
def history_command(
    lookup: str | None = typer.Option(
        None,
        "--lookup",
        help="Search solved repairs by repo name/URL or bug keyword.",
    ),
    file_sha256: str | None = typer.Option(
        None,
        "--file-sha256",
        help="Optional pre-fix file SHA-256 to verify exact hash match on lookup.",
    ),
    import_bench: Path | None = typer.Option(
        None,
        "--import-bench",
        exists=True,
        dir_okay=False,
        readable=True,
        help="Import passing Fail->Pass repairs from an RF-09 repair-bench JSON report.",
    ),
    merge_from: Path | None = typer.Option(
        None,
        "--merge-from",
        exists=True,
        dir_okay=False,
        readable=True,
        help="Merge a shared RepoHistory JSONL bundle (SHA-256 verified, deduplicated).",
    ),
    export_to: Path | None = typer.Option(
        None,
        "--export",
        help="Export tamper-verified RepoHistory entries to a shareable JSONL file.",
    ),
    verify: bool = typer.Option(
        False,
        "--verify",
        help="Verify SHA-256 integrity of every stored RepoHistory record.",
    ),
    verified_only: bool = typer.Option(
        False,
        "--verified-only",
        help="Restrict lookup/export results to sandbox-verified repairs only.",
    ),
    limit: int = typer.Option(25, "--limit", min=1, max=500),
    store: Path = typer.Option(
        Path(".repoforge/repohistory.jsonl"),
        "--store",
        help="Path to the RepoHistory JSONL registry.",
    ),
    markdown: bool = typer.Option(False, "--markdown", help="Render human-readable Markdown."),
) -> None:
    """RF-07.1: Store, verify, sync, and look up solved repository repairs in RepoHistory."""
    from repoforge.repohistory import RepoHistoryStore, render_history_markdown

    hist = RepoHistoryStore(store)

    if merge_from is not None:
        try:
            res = hist.merge_from(merge_from)
        except ValueError as exc:
            typer.echo(f"RepoHistory merge error: {exc}", err=True)
            raise typer.Exit(code=2) from exc
        typer.echo(json.dumps(res, indent=2, ensure_ascii=False))
        return

    if export_to is not None:
        res = hist.export_bundle(export_to, verified_only=verified_only)
        typer.echo(json.dumps(res, indent=2, ensure_ascii=False))
        return

    if import_bench is not None:
        try:
            payload = json.loads(import_bench.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            typer.echo(f"RepoHistory import error: {exc}", err=True)
            raise typer.Exit(code=2) from exc
        imported = hist.import_benchmark_report(payload)
        typer.echo(
            json.dumps(
                {
                    "store_path": str(hist.store_path),
                    "imported_fixes": len(imported),
                    "fix_ids": [r["fix_id"] for r in imported],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return

    if verify:
        res = hist.verify_integrity()
        typer.echo(json.dumps(res, indent=2, ensure_ascii=False))
        if not res["verified"]:
            raise typer.Exit(code=2)
        return

    if lookup is not None:
        res = hist.lookup(
            lookup,
            file_sha256=file_sha256,
            verified_only=verified_only,
            limit=limit,
        )
        if markdown:
            typer.echo(
                render_history_markdown(res["matches"], title=f"RepoHistory Lookup: {lookup}")
            )
        else:
            typer.echo(json.dumps(res, indent=2, ensure_ascii=False))
        return

    entries = hist.list_entries(limit=limit)
    if markdown:
        typer.echo(render_history_markdown(entries))
    else:
        typer.echo(
            json.dumps(
                {"stats": hist.stats(), "entries": entries},
                indent=2,
                ensure_ascii=False,
            )
        )


@app.command("models")
def models_command(
    query: str = typer.Argument("", help="Optional model ID/name search text."),
    provider: str | None = typer.Option(None, "--provider", help="Filter by provider."),
    refresh: bool = typer.Option(
        False,
        "--refresh",
        help="Fetch public provider catalogues; offline unless --refresh is set.",
    ),
    output: Path = typer.Option(
        Path("data/discovered_models.json"),
        "--output",
        help="Local model catalogue path.",
    ),
    timeout: float = typer.Option(15.0, "--timeout", min=1.0, max=60.0),
) -> None:
    """Search the local model catalogue; refresh from public sources only when requested."""
    from repoforge.arsenal import list_arsenal_models
    from repoforge.model_discovery import discover_models, load_catalog, merge_catalog, save_catalog

    try:
        records = load_catalog(output)
        if refresh:
            records = merge_catalog(records, discover_models(timeout=timeout))
            save_catalog(output, records)
        query_value = query.casefold().strip()
        provider_value = provider.casefold().strip() if provider else ""
        matches = [
            row
            for row in records
            if (not provider_value or str(row.get("provider", "")).casefold() == provider_value)
            and (
                not query_value
                or query_value
                in " ".join(
                    str(row.get(field, "")) for field in ("provider", "model_id", "name")
                ).casefold()
            )
        ]
        arsenal_models = [
            row
            for row in list_arsenal_models()
            if (not provider_value or str(row.get("provider", "")).casefold() == provider_value)
            and (
                not query_value
                or query_value
                in " ".join(
                    str(row.get(field, "")) for field in ("provider", "model_id", "model", "role")
                ).casefold()
            )
        ]
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Model catalogue operation failed safely: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    report = {
        "catalog_total": len(records),
        "matching_count": len(matches),
        "arsenal_total": len(arsenal_models),
        "refreshed": refresh,
        "models": matches,
        "arsenal_models": arsenal_models,
    }
    typer.echo(json.dumps(report, indent=2, ensure_ascii=False))


prompts_app = typer.Typer(
    help=(
        "RepoForge Prompt Intelligence Library — central versioned prompt catalog "
        "for RepoForge, ARK model benchmarking, and downstream repositories."
    ),
    no_args_is_help=True,
)
app.add_typer(prompts_app, name="prompts")


@prompts_app.command("list")
def prompts_list(
    category: str | None = typer.Option(None, "--category", help="Filter by prompt category."),
    consumer: str | None = typer.Option(
        None, "--consumer", help="Filter by target repository (e.g. ARK, Overdrive)."
    ),
    query: str | None = typer.Option(None, "--query", help="Substring search across metadata."),
    json_output: bool = typer.Option(False, "--json", help="Print machine-readable JSON."),
) -> None:
    """List reusable prompt templates from the central RepoForge catalog."""
    from repoforge.prompt_library import PromptLibrary

    lib = PromptLibrary.load_default()
    items = lib.list(category=category, consumer=consumer)
    if query:
        allowed_ids = {item.id for item in lib.search(query)}
        items = tuple(item for item in items if item.id in allowed_ids)

    if json_output:
        payload = [
            {
                "id": t.id,
                "version": t.version,
                "category": t.category,
                "title": t.title,
                "consumers": list(t.consumers),
                "sha256": t.sha256,
            }
            for t in items
        ]
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    for t in items:
        typer.echo(f"{t.id} (v{t.version}, {t.category}) — {t.title} [{t.sha256[:12]}]")


@prompts_app.command("show")
def prompts_show(
    prompt_id: str = typer.Argument(..., help="Prompt ID (e.g. coding.inspect-first-patch)."),
    json_output: bool = typer.Option(False, "--json", help="Print full JSON representation."),
) -> None:
    """Inspect a single prompt template, its variables, invariants, and SHA-256."""
    from repoforge.prompt_library import PromptLibrary, PromptLibraryError

    try:
        tmpl = PromptLibrary.load_default().get(prompt_id)
    except PromptLibraryError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc

    if json_output:
        typer.echo(json.dumps(tmpl.to_dict(), indent=2, ensure_ascii=False))
        return

    typer.echo(f"{tmpl.title} ({tmpl.id} v{tmpl.version})")
    typer.echo(f"Category: {tmpl.category} | License: {tmpl.license} | SHA-256: {tmpl.sha256}")
    typer.echo(f"Consumers: {', '.join(tmpl.consumers)}")
    typer.echo(f"Variables: {', '.join(tmpl.variables) or '(none)'}")
    typer.echo("")
    typer.echo(tmpl.system_prompt)


@prompts_app.command("render")
def prompts_render(
    prompt_id: str = typer.Argument(..., help="Prompt ID to render."),
    var: list[str] = typer.Option(
        [], "--var", help="Variable binding in key=value format (repeatable)."
    ),
    verify_sha256: str | None = typer.Option(
        None, "--verify-sha256", help="Optional pinned SHA-256 digest to verify before rendering."
    ),
) -> None:
    """Render a prompt template with strict variable and optional SHA-256 validation."""
    from repoforge.prompt_library import PromptLibrary, PromptLibraryError

    bindings: dict[str, str] = {}
    for item in var:
        if "=" not in item:
            typer.echo(f"Invalid --var value {item!r}; expected key=value.", err=True)
            raise typer.Exit(code=2)
        key, value = item.split("=", 1)
        bindings[key.strip()] = value

    try:
        tmpl = PromptLibrary.load_default().get(prompt_id, expected_sha256=verify_sha256)
        typer.echo(tmpl.render(bindings))
    except PromptLibraryError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc


@prompts_app.command("export")
def prompts_export(
    fmt: str = typer.Option(
        "manifest",
        "--format",
        help="Export format: 'manifest' (general reuse) or 'ark-suite' (ARK model benchmarking).",
    ),
    category: str | None = typer.Option(None, "--category", help="Optional category filter."),
    consumer: str | None = typer.Option(None, "--consumer", help="Optional consumer repo filter."),
    output: Path | None = typer.Option(
        None, "--output", help="Optional destination JSON file path."
    ),
) -> None:
    """Export versioned prompt manifests or ARK evaluation suites from one source of truth."""
    from repoforge.prompt_library import PromptLibrary

    lib = PromptLibrary.load_default()
    normalized = fmt.strip().lower()
    if normalized == "manifest":
        payload = lib.export_manifest(category=category, consumer=consumer)
    elif normalized == "ark-suite":
        payload = lib.export_ark_suite(category=category, consumer=consumer)
    else:
        typer.echo(f"Unsupported --format {fmt!r}; use 'manifest' or 'ark-suite'.", err=True)
        raise typer.Exit(code=2)

    rendered = json.dumps(payload, indent=2, ensure_ascii=False)
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered + "\n", encoding="utf-8")
        typer.echo(f"Exported {payload['count']} prompts ({normalized}) to {output}")
    else:
        typer.echo(rendered)


@app.command("dashboard")
def dashboard_command(
    inputs: list[Path] | None = typer.Option(
        None,
        "--input",
        "-i",
        help="RepoForge JSON report file(s) (RF-09 benchmark, RF-10 repair/portfolio). Repeatable.",
    ),
    history_store: Path | None = typer.Option(
        None,
        "--history-store",
        help="Optional RepoHistory JSONL store to include in the dashboard.",
    ),
    output: Path = typer.Option(
        Path("repoforge_dashboard.html"),
        "--output",
        "-o",
        help="Destination self-contained HTML dashboard file.",
    ),
    title: str = typer.Option(
        "RepoForge — Verified SHA-256 Evidence Dashboard",
        "--title",
        help="HTML dashboard title.",
    ),
) -> None:
    """Build a self-contained static HTML SHA-256 evidence dashboard from RepoForge reports."""
    from repoforge.dashboard import build_repoforge_dashboard

    try:
        meta = build_repoforge_dashboard(
            list(inputs or []),
            output,
            history_store_path=history_store,
            title=title,
        )
    except ValueError as exc:
        typer.echo(f"Dashboard error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(meta, indent=2, ensure_ascii=False))


audit_app = typer.Typer(
    name="audit",
    help=(
        "RF-07.3 / RF-08.x: Verify hash-chained audit ledgers, export canonical SHA-256 "
        "evidence bundles, and run the fail-closed ARK intake gate."
    ),
    no_args_is_help=True,
)
app.add_typer(audit_app, name="audit")


@audit_app.command("verify")
def audit_verify(
    ledger_path: Path = typer.Argument(
        ...,
        exists=True,
        dir_okay=False,
        readable=True,
        help="Path to a hash-chained RF-07.2 audit ledger JSONL file.",
    ),
) -> None:
    """Verify hash-chain integrity and strictly monotonic sequences of an audit ledger."""
    from repoforge.audit_contract import verify_audit_ledger

    result = verify_audit_ledger(ledger_path)
    summary = {
        "ledger_path": str(ledger_path.expanduser().resolve()),
        "valid": result["valid"],
        "record_count": len(result["records"]),
        "errors": result["errors"],
    }
    typer.echo(json.dumps(summary, indent=2, ensure_ascii=False))
    if not result["valid"]:
        raise typer.Exit(code=2)


@audit_app.command("export")
def audit_export(
    ledger_path: Path = typer.Argument(
        ...,
        exists=True,
        dir_okay=False,
        readable=True,
        help="Path to a verified RF-07.2 audit ledger JSONL file.",
    ),
    source_repo: str = typer.Option(
        "RepoForge",
        "--source-repo",
        help="Source repository label embedded in the evidence bundle.",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Optional destination JSON file path for the exported evidence bundle.",
    ),
) -> None:
    """RF-07.3: Export a canonical, hash-sealed audit evidence bundle from an audit ledger."""
    from repoforge.audit_contract import export_evidence_bundle

    try:
        bundle = export_evidence_bundle(ledger_path, source_repo=source_repo)
    except (FileNotFoundError, ValueError, OSError) as exc:
        typer.echo(f"Audit export failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    rendered = json.dumps(bundle, indent=2, sort_keys=True, ensure_ascii=False)
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered + "\n", encoding="utf-8")
        typer.echo(f"Evidence bundle written to {output}", err=True)
    typer.echo(rendered)


@audit_app.command("gate")
def audit_gate(
    bundle_path: Path = typer.Argument(
        ...,
        exists=True,
        dir_okay=False,
        readable=True,
        help="Path to an RF-07.3 audit evidence bundle JSON file.",
    ),
) -> None:
    """RF-08.x: Run the fail-closed ARK intake gate on an audit evidence bundle."""
    from repoforge.ark_bridge import verify_evidence_bundle_gate

    try:
        bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        typer.echo(f"Audit gate failed to load bundle: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    result = verify_evidence_bundle_gate(bundle)
    typer.echo(json.dumps(result, indent=2, ensure_ascii=False))
    if not result["passed"]:
        raise typer.Exit(code=2)


@app.command("bootstrap")
def bootstrap_command(
    repo_path: Path = typer.Argument(Path("."), help="Target repository directory to inspect."),
    output: Path | None = typer.Option(
        None, "--output", "-o", help="Optional path to write .bootstrap.json."
    ),
) -> None:
    """V-07 / RF-05.x: Generate a read-only Rust-backed .bootstrap contract for a repository."""
    from repoforge.bootstrap import generate_bootstrap_contract

    try:
        contract = generate_bootstrap_contract(repo_path, output_path=output)
    except (FileNotFoundError, ValueError, OSError) as exc:
        typer.echo(f"Bootstrap failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(contract, indent=2, sort_keys=True, ensure_ascii=False))


@app.command("solve-bench")
def solve_bench_command(
    model: str = typer.Option(
        "mock:reference",
        "--model",
        help=(
            "Model spec ('deepseek:deepseek-chat', 'groq:qwen/qwen3.8-27b', "
            "'arsenal[:role]', or 'mock:reference')."
        ),
    ),
    markdown: bool = typer.Option(
        False, "--markdown", help="Print Markdown report instead of JSON."
    ),
    output: Path | None = typer.Option(None, "--output", "-o", help="Optional output file path."),
    bundle_out: Path | None = typer.Option(
        None,
        "--bundle-out",
        help="Optional path to persist the verified RF-07.3 evidence bundle JSON.",
    ),
) -> None:
    """V-06 / V-08: Run the 24-task multi-class solve benchmark and failure-taxonomy report."""
    from repoforge.benchmarks.v3_solve_bench import (
        render_solve_report_markdown,
        run_v3_solve_benchmark,
    )

    report = run_v3_solve_benchmark(model_spec=model, bundle_output_path=bundle_out)
    rendered = (
        render_solve_report_markdown(report, command=f"repoforge solve-bench --model {model}")
        if markdown
        else json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)
    )
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered + "\n", encoding="utf-8")
    typer.echo(rendered)


@app.command("arsenal-promote")
def arsenal_promote_command(
    clearance_card: Path = typer.Argument(
        ...,
        exists=True,
        dir_okay=False,
        readable=True,
        help="ARK SHA-256 Model Clearance Card JSON.",
    ),
    role: str = typer.Option("general", "--role", help="Arsenal role (planner, patcher, general)."),
    allow_conditional: bool = typer.Option(
        False, "--allow-conditional", help="Explicitly opt into promoting CONDITIONAL models."
    ),
    registry: Path = typer.Option(
        Path("data/model_arsenal.json"), "--registry", help="Model Arsenal JSON file path."
    ),
    expected_sha256: str | None = typer.Option(
        None,
        "--expected-sha256",
        help="Externally anchored SHA-256 digest of the clearance card for authentication.",
    ),
    require_auth: bool = typer.Option(
        False,
        "--require-auth",
        help="Fail closed unless authenticated via ARK_CLEARANCE_SIGNING_KEY or --expected-sha256.",
    ),
) -> None:
    """Verify an ARK Model Clearance Card and promote an approved model into RepoForge's Arsenal."""
    from repoforge.arsenal import promote_model_from_clearance

    try:
        entry = promote_model_from_clearance(
            clearance_card,
            registry_path=registry,
            role=role,
            allow_conditional=allow_conditional,
            expected_sha256=expected_sha256,
            require_authentication=require_auth,
        )
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        typer.echo(f"Arsenal promotion rejected: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(entry, indent=2, sort_keys=True, ensure_ascii=False))


@app.command("arsenal-list")
def arsenal_list_command(
    registry: Path = typer.Option(
        Path("data/model_arsenal.json"), "--registry", help="Model Arsenal JSON file path."
    ),
) -> None:
    """List all active ARK-cleared AI models in RepoForge's Model Arsenal."""
    from repoforge.arsenal import list_arsenal_models

    typer.echo(
        json.dumps(list_arsenal_models(registry), indent=2, sort_keys=True, ensure_ascii=False)
    )


@app.command("external-plan")
def external_plan_command(
    repo_path: Path = typer.Argument(
        ..., exists=True, file_okay=False, help="Target repo directory."
    ),
    task: str = typer.Option(..., "--task", "-t", help="Task or issue title."),
    mode: str = typer.Option("defense", "--mode", help="Ability mode: power, speed, or defense."),
    depth: str | None = typer.Option(None, "--depth", help="Repair depth: full, half, or partial."),
    approver: str = typer.Option("Gitcoder12", "--approver", help="Approver identifier."),
) -> None:
    """v4 Ability: Build a branch-isolated, C++20-guarded plan for any external repository."""
    from repoforge.external_workspace import build_external_repo_plan

    try:
        plan = build_external_repo_plan(
            repo_path, task_title=task, mode=mode, repair_depth=depth, approver=approver
        )
    except (ValueError, OSError) as exc:
        typer.echo(f"External plan failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(plan, indent=2, sort_keys=True, ensure_ascii=False))


@app.command("governor")
def governor_command(
    registry: Path = typer.Option(
        Path("data/model_arsenal.json"), "--registry", help="Model Arsenal JSON file path."
    ),
    max_cost: float = typer.Option(0.40, "--max-cost", help="Max USD budget per run."),
) -> None:
    """v4 Ability: Inspect RepoForge Arsenal health, active selections, and quarantines."""
    from repoforge.model_governor import ArsenalModelGovernor

    gov = ArsenalModelGovernor(registry_path=registry, max_run_cost_usd=max_cost)
    typer.echo(json.dumps(gov.report(), indent=2, sort_keys=True, ensure_ascii=False))


@app.command("arsenal-sync-ark")
def arsenal_sync_ark_command(
    manifest: Path = typer.Argument(
        ..., exists=True, dir_okay=False, readable=True, help="ARK v5 Frontier Manifest JSON."
    ),
    registry: Path = typer.Option(
        Path("data/model_arsenal.json"), "--registry", help="Model Arsenal JSON file path."
    ),
    require_auth: bool = typer.Option(False, "--require-auth", help="Require HMAC auth."),
    allow_conditional: bool = typer.Option(False, "--allow-conditional"),
) -> None:
    """v5 Imagined: Sync cleared future AI models from an ARK v5 Frontier Manifest."""
    from repoforge.imagined_architect import sync_arsenal_from_ark_manifest

    try:
        res = sync_arsenal_from_ark_manifest(
            manifest,
            registry_path=registry,
            require_authentication=require_auth,
            allow_conditional=allow_conditional,
        )
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        typer.echo(f"ARK Frontier sync rejected: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(res, indent=2, sort_keys=True, ensure_ascii=False))


@app.command("imagine")
def imagine_command(
    goal: str = typer.Argument(..., help="Project idea or upgrade goal."),
    repo_path: Path | None = typer.Option(None, "--repo", help="Optional target repository."),
    mode: str = typer.Option("power", "--mode", help="Ability mode: power, speed, or defense."),
    depth: str | None = typer.Option(None, "--depth", help="Repair depth: full, half, partial."),
    registry: Path = typer.Option(Path("data/model_arsenal.json"), "--registry"),
    live: bool = typer.Option(False, "--live", help="Invoke live cleared model API."),
    model: str | None = typer.Option(None, "--model", help="Optional explicit model override."),
) -> None:
    """v5 Imagined: Autonomous multi-model architecture & upgrade blueprint generator."""
    from repoforge.imagined_architect import imagine_project_blueprint

    try:
        bp = imagine_project_blueprint(
            goal,
            repo_path=repo_path,
            mode=mode,
            repair_depth=depth,
            registry_path=registry,
            live=live,
            model_override=model,
        )
    except (ValueError, RuntimeError, OSError) as exc:
        typer.echo(f"Imagine failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(bp, indent=2, sort_keys=True, ensure_ascii=False))
