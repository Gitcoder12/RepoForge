from __future__ import annotations

import pytest

from repoforge.project_recall import (
    PROJECTS,
    format_project_results,
    resolve_project,
    search_projects,
)


def test_catalog_contains_the_three_canonical_project_identities():
    assert [item["project_id"] for item in PROJECTS] == [
        "ark-alpha",
        "repoforge-omega",
        "pipeweb-gamma",
    ]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("ARK Alpha", "ark-alpha"),
        ("goal drift reward hacking testbed", "ark-alpha"),
        ("Repo Forge", "repoforge-omega"),
        ("AI codebase analysis and repair", "repoforge-omega"),
        ("PipeWeb Gamma", "pipeweb-gamma"),
        ("global network flow explorer", "pipeweb-gamma"),
    ],
)
def test_recall_resolves_alternate_names_and_purpose_phrases(query, expected):
    results = search_projects(query)
    assert results
    assert results[0]["project_id"] == expected
    assert results[0]["repository_url"].startswith("https://github.com/Gitcoder12/")


def test_search_returns_explainable_results_not_only_a_guess():
    results = search_projects("autonomous agent safety evaluation")
    assert results
    assert all("score" in result and "matched_on" in result for result in results)


def test_resolve_requires_a_confident_unique_match():
    assert resolve_project("ARK Alpha")["project_id"] == "ark-alpha"
    assert resolve_project("AI") is None


def test_no_match_is_an_empty_list_and_formatter_is_honest():
    results = search_projects("quantum banana orchestra")
    assert results == []
    assert "No project matched" in format_project_results("quantum banana orchestra", results)


@pytest.mark.parametrize("query", ["", "   ", "!!!"])
def test_empty_or_unsearchable_queries_are_rejected(query):
    with pytest.raises(ValueError):
        search_projects(query)


@pytest.mark.parametrize("limit", [0, 11, True, 1.5])
def test_invalid_limits_are_rejected(limit):
    with pytest.raises(ValueError, match="limit"):
        search_projects("agent safety", limit=limit)
