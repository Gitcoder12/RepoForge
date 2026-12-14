from __future__ import annotations

import json

from typer.testing import CliRunner

from repoforge.cli import app


def test_models_command_searches_exact_discovery_catalog(monkeypatch, tmp_path):
    records = [
        {
            "provider": "openrouter",
            "model_id": "qwen/qwen-coder",
            "name": "Qwen Coder",
            "modalities": ["text"],
            "context_length": 128000,
            "status": "discovered",
            "enabled": False,
            "catalog_only": False,
            "source": "openrouter",
            "discovered_at": "2026-12-07T00:00:00Z",
        },
        {
            "provider": "huggingface",
            "model_id": "org/vision-model",
            "name": "Vision Model",
            "status": "discovered",
            "enabled": False,
            "catalog_only": True,
            "source": "huggingface",
        },
    ]
    monkeypatch.setattr("repoforge.model_discovery.load_catalog", lambda path: records)
    catalog = tmp_path / "catalog.json"

    result = CliRunner().invoke(
        app,
        ["models", "--catalog", str(catalog), "--query", "qwen"],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["total"] == 1
    assert payload["models"][0]["model_id"] == "qwen/qwen-coder"
    assert payload["models"][0]["enabled"] is False


def test_models_command_filters_by_provider_and_limits_results(monkeypatch, tmp_path):
    records = [
        {
            "provider": "openrouter",
            "model_id": "provider/model-a",
            "name": "Model A",
            "status": "discovered",
            "enabled": False,
        },
        {
            "provider": "openrouter",
            "model_id": "provider/model-b",
            "name": "Model B",
            "status": "discovered",
            "enabled": False,
        },
        {
            "provider": "huggingface",
            "model_id": "org/model-c",
            "name": "Model C",
            "status": "discovered",
            "enabled": False,
        },
    ]
    monkeypatch.setattr("repoforge.model_discovery.load_catalog", lambda path: records)

    result = CliRunner().invoke(
        app,
        [
            "models",
            "--catalog",
            str(tmp_path / "catalog.json"),
            "--provider",
            "OPENROUTER",
            "--limit",
            "1",
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["total"] == 2
    assert payload["shown"] == 1
    assert payload["models"][0]["provider"] == "openrouter"


def test_models_command_reports_empty_catalog(monkeypatch, tmp_path):
    monkeypatch.setattr("repoforge.model_discovery.load_catalog", lambda path: [])

    result = CliRunner().invoke(
        app,
        ["models", "--catalog", str(tmp_path / "empty.json")],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["total"] == 0
    assert payload["models"] == []
