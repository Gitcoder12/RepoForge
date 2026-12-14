"""Bounded iteration primitives for repository engineering.

The helpers make strategy rotation, goal-centred ranking, repository sweeps,
bounded cycles, and validated evidence reuse explicit and testable.
"""

from __future__ import annotations

import os
import re
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Generic, TypeVar

T = TypeVar("T")
S = TypeVar("S")


class StrategyRotator:
    """Deterministic round-robin strategy selection."""

    def __init__(self, strategies: list[str] | tuple[str, ...]) -> None:
        values = tuple(strategies)
        if not values or any(not isinstance(item, str) or not item.strip() for item in values):
            raise ValueError("strategies must contain non-empty names")
        if len(set(values)) != len(values):
            raise ValueError("strategy names must be unique")
        self._strategies = values
        self._index = 0

    def next(self) -> str:
        selected = self._strategies[self._index]
        self._index = (self._index + 1) % len(self._strategies)
        return selected

    def reset(self) -> None:
        self._index = 0


def revolve_by_goal(
    items: list[T] | tuple[T, ...],
    goal: str,
    *,
    text_of: Callable[[T], str],
) -> tuple[T, ...]:
    """Rank items by transparent case-insensitive token overlap with a goal."""
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("goal must be non-empty text")
    goal_terms = set(re.findall(r"[a-zA-Z_][a-zA-Z0-9_]+", goal.casefold()))
    if "route" in goal_terms:
        goal_terms.add("router")
    if "router" in goal_terms:
        goal_terms.add("route")
    indexed = list(enumerate(items))

    return tuple(
        item
        for _, item in sorted(
            indexed,
            key=lambda pair: (
                -len(
                    goal_terms
                    & set(re.findall(r"[a-zA-Z_][a-zA-Z0-9_]+", text_of(pair[1]).casefold()))
                ),
                pair[0],
            ),
        )
    )


@dataclass(frozen=True)
class SweepResult:
    paths: tuple[str, ...]
    truncated: bool
    errors: tuple[str, ...]


def sweep_repository(
    root: str | Path,
    *,
    max_files: int = 20_000,
    skip_dirs: set[str] | frozenset[str] = frozenset({".git", ".venv", "venv", "node_modules"}),
) -> SweepResult:
    """Return a sorted, bounded file inventory without following symlinks."""
    if isinstance(max_files, bool) or not isinstance(max_files, int) or max_files < 1:
        raise ValueError("max_files must be a positive integer")
    base = Path(root).expanduser().resolve()
    if not base.is_dir():
        raise ValueError(f"repository path must be an existing directory: {root}")
    paths: list[str] = []
    errors: list[str] = []
    truncated = False

    def onerror(error: OSError) -> None:
        errors.append(f"{type(error).__name__}: {error}")

    for current, directories, filenames in os.walk(
        base, topdown=True, followlinks=False, onerror=onerror
    ):
        current_path = Path(current)
        directories[:] = sorted(
            name
            for name in directories
            if name not in skip_dirs and not (current_path / name).is_symlink()
        )
        for filename in sorted(filenames):
            candidate = current_path / filename
            if candidate.is_symlink() or not candidate.is_file():
                continue
            try:
                relative = candidate.relative_to(base).as_posix()
            except ValueError:
                continue
            paths.append(relative)
            if len(paths) > max_files:
                paths.pop()
                truncated = True
                return SweepResult(tuple(sorted(paths)), truncated, tuple(errors))
    return SweepResult(tuple(sorted(paths)), truncated, tuple(errors))


@dataclass(frozen=True)
class CycleResult(Generic[S]):
    state: S
    iterations: int
    stopped_early: bool


def run_cycle(
    operation: Callable[[S, int], S],
    initial_state: S,
    *,
    max_cycles: int,
    stop_when: Callable[[S], bool] | None = None,
) -> CycleResult[S]:
    """Run a bounded feedback cycle; there is no unbounded retry mode."""
    if isinstance(max_cycles, bool) or not isinstance(max_cycles, int) or max_cycles < 1:
        raise ValueError("max_cycles must be a positive integer")
    state = initial_state
    iterations = 0
    while iterations < max_cycles:
        if stop_when is not None and stop_when(state):
            return CycleResult(state, iterations, True)
        state = operation(state, iterations)
        iterations += 1
    return CycleResult(state, iterations, bool(stop_when is not None and stop_when(state)))


def recycle_validated(
    cache: dict[str, T],
    key: str,
    compute: Callable[[], T],
    *,
    validate: Callable[[T], bool],
) -> tuple[T, bool]:
    """Return cached evidence only after validation; never retain invalid results."""
    if not isinstance(key, str) or not key:
        raise ValueError("cache key must be a non-empty string")
    if key in cache:
        cached = deepcopy(cache[key])
        if validate(cached):
            return cached, True
        cache.pop(key, None)
    result = compute()
    if validate(result):
        cache[key] = deepcopy(result)
    return result, False
