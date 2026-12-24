from __future__ import annotations

import importlib
import json
from io import BytesIO
from urllib.error import HTTPError

import pytest

from repoforge.model_lifecycle import (
    PROVIDERS,
    build_snapshot,
    compare_expected_models,
    parse_catalog,
    scan_provider,
    save_snapshot,
)


def test_provider_registry_has_only_fixed_https_catalogs_except_local_ollama():
    for name, spec in PROVIDERS.items():
        if name == "ollama":
            assert spec["url"].startswith("http://127.0.0.1/")
        else:
            assert spec["url"].startswith("https://")


@pytest.mark.parametrize("provider,payload,expected", [
    ("openai", {"data": [{"id": "gpt-example", "owned_by": "openai"}]}, "gpt-example"),
    ("anthropic", {"data": [{"id": "claude-example", "display_name": "Claude Example"}]}, "claude-example"),
    ("gemini", {"models": [{"name": "models/gemini-example"}]}, "models/gemini-example"),
    ("ollama", {"models": [{"name": "qwen-local:latest"}]}, "qwen-local:latest"),
])
def test_catalog_parser_keeps_exact_ids(provider, payload, expected):
    rows = parse_catalog(provider, payload)
    assert [row["model_id"] for row in rows] == [expected]


def test_parser_rejects_unknown_or_malformed_catalogs():
    with pytest.raises(ValueError):
        parse_catalog("unknown", {"data": []})
    with pytest.raises(ValueError):
        parse_catalog("openai", {"unexpected": []})


def test_missing_credentials_are_reported_without_network(monkeypatch):
    def should_not_call(*args, **kwargs):
        raise AssertionError("network should not be called")
    monitor_module = importlib.import_module("repoforge.model_lifecycle")
    monkeypatch.setattr(monitor_module, "urlopen", should_not_call)
    result = scan_provider("openai", environ={})
    assert result["status"] == "credentials_missing"
    assert result["models"] == []


def test_provider_403_is_access_restricted_and_response_body_is_not_logged(monkeypatch):
    def denied(*args, **kwargs):
        raise HTTPError("https://provider.invalid/models", 403, "denied", hdrs=None, fp=BytesIO(b"secret"))
    monitor_module = importlib.import_module("repoforge.model_lifecycle")
    monkeypatch.setattr(monitor_module, "urlopen", denied)
    result = scan_provider("openai", environ={"OPENAI_API_KEY": "top-secret"})
    assert result["status"] == "access_restricted"
    assert "top-secret" not in json.dumps(result)
    assert "secret" not in json.dumps(result)


def test_provider_404_is_endpoint_failure_not_model_retirement(monkeypatch):
    def missing(*args, **kwargs):
        raise HTTPError("https://provider.invalid/models", 404, "missing", hdrs=None, fp=BytesIO())
    monitor_module = importlib.import_module("repoforge.model_lifecycle")
    monkeypatch.setattr(monitor_module, "urlopen", missing)
    result = scan_provider("openai", environ={"OPENAI_API_KEY": "test"})
    assert result["status"] == "catalog_endpoint_not_found"


def test_catalog_absence_does_not_claim_retirement():
    scan = {"models": [{"model_id": "model-a"}]}
    result = compare_expected_models(scan, ["model-a", "model-b"])
    assert result == [
        {"model_id": "model-a", "status": "catalog_present"},
        {"model_id": "model-b", "status": "not_listed"},
    ]


def test_snapshot_writer_is_atomic_and_versioned(tmp_path):
    path = tmp_path / "snapshot.json"
    snapshot = build_snapshot(["openai"], environ={})
    save_snapshot(path, snapshot)
    assert json.loads(path.read_text())["schema_version"] == 1
    assert not path.with_name("snapshot.json.tmp").exists()

def test_lifecycle_notice_requires_official_source_and_explicit_date(tmp_path):
    from repoforge.model_lifecycle import load_notices
    path = tmp_path / "notices.json"
    path.write_text(json.dumps({"schema_version": 1, "notices": [{
        "provider": "openai", "model_id": "old-model", "status": "deprecated",
        "shutdown_date": "2026-12-31", "source_url": "https://evil.example/deprecations"
    }]}))
    with pytest.raises(ValueError, match="official HTTPS"):
        load_notices(path)


def test_lifecycle_notice_marks_past_date_unverified_without_auto_migration():
    from repoforge.model_lifecycle import apply_lifecycle_notices
    snapshot = {"providers": [{"provider": "openai", "models": [
        {"model_id": "old-model"}, {"model_id": "current-model"}
    ]}]}
    notices = [{
        "provider": "openai", "model_id": "old-model", "status": "deprecated",
        "announced_at": "2026-01-01", "shutdown_date": "2026-02-01",
        "replacement_model_id": "new-model",
        "source_url": "https://developers.openai.com/api/docs/deprecations"
    }]
    result = apply_lifecycle_notices(snapshot, notices, today="2026-12-24")
    old = result["providers"][0]["models"][0]["lifecycle"]
    assert old["status"] == "shutdown_date_passed_unverified"
    assert old["replacement_model_id"] == "new-model"
    assert "model_id" not in old
    assert result["providers"][0]["models"][1]["lifecycle"]["status"] == "no_notice_recorded"


class FakeCatalogResponse:
    status = 200

    def __init__(self, payload):
        self.payload = payload

    def read(self, _limit):
        return json.dumps(self.payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def test_gemini_catalog_scan_follows_page_tokens(monkeypatch):
    module = importlib.import_module("repoforge.model_lifecycle")
    urls = []
    pages = [
        {{"models": [{{"name": "models/gemini-a"}}], "nextPageToken": "next-page"}},
        {{"models": [{{"name": "models/gemini-b"}}]}},
    ]

    def fake_urlopen(request, timeout):
        urls.append(request.full_url)
        return FakeCatalogResponse(pages[len(urls) - 1])

    monkeypatch.setattr(module, "urlopen", fake_urlopen)
    result = scan_provider("gemini", environ={{"GEMINI_API_KEY": "test-key"}})
    assert result["status"] == "catalog_reachable"
    assert result["pagination_complete"] is True
    assert result["pages_read"] == 2
    assert [row["model_id"] for row in result["models"]] == [
        "models/gemini-a", "models/gemini-b"
    ]
    assert "pageToken=next-page" in urls[1]


def test_anthropic_catalog_scan_follows_after_id_cursor(monkeypatch):
    module = importlib.import_module("repoforge.model_lifecycle")
    urls = []
    pages = [
        {{"data": [{{"id": "claude-a"}}], "has_more": True, "last_id": "claude-a"}},
        {{"data": [{{"id": "claude-b"}}], "has_more": False}},
    ]

    def fake_urlopen(request, timeout):
        urls.append(request.full_url)
        return FakeCatalogResponse(pages[len(urls) - 1])

    monkeypatch.setattr(module, "urlopen", fake_urlopen)
    result = scan_provider("anthropic", environ={{"ANTHROPIC_API_KEY": "test-key"}})
    assert result["pagination_complete"] is True
    assert result["pages_read"] == 2
    assert [row["model_id"] for row in result["models"]] == ["claude-a", "claude-b"]
    assert "after_id=claude-a" in urls[1]

