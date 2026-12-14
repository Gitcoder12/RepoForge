from __future__ import annotations

import pytest

from repoforge.performance import clear_token_cache, token_cache_info, tokenize


def test_tokenize_is_case_insensitive_and_cached() -> None:
    clear_token_cache()
    first = tokenize("Security Scanner Route")
    second = tokenize("Security Scanner Route")
    assert first == frozenset({"security", "scanner", "route"})
    assert second is first
    info = token_cache_info()
    assert info["misses"] == 1
    assert info["hits"] == 1
    assert info["maxsize"] == 16_384


def test_tokenize_rejects_non_text() -> None:
    with pytest.raises(TypeError, match="text must be a string"):
        tokenize(42)  # type: ignore[arg-type]


def test_token_cache_is_bounded() -> None:
    clear_token_cache()
    for index in range(16_500):
        tokenize(f"module_{index}")
    info = token_cache_info()
    assert info["current_size"] == info["maxsize"] == 16_384
