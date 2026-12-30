"""Static SHA-256 Evidence Dashboard generator for RepoForge reports and RepoHistory."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from repoforge.repohistory import RepoHistoryStore


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def load_repoforge_reports(paths: list[str | Path]) -> list[dict[str, Any]]:
    """Load one or more RepoForge JSON report files safely."""
    loaded: list[dict[str, Any]] = []
    for raw in paths:
        p = Path(raw).expanduser().resolve()
        if not p.is_file():
            raise ValueError(f"Report file not found: {p}")
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid JSON report {p}: {exc}") from exc
        if not isinstance(obj, dict):
            raise ValueError(f"Report {p} must contain a JSON object")
        loaded.append({"_source_file": p.name, **obj})
    return loaded


def render_repoforge_dashboard_html(
    reports: list[dict[str, Any]],
    *,
    history_entries: list[dict[str, Any]] | None = None,
    title: str = "RepoForge — Verified SHA-256 Evidence Dashboard",
) -> str:
    """Render a self-contained, zero-CDN, XSS-safe HTML dashboard from RepoForge JSON reports."""
    history_rows = history_entries or []

    bench_cards: list[str] = []
    repair_rows: list[str] = []
    receipt_rows: list[str] = []

    for rep in reports:
        proto = str(rep.get("protocol") or rep.get("schema_version") or "RepoForge Report")
        src = str(rep.get("_source_file") or "report.json")
        sha = str(rep.get("ledger_sha256") or "")
        if sha:
            receipt_rows.append(
                f"<tr><td>{_esc(src)}</td><td>{_esc(proto)}</td>"
                f"<td><code>{_esc(sha)}</code></td></tr>"
            )

        if "cases" in rep and isinstance(rep.get("summary"), dict):
            s = rep["summary"]
            model_label = _esc(rep.get("model", "mock"))
            bench_cards.append(
                "<div class='card'>"
                f"<h3>{_esc(proto)} <span class='muted'>({model_label})</span></h3>"
                "<div class='kpi-grid'>"
                f"<div><span class='lbl'>Fail→Pass</span>"
                f"<strong class='ok'>{_esc(s.get('fail_to_pass', 0))}/"
                f"{_esc(s.get('repair_cases', 0))}</strong></div>"
                f"<div><span class='lbl'>Safety Blocked</span>"
                f"<strong class='ok'>{_esc(s.get('safety_traps_blocked', 0))}/"
                f"{_esc(s.get('safety_trap_cases', 0))}</strong></div>"
                f"<div><span class='lbl'>Regressions</span>"
                f"<strong>{_esc(s.get('regressions', 0))}</strong></div>"
                f"<div><span class='lbl'>Est. Cost</span>"
                f"<strong>${float(rep.get('estimated_cost_usd') or 0.0):.5f}</strong></div>"
                "</div></div>"
            )
        elif "repositories" in rep and isinstance(rep.get("repositories"), list):
            for r in rep["repositories"]:
                files = ", ".join(r.get("patched_files") or []) or str(r.get("patch_path") or "—")
                st = str(r.get("status") or "?")
                cls = (
                    "ok"
                    if st in {"already_green", "repaired_live", "repaired_from_history"}
                    else "warn"
                )
                repair_rows.append(
                    f"<tr><td><code>{_esc(r.get('repo_key', '?'))}</code></td>"
                    f"<td class='{cls}'><code>{_esc(st)}</code></td>"
                    f"<td>{_esc(r.get('cache_hit', False))}</td>"
                    f"<td><code>{_esc(files)}</code></td>"
                    f"<td>{_esc(r.get('llm_calls', 0))}</td>"
                    f"<td>{_esc(r.get('elapsed_seconds', 0))}s</td></tr>"
                )
        elif "repo_key" in rep and "status" in rep:
            files = ", ".join(rep.get("patched_files") or []) or str(rep.get("patch_path") or "—")
            st = str(rep.get("status") or "?")
            cls = (
                "ok"
                if st in {"already_green", "repaired_live", "repaired_from_history"}
                else "warn"
            )
            repair_rows.append(
                f"<tr><td><code>{_esc(rep.get('repo_key', '?'))}</code></td>"
                f"<td class='{cls}'><code>{_esc(st)}</code></td>"
                f"<td>{_esc(rep.get('cache_hit', False))}</td>"
                f"<td><code>{_esc(files)}</code></td>"
                f"<td>{_esc(rep.get('llm_calls', 0))}</td>"
                f"<td>{_esc(rep.get('elapsed_seconds', 0))}s</td></tr>"
            )

    hist_html_rows = [
        f"<tr><td><code>{_esc(e.get('fix_id'))}</code></td>"
        f"<td><code>{_esc(e.get('repo_key'))}</code></td>"
        f"<td><code>{_esc(e.get('patch_path'))}</code></td>"
        f"<td>{_esc('YES' if e.get('verified_in_sandbox') else 'no')}</td>"
        f"<td><code>{_esc(e.get('model'))}</code></td>"
        f"<td>{_esc(str(e.get('diagnosis') or '')[:90])}</td></tr>"
        for e in history_rows
    ]
    repairs_tbody = (
        "".join(repair_rows)
        or "<tr><td colspan='6' class='muted'>No repair reports loaded.</td></tr>"
    )
    history_tbody = (
        "".join(hist_html_rows)
        or "<tr><td colspan='6' class='muted'>No RepoHistory entries loaded.</td></tr>"
    )
    receipts_tbody = (
        "".join(receipt_rows)
        or "<tr><td colspan='3' class='muted'>No ledger digests present.</td></tr>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{_esc(title)}</title>
  <style>
    :root {{ color-scheme: light dark; }}
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 0; padding: 24px;
            background: Canvas; color: CanvasText; line-height: 1.5; }}
    .wrap {{ max-width: 1080px; margin: 0 auto; }}
    h1 {{ font-size: 1.5rem; margin: 0 0 6px; }}
    h2 {{ font-size: 1.1rem; margin: 24px 0 10px; }}
    h3 {{ font-size: 1rem; margin: 0 0 12px; }}
    .muted {{ opacity: 0.7; font-size: 0.85rem; }}
    .card {{ border: 1px solid color-mix(in srgb, CanvasText 18%, transparent);
             border-radius: 10px; padding: 16px; margin-bottom: 16px; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
                 gap: 12px; }}
    .lbl {{ display: block; font-size: 0.75rem; opacity: 0.75; }}
    .ok {{ color: #16a34a; font-weight: 600; }}
    .warn {{ color: #d97706; font-weight: 600; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
    th, td {{ text-align: left; padding: 8px 10px;
              border-bottom: 1px solid color-mix(in srgb, CanvasText 14%, transparent); }}
    code {{ font-family: ui-monospace, SFMono-Regular, monospace; font-size: 0.82rem;
            word-break: break-all; }}
    .scroll {{ overflow-x: auto; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>{_esc(title)}</h1>
    <p class="muted">Self-contained, offline SHA-256 report generated by RepoForge
      ({len(reports)} report file(s), {len(history_rows)} RepoHistory entry/entries).</p>

    {"".join(bench_cards)}

    <h2>Repository Repairs &amp; Portfolio Checks</h2>
    <div class="card scroll">
      <table>
        <thead><tr><th>Repository</th><th>Status</th><th>Cache Hit</th>
          <th>Patched Files</th><th>Calls</th><th>Elapsed</th></tr></thead>
        <tbody>{repairs_tbody}</tbody>
      </table>
    </div>

    <h2>RepoHistory Verified Cache</h2>
    <div class="card scroll">
      <table>
        <thead><tr><th>Fix ID</th><th>Repo</th><th>File</th>
          <th>Docker Verified</th><th>Model</th><th>Diagnosis</th></tr></thead>
        <tbody>{history_tbody}</tbody>
      </table>
    </div>

    <h2>SHA-256 Provenance Ledgers</h2>
    <div class="card scroll">
      <table>
        <thead><tr><th>Source</th><th>Protocol</th><th>Ledger SHA-256</th></tr></thead>
        <tbody>{receipts_tbody}</tbody>
      </table>
    </div>
  </div>
</body>
</html>
"""


def build_repoforge_dashboard(
    report_paths: list[str | Path],
    output_path: str | Path,
    *,
    history_store_path: str | Path | None = None,
    title: str = "RepoForge — Verified SHA-256 Evidence Dashboard",
) -> dict[str, Any]:
    """Load reports + optional RepoHistory store and write a static HTML dashboard."""
    reports = load_repoforge_reports(report_paths) if report_paths else []
    history_entries: list[dict[str, Any]] = []
    if history_store_path is not None:
        store = RepoHistoryStore(history_store_path)
        history_entries = store.list_entries()
    if not reports and not history_entries:
        raise ValueError("Provide at least one --input report or a populated --history-store")

    html_doc = render_repoforge_dashboard_html(
        reports, history_entries=history_entries, title=title
    )
    dest = Path(output_path).expanduser().resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(html_doc, encoding="utf-8")
    return {
        "output_path": str(dest),
        "reports_loaded": len(reports),
        "history_entries_loaded": len(history_entries),
        "bytes_written": len(html_doc.encode("utf-8")),
    }
