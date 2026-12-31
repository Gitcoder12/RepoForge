from __future__ import annotations

from typer.testing import CliRunner

from repoforge import research_feed
from repoforge.cli import app


def _payload():
    return {
        "generated_at": "2026-12-29T00:00:00+00:00",
        "records": [
            {
                "id": "10.1234/example",
                "title": "Repository-Level Repair Agents",
                "abstract": "A study of automated repository repair.",
                "authors": ["Ada Example"],
                "published": "2026-12-01",
                "url": "https://doi.org/10.1234/example",
                "category": "Automated program repair and code generation",
                "sources": ["Crossref"],
                "review_status": "unreviewed",
            }
        ],
    }


def test_research_list_filters_and_shows_record(monkeypatch):
    monkeypatch.setattr(research_feed, "load_feed", lambda: _payload())
    runner = CliRunner()
    result = runner.invoke(app, ["research", "list", "--query", "repair"])
    assert result.exit_code == 0, result.output
    assert "Repository-Level Repair Agents" in result.output
    assert "unreviewed" in result.output


def test_research_show_returns_record(monkeypatch):
    monkeypatch.setattr(research_feed, "load_feed", lambda: _payload())
    runner = CliRunner()
    result = runner.invoke(app, ["research", "show", "10.1234/example"])
    assert result.exit_code == 0, result.output
    assert "Ada Example" in result.output
    assert "https://doi.org/10.1234/example" in result.output


def test_research_show_unknown_id_fails_cleanly(monkeypatch):
    monkeypatch.setattr(research_feed, "load_feed", lambda: _payload())
    result = CliRunner().invoke(app, ["research", "show", "missing"])
    assert result.exit_code == 2
    assert "Research record not found" in result.output
