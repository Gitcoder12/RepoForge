"""Write a safe per-model result and OpenRouter key-budget snapshot."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path

from repoforge.usage_meter import openrouter_key_snapshot


def _safe_count(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return 0


def _safe_latency(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results_payload = {}
    source_report_status = "missing"
    if args.results.exists():
        try:
            results_payload = json.loads(args.results.read_text(encoding="utf-8"))
            source_report_status = "loaded"
        except (OSError, json.JSONDecodeError):
            source_report_status = "unreadable"

    if not isinstance(results_payload, dict):
        results_payload = {}
        source_report_status = "invalid_shape"
    raw_results = results_payload.get("results", [])
    if not isinstance(raw_results, list):
        raw_results = []
        source_report_status = "invalid_results"

    key_status = openrouter_key_snapshot(os.getenv("OPENROUTER_API_KEY", "").strip())
    model_rows = []
    for result in raw_results:
        if not isinstance(result, dict):
            continue
        cases = result.get("cases", [])
        if not isinstance(cases, list):
            cases = []
        limit_errors = [
            case
            for case in cases
            if isinstance(case, dict)
            and (
                "RateLimit" in str(case.get("detail", ""))
                or "quota" in str(case.get("detail", "")).lower()
                or "HTTP 402" in str(case.get("detail", ""))
                or "HTTP 429" in str(case.get("detail", ""))
            )
        ]
        provider = result.get("provider")
        model = result.get("model")
        evaluation_status = result.get("status", "not_run")
        model_rows.append(
            {
                "provider": provider if isinstance(provider, str) else None,
                "model": model if isinstance(model, str) else None,
                "evaluation_status": (
                    evaluation_status if isinstance(evaluation_status, str) else "not_run"
                ),
                "passed": _safe_count(result.get("passed", 0)),
                "failed": _safe_count(result.get("failed", 0)),
                "errors": _safe_count(result.get("errors", 0)),
                "average_latency_ms": _safe_latency(result.get("average_latency_ms")),
                "limit_hit_detected": bool(limit_errors),
                "limit_error_cases": [
                    case["case_id"]
                    for case in limit_errors
                    if isinstance(case.get("case_id"), str)
                ],
            }
        )

    report = {
        "schema_version": 1,
        "source_report_status": source_report_status,
        "key_provider": "openrouter",
        "key_budget": key_status,
        "models": model_rows,
        "notes": [
            "OpenRouter key metadata is an aggregate key/account budget, not a per-model quota.",
            "Per-model rows show evaluation errors and detectable 402/429 quota events.",
            "Direct-provider quota balances are not inferred from OpenRouter metadata.",
            "No API key, authorization header, or raw provider error body is written to this file.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "key_budget_status": key_status.get("status"),
                "limit_remaining": key_status.get("limit_remaining"),
                "models_reported": len(model_rows),
                "output": str(args.output),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
