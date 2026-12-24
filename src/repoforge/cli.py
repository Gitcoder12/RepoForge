"""Stable, credential-free command-line entry point."""

import json
from pathlib import Path

import typer

from repoforge import __version__
from repoforge.cycle_cli import cycle_app
from repoforge.validator import Validator

app = typer.Typer(
    name="repoforge",
    help="Inspect, index, and validate software repositories.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(cycle_app, name="cycle")


@app.command()
def version() -> None:
    """Print the installed RepoForge version."""
    typer.echo(f"RepoForge {__version__}")


@app.command("issues")
def issues_command(
    repository: str = typer.Argument(..., help="GitHub repository as owner/name or HTTPS URL."),
    state: str = typer.Option("all", "--state", help="Issue state: all, open, or closed."),
    limit: int | None = typer.Option(
        None, "--limit", min=1, help="Optional cap; omitted retrieves every accessible issue."
    ),
    output: Path | None = typer.Option(
        None, "--output", "-o", help="Optional JSON report destination."
    ),
    timeout: float = typer.Option(20.0, "--timeout", min=1.0, max=180.0),
) -> None:
    """Retrieve every accessible issue from any public GitHub repository."""
    from repoforge.issue_intake import intake_repository_issues
    try:
        report = intake_repository_issues(repository, state=state, limit=limit, timeout=timeout)
        rendered = json.dumps(report, indent=2, ensure_ascii=False)
        if output is not None:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered + "\n", encoding="utf-8")
            typer.echo(f"Retrieved {report['issue_count']} issues from {report['repository']}.")
            typer.echo(f"Report written to {output}")
        else:
            typer.echo(rendered)
    except (ValueError, OSError, RuntimeError) as exc:
        typer.echo(f"Issue intake failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@app.command("index")
def index_command(
    repo_path: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        readable=True,
        help="Repository to index using the built-in or registered language adapters.",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="JSON destination; defaults to <repository>/repo_dictionary.json.",
    ),
    max_files: int = typer.Option(10_000, "--max-files", min=1, max=100_000),
    max_file_bytes: int = typer.Option(1_000_000, "--max-file-bytes", min=1),
) -> None:
    """Build a JSON dictionary of source files, symbols, imports, and local dependencies."""
    from repoforge.dictionary import CodebaseIndexer

    try:
        indexer = CodebaseIndexer(
            repo_path,
            max_files=max_files,
            max_file_bytes=max_file_bytes,
        )
        index = indexer.build()
        destination = output or (repo_path / "repo_dictionary.json")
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
    repo_path: Path = typer.Argument(Path("."), exists=True, file_okay=False, readable=True),
    run_tests: bool = typer.Option(
        False,
        "--run-tests",
        help="Request target tests; currently fails closed until OS isolation is verified.",
    ),
    test_timeout: int = typer.Option(
        120,
        "--test-timeout",
        min=1,
        max=1800,
        help="Reserved timeout for a future isolated runner; no target process is started today.",
    ),
) -> None:
    """Run static validation; target test execution is currently disabled."""
    import asyncio

    result = asyncio.run(
        Validator(str(repo_path)).validate(
            run_tests=run_tests,
            test_timeout=test_timeout,
        )
    )
    if result.get("passed"):
        typer.echo("Static validation passed.")
        test_status = result.get("test_run", {}).get("status")
        if test_status == "passed":
            typer.echo("Target test suite passed.")
        elif test_status == "skipped":
            typer.echo(
                "Target test execution is disabled until a verified "
                "OS-isolation backend is available."
            )
        return

    test_run = result.get("test_run", {})
    if test_run.get("status") == "blocked_unisolated":
        typer.echo(
            "Target test execution blocked: "
            + test_run.get("reason", "OS isolation is not available."),
            err=True,
        )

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
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(override=False)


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
    max_tokens: int = typer.Option(2048, "--max-tokens", min=1, max=32768),
) -> None:
    """Generate with one explicit provider or a declared primary/standby route."""
    from repoforge.orchestrator import AIOrchestrator
    from repoforge.providers.errors import ProviderError

    _load_environment()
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
            route = StandbyProviderPool.from_factory(
                primary_name=primary_name,
                standby_names=tuple(standby_names),
                model_overrides=model_overrides,
                timeout=timeout,
                allow_rate_limit_fallback=rate_limit_fallback,
            )
            result = route.generate_with_report(prompt, max_tokens=max_tokens)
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

                route = StandbyProviderPool.from_factory(
                    primary_name=provider.strip().lower(),
                    standby_names=tuple(name.strip().lower() for name in standby),
                    model_overrides={provider.strip().lower(): model} if model else {},
                    timeout=timeout,
                    allow_rate_limit_fallback=allow_rate_limit_fallback,
                )
                result = route.generate_with_report(prompt, max_tokens=max_tokens)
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
                orchestrator = AIOrchestrator()
                orchestrator.register_real_provider(provider, model=model, timeout=timeout)
                response = orchestrator.generate(
                    prompt,
                    provider=provider.strip().lower(),
                    max_tokens=max_tokens,
                )
        else:
            raise ValueError("Specify --provider or --route-config")
    except (ProviderError, ValueError, OSError, json.JSONDecodeError) as exc:
        typer.echo(f"Provider error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    typer.echo(response)


@app.command("blacksmith")
def blacksmith_command(
    repo_path: Path = typer.Argument(
        Path("."),
        exists=True,
        file_okay=False,
        readable=True,
        help="Local repository to inspect.",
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
) -> None:
    """Rank a repository and report bounded repairs plus selectable upgrade paths."""
    from repoforge.blacksmith import Blacksmith

    try:
        result = Blacksmith(repo_path, max_files=max_files).run(apply_fixes=apply_fixes)
    except ValueError as exc:
        typer.echo(f"Blacksmith error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(result, indent=2, ensure_ascii=False))


@app.command("upgrade")
def upgrade_command(
    repo_path: Path = typer.Argument(
        Path("."),
        exists=True,
        file_okay=False,
        readable=True,
        help="Local repository to assess and plan upgrades for.",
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
) -> None:
    """Rank available repository upgrades and produce a review-only plan."""
    from repoforge.blacksmith import Blacksmith
    from repoforge.upgrades import UpgradePlanner

    try:
        snapshot = Blacksmith(repo_path).inspect()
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


@app.command("test")
def test_command(
    repo_path: Path = typer.Argument(
        Path("."),
        exists=True,
        file_okay=False,
        readable=True,
        help="Local repository to inspect or test.",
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
        help="Request execution; currently blocked until OS isolation is verified.",
    ),
    timeout: int = typer.Option(120, "--timeout", min=1, max=1800),
) -> None:
    """Discover test commands; execution is disabled pending verified OS isolation."""
    from repoforge.testing import TestForge

    try:
        result = TestForge(repo_path, max_files=max_files).run(execute=execute, timeout=timeout)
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
    repo_path: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        readable=True,
        help="Local Git repository to inspect and improve.",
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
        False, "--run-tests", help="Target tests are blocked before provider calls or mutation."
    ),
    timeout: int = typer.Option(120, "--timeout", min=1, max=1800),
    output: Path | None = typer.Option(None, "--output", help="Optional JSON report path."),
    memory_context_name: str | None = typer.Option(
        None,
        "--memory-context",
        help="Use this repository-specific memory context; otherwise use the active context.",
    ),
) -> None:
    """Run the integrated inspect → plan → propose → approve → validate workflow."""
    from repoforge.forge import ForgeWorkflow

    try:
        report = ForgeWorkflow().run(
            repo_path,
            request,
            provider=provider,
            model=model,
            apply=apply,
            approved_paths=set(approve),
            run_tests=run_tests,
            timeout=timeout,
            memory_context_name=memory_context_name,
        )
        rendered = json.dumps(report, indent=2, ensure_ascii=False, default=str)
        if output is not None:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered + "\n", encoding="utf-8")
            typer.echo(f"Report written to {output}")
        typer.echo(rendered)
        if report.get("status") == "test_execution_blocked":
            raise typer.Exit(code=1)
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


@app.command("turbo")
def turbo_command(
    repo_path: Path = typer.Argument(..., exists=True, file_okay=False, readable=True),
    file_path: str = typer.Argument(..., help="Repository-relative file to propose an edit for."),
    instruction: str = typer.Argument(..., help="Requested change."),
    provider: str = typer.Option("openai", "--provider"),
    model: str | None = typer.Option(None, "--model"),
    apply: bool = typer.Option(False, "--apply", help="Apply the reviewed proposal."),
) -> None:
    """Create a syntax-checked file edit proposal; writes require explicit --apply."""
    from repoforge.providers.factory import ProviderFactory
    from repoforge.turbo import apply_edit, propose_edit

    _load_environment()
    try:
        selected_provider = ProviderFactory().get(provider, model=model)
        proposal = propose_edit(repo_path, file_path, instruction, selected_provider)
        typer.echo(proposal.diff)
        if apply:
            backup = apply_edit(proposal)
            typer.echo(f"Applied. Backup: {backup}")
        else:
            typer.echo("Proposal only. No file was modified; rerun with --apply after review.")
    except (OSError, RuntimeError, ValueError) as exc:
        typer.echo(f"Turbo error: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@app.command("inspect")
def inspect_command(
    repo_path: Path = typer.Argument(Path("."), exists=True, file_okay=False, readable=True),
    max_files: int = typer.Option(20_000, "--max-files", min=1, max=500_000),
) -> None:
    """Inspect repository hygiene without modifying or executing target code."""
    from repoforge.blacksmith import Blacksmith

    try:
        report = Blacksmith(repo_path, max_files=max_files).inspect()
    except ValueError as exc:
        typer.echo(f"Inspect error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(report, indent=2, ensure_ascii=False))


@app.command("scan")
def scan_command(
    repo_path: Path = typer.Argument(Path("."), exists=True, file_okay=False, readable=True),
    output: Path | None = typer.Option(None, "--output", "-o", help="Optional JSON report path."),
    max_files: int = typer.Option(20_000, "--max-files", min=1, max=500_000),
) -> None:
    """Report repository hygiene signals; the score is not a security certification."""
    from repoforge.blacksmith import Blacksmith

    try:
        report = Blacksmith(repo_path, max_files=max_files).inspect()
    except ValueError as exc:
        typer.echo(f"Scan error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"RepoForge scan: {report['name']}")
    typer.echo(f"Files inspected: {report['files_scanned']}")
    typer.echo(f"Repository hygiene: {report['rank']['score']}/100 ({report['rank']['grade']})")
    typer.echo("This score is not a code-quality or security certification.")
    if output is not None:
        _write_json_report(output, report)
        typer.echo(f"JSON report: {output.expanduser().resolve()}")


@app.command("sentinel")
def sentinel_command(
    repo_path: Path = typer.Argument(Path("."), exists=True, file_okay=False, readable=True),
    output: Path | None = typer.Option(None, "--output", "-o"),
    max_files: int = typer.Option(10_000, "--max-files", min=1, max=100_000),
    max_total_bytes: int = typer.Option(50_000_000, "--max-total-bytes", min=1),
) -> None:
    """Run the read-only heuristic risk-signal scanner."""
    from repoforge.sentinel import scan_repository

    try:
        report = scan_repository(
            repo_path,
            max_files=max_files,
            max_total_bytes=max_total_bytes,
        ).to_dict()
    except ValueError as exc:
        typer.echo(f"Sentinel error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if output is not None:
        _write_json_report(output, report)
    typer.echo(rendered)


@app.command("swing")
def swing_command(
    repo_path: Path = typer.Argument(Path("."), exists=True, file_okay=False, readable=True),
    apply_fixes: bool = typer.Option(False, "--apply", help="Apply safe create-if-absent repairs."),
    max_files: int = typer.Option(20_000, "--max-files", min=1, max=500_000),
) -> None:
    """Run the user-facing SWING repository improvement workflow."""
    from repoforge.swing import Swing

    try:
        report = Swing(repo_path, max_files=max_files).run(apply_fixes=apply_fixes)
    except ValueError as exc:
        typer.echo(f"SWING error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(report, indent=2, ensure_ascii=False))


@app.command("repos")
def repos_command(
    query: str = typer.Argument("language:python", help="GitHub repository search query."),
    output: Path = typer.Option(
        Path.home() / ".repoforge" / "repositories.json",
        "--output",
        "-o",
        help="Local metadata inventory destination.",
    ),
    max_pages: int = typer.Option(5, "--max-pages", min=1, max=10),
    per_page: int = typer.Option(100, "--per-page", min=1, max=100),
) -> None:
    """Discover public GitHub repository metadata and persist an inactive local inventory."""
    import os

    from repoforge.repo_inventory import (
        discover_github_repositories,
        load_repository_inventory,
        merge_repository_inventory,
        save_repository_inventory,
    )

    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    try:
        discovered = discover_github_repositories(
            query,
            token=token,
            max_pages=max_pages,
            per_page=per_page,
        )
        existing = load_repository_inventory(output)
        merged = merge_repository_inventory(existing, discovered["repositories"])
        saved = save_repository_inventory(output, merged)
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Repository discovery failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    payload = {
        "query": discovered["query"],
        "partial": discovered["partial"],
        "pages_fetched": discovered["pages_fetched"],
        "total_count_reported": discovered["total_count_reported"],
        "returned_count": discovered.get("returned_count", len(discovered["repositories"])),
        "inventory_total": len(merged),
        "inventory_path": str(saved),
        "repositories": merged,
    }
    typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))


@app.command("pattern")
def pattern_command(
    repo_path: Path = typer.Argument(
        Path("."),
        exists=True,
        file_okay=False,
        readable=True,
        help="Local target repository to improve.",
    ),
    problem: str = typer.Argument(..., help="What should RepoForge improve?"),
    target_repository: str | None = typer.Option(
        None, "--target-repository", help="Optional owner/name to exclude from reference search."
    ),
    top_k: int = typer.Option(5, "--top", min=1, max=20),
    max_pages: int = typer.Option(2, "--max-pages", min=1, max=5),
    per_page: int = typer.Option(30, "--per-page", min=1, max=100),
    timeout: float = typer.Option(15.0, "--timeout", min=1.0, max=60.0),
    forge_plan: bool = typer.Option(
        False,
        "--forge-plan",
        help="Pass discovered patterns into Forge's read-only proposal workflow.",
    ),
    provider: str | None = typer.Option(
        None,
        "--provider",
        help="Optional model provider for a proposal; changes are never applied.",
    ),
    model: str | None = typer.Option(None, "--model", help="Optional model name."),
    output: Path | None = typer.Option(None, "--output", "-o", help="Optional JSON report path."),
) -> None:
    """Discover relevant public repositories and adapt their documented patterns to a target."""
    from repoforge.repo_pattern import RepoPatternEngine

    engine = RepoPatternEngine()
    options = {
        "target_repository": target_repository,
        "top_k": top_k,
        "max_pages": max_pages,
        "per_page": per_page,
        "timeout": timeout,
    }
    try:
        if forge_plan or provider or model:
            report = engine.build_forge_plan(
                str(repo_path), problem, provider=provider, model=model, **options
            )
        else:
            report = engine.analyze(str(repo_path), problem, **options)
        rendered = json.dumps(report, indent=2, ensure_ascii=False, default=str)
        if output is not None:
            _write_json_report(output, report)
            typer.echo(f"RepoPattern report written to {output.expanduser()}")
        typer.echo(rendered)
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"RepoPattern failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@app.command("models")
def models_command(
    catalog: Path = typer.Option(
        Path.home() / ".repoforge" / "discovered_models.json",
        "--catalog",
        help="Local discovered-model catalog; this command does not call providers.",
    ),
    query: str | None = typer.Option(None, "--query", "-q"),
    provider: str | None = typer.Option(None, "--provider", "-p"),
    limit: int = typer.Option(100, "--limit", min=1, max=1000),
    output: Path | None = typer.Option(None, "--output", "-o"),
) -> None:
    """Search the local inactive model catalog without making network requests."""
    from repoforge.model_discovery import load_catalog

    try:
        records = load_catalog(catalog)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        typer.echo(f"Model catalog error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    filtered = []
    for row in records:
        if provider and str(row.get("provider", "")).casefold() != provider.casefold():
            continue
        searchable = " ".join(
            str(row.get(key, "")) for key in ("provider", "model_id", "name")
        ).casefold()
        if query and query.casefold() not in searchable:
            continue
        filtered.append(row)
    filtered.sort(
        key=lambda row: (
            str(row.get("provider", "")).casefold(),
            str(row.get("model_id", "")).casefold(),
        )
    )
    payload = {
        "catalog_path": str(catalog.expanduser()),
        "catalog_total": len(records),
        "total": len(filtered),
        "shown": min(len(filtered), limit),
        "models": filtered[:limit],
        "note": "Discovered candidates are inactive; catalog presence does not enable a provider.",
    }
    if output is not None:
        _write_json_report(output, payload)
    typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))


@app.command("models-list")
def models_list_command(
    provider: str = typer.Option("openrouter", "--provider", "-p"),
    limit: int = typer.Option(100, "--limit", min=1, max=1000),
) -> None:
    """List model IDs from a supported provider's live model catalog."""
    from repoforge.providers.catalog import list_models

    _load_environment()
    try:
        models = list_models(provider)
    except (OSError, RuntimeError, ValueError) as exc:
        typer.echo(f"Model catalog request failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(models[:limit], indent=2, ensure_ascii=False))


def _write_json_report(path: Path, payload: dict) -> Path:
    destination = path.expanduser()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(destination)
    return destination


pipeline_app = typer.Typer(
    name="pipeline",
    help="Five-stage, human-approved project assembly pipeline.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(pipeline_app, name="pipeline")


@pipeline_app.command("init")
def pipeline_init(
    project_name: str = typer.Option(..., "--project-name"),
    description: str = typer.Option(..., "--description"),
    target_environment: str = typer.Option(..., "--target-environment"),
    stack: str = typer.Option(..., "--stack"),
    edge_cases: str = typer.Option(..., "--edge-cases"),
    state_file: Path = typer.Option(Path(".repoforge/assembly.json"), "--state-file"),
) -> None:
    """Create a new five-stage assembly state file."""
    from repoforge.assembly import AssemblyPipeline

    try:
        pipeline = AssemblyPipeline.create(
            state_file,
            project_name,
            description,
            target_environment,
            stack,
            edge_cases,
        )
    except (OSError, ValueError) as exc:
        typer.echo(f"Pipeline initialization failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(pipeline.status(), indent=2, ensure_ascii=False))


@pipeline_app.command("prompt")
def pipeline_prompt(
    state_file: Path = typer.Option(Path(".repoforge/assembly.json"), "--state-file"),
) -> None:
    """Print the prompt for the current unapproved assembly stage."""
    from repoforge.assembly import AssemblyPipeline

    try:
        typer.echo(AssemblyPipeline(state_file).prompt_for_current_stage())
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Pipeline prompt failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc


@pipeline_app.command("status")
def pipeline_status(
    state_file: Path = typer.Option(Path(".repoforge/assembly.json"), "--state-file"),
) -> None:
    """Show current assembly progress and approval state."""
    from repoforge.assembly import AssemblyPipeline

    try:
        status = AssemblyPipeline(state_file).status()
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Pipeline status failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(status, indent=2, ensure_ascii=False))


@pipeline_app.command("submit")
def pipeline_submit(
    artifact: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    state_file: Path = typer.Option(Path(".repoforge/assembly.json"), "--state-file"),
) -> None:
    """Submit a stage artifact for explicit human approval."""
    from repoforge.assembly import AssemblyPipeline

    try:
        stage = AssemblyPipeline(state_file).submit_output(artifact.read_text(encoding="utf-8"))
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Pipeline submission failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Submitted stage: {stage}; human approval is required before advancing.")


@pipeline_app.command("approve")
def pipeline_approve(
    note: str = typer.Option("", "--note"),
    state_file: Path = typer.Option(Path(".repoforge/assembly.json"), "--state-file"),
) -> None:
    """Approve the current submitted stage and advance the pipeline."""
    from repoforge.assembly import AssemblyPipeline

    try:
        stage = AssemblyPipeline(state_file).approve_current(note)
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Pipeline approval failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Approved stage: {stage}")


@pipeline_app.command("reject")
def pipeline_reject(
    feedback: str = typer.Argument(...),
    state_file: Path = typer.Option(Path(".repoforge/assembly.json"), "--state-file"),
) -> None:
    """Reject the current submitted stage with required reviewer feedback."""
    from repoforge.assembly import AssemblyPipeline

    try:
        stage = AssemblyPipeline(state_file).reject_current(feedback)
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"Pipeline rejection failed: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Rejected stage: {stage}; revised output is required.")


@app.command("chain")
def chain_command(
    repo_paths: list[Path] = typer.Argument(..., exists=True, file_okay=False, readable=True),
    select: str | None = typer.Option(None, "--select", help="Comma-separated IDs or 'safe'."),
    apply_safe: bool = typer.Option(False, "--apply-safe"),
    output: Path | None = typer.Option(None, "--output", "-o"),
    top_k: int = typer.Option(10, "--top", min=1, max=100),
) -> None:
    """Inspect repositories and optionally apply explicitly selected safe repairs."""
    from repoforge.chain import HookChain

    try:
        resolved_repos = [path.expanduser().resolve() for path in repo_paths]
        if output is not None:
            destination = output.expanduser().resolve()
            for repository in resolved_repos:
                if destination == repository or repository in destination.parents:
                    raise ValueError("report path must be outside every scanned repository")
        chain = HookChain()
        report = chain.inspect(resolved_repos, top_k=top_k)
        selected_ids: list[str] = []
        if select:
            if select.casefold() == "safe":
                selected_ids = [
                    item["id"]
                    for item in report["selection_items"]
                    if item.get("kind") == "repair" and item.get("safe_to_apply") is True
                ]
            else:
                selected_ids = [item.strip() for item in select.split(",") if item.strip()]
        selection = {
            "selected_ids": selected_ids,
            "applied": chain.apply_selected(report, selected_ids)
            if apply_safe
            else {
                "selected_ids": selected_ids,
                "outcomes": [],
                "applied_count": 0,
                "review_only_count": 0,
            },
        }
        report["selection"] = selection
        if output is not None:
            _write_json_report(output, report)
            typer.echo(f"JSON report: {output.expanduser().resolve()}")
    except (OSError, ValueError) as exc:
        typer.echo(f"HookChain error: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(json.dumps(report, indent=2, ensure_ascii=False))
