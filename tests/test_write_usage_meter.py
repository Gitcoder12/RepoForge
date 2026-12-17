"""Tests for sanitized Model Lab usage reports; no live credentials or network."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "write_usage_meter.py"
SPEC = importlib.util.spec_from_file_location("repoforge_write_usage_meter", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
usage_report = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(usage_report)


def _invoke(monkeypatch, results: Path, output: Path) -> int:
    monkeypatch.setattr(
        sys,
        "argv",
        ["write_usage_meter.py", "--results", str(results), "--output", str(output)],
    )
    return usage_report.main()


def test_usage_report_sanitizes_quota_events_and_credentials(tmp_path, monkeypatch):
    results = tmp_path / "model-lab.json"
    output = tmp_path / "usage-meter.json"
    results.write_text(
        json.dumps(
            {
                "results": [
                    {
                        "provider": "openrouter",
                        "model": "mistralai/mistral-small-4",
                        "status": "partial_error",
                        "passed": 2,
                        "failed": 0,
                        "errors": 1,
                        "average_latency_ms": 12.5,
                        "cases": [
                            {
                                "case_id": "quota_case",
                                "detail": "ProviderRateLimitError: HTTP 402 quota exhausted",
                            }
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-secret-never-output")
    monkeypatch.setattr(
        usage_report,
        "openrouter_key_snapshot",
        lambda key: {"status": "available", "limit_remaining": 2.5},
    )

    assert _invoke(monkeypatch, results, output) == 0
    raw = output.read_text(encoding="utf-8")
    payload = json.loads(raw)
    row = payload["models"][0]
    assert payload["source_report_status"] == "loaded"
    assert row["limit_hit_detected"] is True
    assert row["limit_error_cases"] == ["quota_case"]
    assert row["average_latency_ms"] == 12.5
    assert "test-secret-never-output" not in raw


def test_usage_report_marks_malformed_input_instead_of_silent_empty_success(tmp_path, monkeypatch):
    results = tmp_path / "broken.json"
    output = tmp_path / "usage-meter.json"
    results.write_text("{not-json", encoding="utf-8")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(
        usage_report,
        "openrouter_key_snapshot",
        lambda key: {"status": "missing_credential"},
    )

    assert _invoke(monkeypatch, results, output) == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["source_report_status"] == "unreadable"
    assert payload["models"] == []


def test_usage_report_rejects_boolean_negative_and_nonfinite_metrics():
    assert usage_report._safe_count(True) == 0
    assert usage_report._safe_count(-1) == 0
    assert usage_report._safe_count(3) == 3
    assert usage_report._safe_latency(True) is None
    assert usage_report._safe_latency(float("nan")) is None
    assert usage_report._safe_latency(float("inf")) is None
    assert usage_report._safe_latency(-0.1) is None
    assert usage_report._safe_latency(12.5) == 12.5
