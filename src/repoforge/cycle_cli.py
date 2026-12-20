"""Typer commands exposing the bounded repository iteration primitives."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import typer

from repoforge.iteration import (
    StrategyRotator,
    recycle_validated,
    revolve_by_goal,
    run_cycle,
    sweep_repository,
)

cycle_app = typer.Typer(
    name="cycle",
    help="Run bounded ROTATE, REVOLVE, SWEEP, CYCLE, and RECYCLE operations.",
    no_args_is_help=True,
    add_completion=False,
)


def _emit(payload: Any) -> None:
    """Print a deterministic JSON result for scripts and terminal use."""
    typer.echo(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))


@cycle_app.command("rotate")
def rotate_command(
    strategies: list[str] = typer.Option(
        ["static", "dependency", "security"],
        "--strategy",
        help="Strategy name; repeat the option to define the rotation order.",
    ),
    count: int = typer.Option(1, "--count", min=1, max=100),
) -> None:
    """Rotate through the supplied strategies in deterministic round-robin order."""
    rotator = StrategyRotator(strategies)
    _emit({"operation": "ROTATE", "sequence": [rotator.next() for _ in range(count)]})


@cycle_app.command("revolve")
def revolve_command(
    items: list[str] = typer.Argument(..., help="Candidate labels to rank."),
    goal: str = typer.Option(..., "--goal", help="Goal used for transparent token ranking."),
) -> None:
    """Rank candidate labels by relevance to a goal while preserving stable ties."""
    ranked = revolve_by_goal(items, goal, text_of=str)
    _emit({"operation": "REVOLVE", "goal": goal, "items": list(ranked)})


@cycle_app.command("sweep")
def sweep_command(
    repo_path: Path = typer.Argument(
        Path("."),
        exists=True,
        file_okay=False,
        readable=True,
        help="Repository directory to inventory without following symlinks.",
    ),
    max_files: int = typer.Option(20_000, "--max-files", min=1, max=100_000),
) -> None:
    """Perform a sorted, bounded, read-only repository file sweep."""
    result = sweep_repository(repo_path, max_files=max_files)
    _emit(
        {
            "operation": "SWEEP",
            "root": str(repo_path),
            "paths": list(result.paths),
            "truncated": result.truncated,
            "errors": list(result.errors),
        }
    )
    if result.truncated or result.errors:
        raise typer.Exit(code=1)


@cycle_app.command("run")
def run_command(
    start: int = typer.Option(0, "--start", help="Initial integer state."),
    increment: int = typer.Option(1, "--increment", help="Deterministic step applied per cycle."),
    max_cycles: int = typer.Option(5, "--max-cycles", min=1, max=10_000),
    stop_at: int | None = typer.Option(
        None,
        "--stop-at",
        help="Stop before the next step once the current state reaches this value.",
    ),
) -> None:
    """Run a bounded deterministic counter cycle."""
    stop_when = (lambda state: state >= stop_at) if stop_at is not None else None
    result = run_cycle(
        lambda state, _: state + increment,
        start,
        max_cycles=max_cycles,
        stop_when=stop_when,
    )
    _emit(
        {
            "operation": "CYCLE",
            "state": result.state,
            "iterations": result.iterations,
            "stopped_early": result.stopped_early,
            "max_cycles": max_cycles,
        }
    )


@cycle_app.command("recycle")
def recycle_command(
    key: str = typer.Option(..., "--key", help="Evidence key in the caller-managed cache."),
    candidate_json: str = typer.Option(
        ...,
        "--candidate-json",
        help="JSON evidence candidate; it is cached only when passed is exactly true.",
    ),
    cache_json: str = typer.Option(
        "{}",
        "--cache-json",
        help="Existing JSON object cache returned by a previous invocation.",
    ),
) -> None:
    """Reuse only validated evidence and return the updated caller-managed cache."""
    try:
        cache = json.loads(cache_json)
        candidate = json.loads(candidate_json)
    except json.JSONDecodeError as exc:
        raise typer.BadParameter("cache and candidate values must be valid JSON") from exc
    if not isinstance(cache, dict):
        raise typer.BadParameter("cache-json must decode to a JSON object")
    if not key.strip():
        raise typer.BadParameter("key must not be empty")

    def is_valid(value: Any) -> bool:
        return isinstance(value, dict) and value.get("passed") is True

    value, reused = recycle_validated(
        cache,
        key,
        lambda: candidate,
        validate=is_valid,
    )
    _emit(
        {
            "operation": "RECYCLE",
            "key": key,
            "value": value,
            "reused": reused,
            "accepted": is_valid(value),
            "cache": cache,
        }
    )
    if not is_valid(value):
        raise typer.Exit(code=1)
