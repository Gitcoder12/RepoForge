from __future__ import annotations

import json

import pytest

from repoforge import research_feed as feed


def test_make_record_requires_https_and_title():
    assert feed.make_record(title="", abstract="", authors=[], published="", url="https://example.org",
                            source="test", category="test") is None
    assert feed.make_record(title="Valid", abstract="", authors=[], published="", url="http://example.org",
                            source="test", category="test") is None


def test_make_record_normalizes_text_and_preserves_unreviewed_status():
    item = feed.make_record(
        title="  A  &amp;  B ", abstract="line\n  break", authors=[" Ada ", ""],
        published="2026-01-01", url="https://example.org/paper", source="OpenAlex",
        category="Testing", doi="https://doi.org/10.1234/ABC",
    )
    assert item is not None
    assert item["title"] == "A & B"
    assert item["abstract"] == "line break"
    assert item["authors"] == ["Ada"]
    assert item["id"] == "10.1234/abc"
    assert item["review_status"] == "unreviewed"


def test_reconstruct_abstract_restores_word_order():
    assert feed.reconstruct_abstract({"world": [1], "hello": [0]}) == "hello world"
    assert feed.reconstruct_abstract(None) == ""


def test_category_query_quotes_terms():
    assert feed.category_query(("code review", "bug localization")) == (
        '"code review" OR "bug localization"'
    )


def test_merge_record_deduplicates_doi_and_combines_sources():
    records = {}
    first = feed.make_record(title="Paper", abstract="", authors=[], published="2026",
                             url="https://doi.org/10.1234/x", source="arXiv",
                             category="Agents", doi="10.1234/x")
    second = feed.make_record(title="Paper", abstract="Useful abstract", authors=["A"],
                              published="2026", url="https://doi.org/10.1234/x",
                              source="Crossref", category="Testing", doi="10.1234/x")
    assert first and second
    feed.merge_record(records, first)
    feed.merge_record(records, second)
    assert len(records) == 1
    item = next(iter(records.values()))
    assert item["sources"] == ["arXiv", "Crossref"]
    assert item["abstract"] == "Useful abstract"
    assert "Testing" in item["category"]


def test_render_markdown_warns_that_feed_is_unreviewed():
    rendered = feed.render_markdown({"generated_at": "2026-01-01", "records": []})
    assert "not endorsement" in rendered
    assert "unreviewed" in rendered


def test_load_feed_rejects_invalid_shape(tmp_path):
    path = tmp_path / "feed.json"
    path.write_text(json.dumps({"records": "not-a-list"}), encoding="utf-8")
    with pytest.raises(ValueError):
        feed.load_feed(path)


def test_refresh_preserves_previous_feed_when_all_providers_fail(monkeypatch, tmp_path):
    feed_path = tmp_path / "feed.json"
    markdown_path = tmp_path / "feed.md"
    feed_path.write_text(json.dumps({"records": [{"id": "kept"}]}), encoding="utf-8")

    def fail(*args):
        raise OSError("offline")

    monkeypatch.setattr(feed, "fetch_arxiv", fail)
    monkeypatch.setattr(feed, "fetch_openalex", fail)
    monkeypatch.setattr(feed, "fetch_crossref", fail)
    with pytest.raises(RuntimeError, match="previous feed preserved"):
        feed.refresh_feed(feed_path=feed_path, markdown_path=markdown_path)
    assert json.loads(feed_path.read_text(encoding="utf-8"))["records"][0]["id"] == "kept"
    assert not markdown_path.exists()
