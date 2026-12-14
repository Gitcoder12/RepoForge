from __future__ import annotations

import json
from threading import Barrier

import pytest

import repoforge.model_discovery as discovery


def test_openrouter_parser_deduplicates_and_marks_candidates_inactive():
    rows = discovery.parse_openrouter_catalog(
        {
            "data": [
                {
                    "id": "vendor/model-x",
                    "name": "Model X",
                    "context_length": 128000,
                    "architecture": {"input_modalities": ["text", "image"]},
                },
                {"id": "vendor/model-x", "name": "Model X"},
                {"id": "bad model id"},
                None,
            ]
        },
        discovered_at="2026-12-07T00:00:00+00:00",
    )
    assert len(rows) == 1
    assert rows[0]["provider"] == "openrouter"
    assert rows[0]["enabled"] is False
    assert rows[0]["catalog_only"] is False
    assert rows[0]["context_length"] == 128000
    assert rows[0]["model_url"] == "https://openrouter.ai/vendor/model-x"
    assert rows[0]["provider_docs_url"] == "https://openrouter.ai/docs"


def test_huggingface_parser_only_keeps_text_generation_and_is_catalog_only():
    rows = discovery.parse_huggingface_catalog(
        [
            {
                "modelId": "org/text-model",
                "pipeline_tag": "text-generation",
                "downloads": 42,
                "createdAt": "2026-12-06T00:00:00Z",
            },
            {"modelId": "org/image-model", "pipeline_tag": "text-to-image"},
            {"modelId": "org/other", "pipeline_tag": None},
        ],
        discovered_at="2026-12-07T00:00:00+00:00",
    )
    assert [row["model_id"] for row in rows] == ["org/text-model"]
    assert rows[0]["catalog_only"] is True
    assert rows[0]["enabled"] is False
    assert rows[0]["model_url"] == "https://huggingface.co/org/text-model"
    assert rows[0]["provider_docs_url"] == "https://huggingface.co/docs"


def test_model_page_url_rejects_untrusted_path_segments():
    assert discovery._model_page_url("openrouter", "../other/model") is None
    assert discovery._model_page_url("unknown", "org/model") is None


def test_parser_rejects_invalid_catalog_shapes():
    with pytest.raises(ValueError):
        discovery.parse_openrouter_catalog([], discovered_at="now")
    with pytest.raises(ValueError):
        discovery.parse_huggingface_catalog({}, discovered_at="now")


def test_merge_is_idempotent_and_preserves_operator_decisions():
    existing = [
        {
            "provider": "openrouter",
            "model_id": "vendor/model",
            "status": "blocked",
            "enabled": False,
            "operator_note": "reviewed",
        }
    ]
    incoming = [
        {
            "provider": "openrouter",
            "model_id": "vendor/model",
            "status": "discovered",
            "enabled": False,
            "name": "Updated",
        },
        {
            "provider": "openrouter",
            "model_id": "vendor/new",
            "status": "discovered",
            "enabled": False,
        },
    ]
    merged = discovery.merge_catalog(existing, incoming)
    assert len(merged) == 2
    old = next(row for row in merged if row["model_id"] == "vendor/model")
    assert old["status"] == "blocked"
    assert old["enabled"] is False
    assert old["operator_note"] == "reviewed"
    assert old["name"] == "Updated"
    assert discovery.merge_catalog(merged, incoming) == merged


def test_catalog_persistence_is_versioned_and_atomic(tmp_path):
    path = tmp_path / "models.json"
    rows = [{"provider": "openrouter", "model_id": "x"}]
    discovery.save_catalog(path, rows)
    assert discovery.load_catalog(path) == rows
    assert json.loads(path.read_text())["schema_version"] == 1
    assert not path.with_name(path.name + ".tmp").exists()


def test_existing_invalid_schema_fails_closed(tmp_path):
    path = tmp_path / "models.json"
    path.write_text('{"schema_version": 99, "models": []}')
    with pytest.raises(ValueError, match="unsupported"):
        discovery.load_catalog(path)


def test_independent_catalog_fetches_run_concurrently(monkeypatch):
    barrier = Barrier(2)

    def fake_fetch(url, *, timeout):
        barrier.wait(timeout=2)
        if url == discovery.OPENROUTER_MODELS_URL:
            return {"data": [{"id": "open/model"}]}
        return [{"modelId": "hf/model", "pipeline_tag": "text-generation"}]

    monkeypatch.setattr(discovery, "fetch_json", fake_fetch)
    rows = discovery.discover_models(timeout=3)
    assert {row["provider"] for row in rows} == {"openrouter", "huggingface"}
