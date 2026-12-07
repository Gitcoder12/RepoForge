from __future__ import annotations

import json

import pytest

from repoforge.favorites import FavoritesStore


def test_add_list_and_filter_favourites(tmp_path):
    store = FavoritesStore(tmp_path / "saved")
    store.add("model", "openai:gpt-6", label="Main model", tags=["coding", "fast"])
    store.add("repo", "https://github.com/Gitcoder12/ARK", tags=["own"])
    assert len(store.list()) == 2
    assert store.list(kind="model")[0]["label"] == "Main model"
    assert store.list(tag="own")[0]["kind"] == "repo"


def test_duplicate_add_updates_existing_item(tmp_path):
    store = FavoritesStore(tmp_path / "saved")
    first = store.add("model", "OpenAI:GPT-6", label="Old")
    second = store.add("model", "openai:gpt-6", label="New")
    assert first["id"] == second["id"]
    assert len(store.list()) == 1
    assert store.list()[0]["label"] == "New"


def test_remove_is_idempotent_and_type_scoped(tmp_path):
    store = FavoritesStore(tmp_path / "saved")
    store.add("model", "org/project")
    assert store.remove("model", "org/project") is True
    assert store.remove("model", "org/project") is False
    assert store.list() == []


def test_invalid_kind_and_empty_target_are_rejected(tmp_path):
    store = FavoritesStore(tmp_path / "saved")
    with pytest.raises(ValueError):
        store.add("provider", "x:y")
    with pytest.raises(ValueError):
        store.add("repo", " ")


def test_store_is_valid_json_and_never_contains_api_keys(tmp_path):
    store = FavoritesStore(tmp_path / "saved")
    store.add("model", "ollama:llama3.2", note="Use local model")
    payload = json.loads(store.path.read_text(encoding="utf-8"))
    assert payload["items"][0]["target"] == "ollama:llama3.2"
    assert "api_key" not in payload["items"][0]


def test_note_redacts_credential_assignments(tmp_path):
    store = FavoritesStore(tmp_path / "saved")
    store.add("model", "provider:model", note="api_key=super-secret token: abc123")
    saved = store.list()[0]["note"]
    assert "super-secret" not in saved
    assert "abc123" not in saved
    assert "[REDACTED]" in saved
