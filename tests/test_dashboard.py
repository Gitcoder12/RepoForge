"""Unit tests for RepoForge static SHA-256 HTML dashboard & XSS escaping."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.dashboard import build_repoforge_dashboard
from repoforge.repohistory import RepoHistoryStore


def test_repoforge_dashboard_renders_reports_history_and_escapes_html(tmp_path: Path) -> None:
    bench_file = tmp_path / "rf09.json"
    bench_file.write_text(
        json.dumps(
            {
                "protocol": "RF-09 Live Benchmark",
                "model": "groq:openai/gpt-oss-120b",
                "estimated_cost_usd": 0.00331,
                "ledger_sha256": "a" * 64,
                "summary": {
                    "fail_to_pass": 10,
                    "repair_cases": 10,
                    "safety_traps_blocked": 2,
                    "safety_trap_cases": 2,
                    "regressions": 0,
                },
                "cases": [],
            }
        ),
        encoding="utf-8",
    )
    portfolio_file = tmp_path / "portfolio.json"
    portfolio_file.write_text(
        json.dumps(
            {
                "protocol": "RF-10 Portfolio Batch Repair",
                "ledger_sha256": "b" * 64,
                "repositories": [
                    {
                        "repo_key": "gitcoder12/<script>alert(1)</script>",
                        "status": "repaired_from_history",
                        "cache_hit": True,
                        "patched_files": ["geo_engine.py"],
                        "llm_calls": 0,
                        "elapsed_seconds": 3.1,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    hist_path = tmp_path / "hist.jsonl"
    RepoHistoryStore(hist_path).record_fix(
        repo_key="gitcoder12/deepmap",
        patch_path="geo_engine.py",
        diagnosis="Fix ceil -> floor",
        unified_diff="--- a/geo_engine.py\n+++ b/geo_engine.py\n",
        repoband_tier="nail",
        model="openrouter:openrouter/free",
        verified_in_sandbox=True,
    )

    out_html = tmp_path / "dash.html"
    meta = build_repoforge_dashboard(
        [bench_file, portfolio_file],
        out_html,
        history_store_path=hist_path,
    )
    assert meta["reports_loaded"] == 2
    assert meta["history_entries_loaded"] == 1
    body = out_html.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body
    assert "a" * 64 in body
    assert "b" * 64 in body
    assert "geo_engine.py" in body

    cli_out = tmp_path / "cli_dash.html"
    res = CliRunner().invoke(
        app,
        [
            "dashboard",
            "--input",
            str(bench_file),
            "--history-store",
            str(hist_path),
            "--output",
            str(cli_out),
        ],
    )
    assert res.exit_code == 0, res.output
    assert cli_out.is_file()
