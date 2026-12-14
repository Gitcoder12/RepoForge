"""Bounded performance primitives for repeated RepoForge operations."""

from __future__ import annotations

from functools import lru_cache
from re import compile as re_compile


_TOKEN_PATTERN = re_compile(r"[a-zA-Z_][a-zA-Z0-9_]+")


@lru_cache(maxsize=16_384)
def tokenize(text: str) -> frozenset[str]:
    """Cache immutable normalized tokens for repeated path/symbol ranking."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    return frozenset(_TOKEN_PATTERN.findall(text.casefold()))


def token_cache_info() -> dict[str, int]:
    """Return cache hit/miss and memory-bound telemetry."""
    info = tokenize.cache_info()
    return {
        "hits": info.hits,
        "misses": info.misses,
        "maxsize": info.maxsize or 0,
        "current_size": info.currsize,
    }


def clear_token_cache() -> None:
    """Clear tokenized metadata between isolated benchmarks."""
    tokenize.cache_clear()
