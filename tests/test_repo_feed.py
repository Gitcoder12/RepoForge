import json

import pytest
from typer.testing import CliRunner

from repoforge import repo_feed, repo_inventory
from repoforge.cli import app
from repoforge.repo_feed import (
    classify_repository,
    classify_size_tier,
    collect_repo_feed,
    load_repo_feed,
    render_repo_feed_markdown,
    save_repo_feed,
)
from repoforge.repo_inventory import RepositoryDiscoveryError, discover_owner_repositories


def test_discover_owner_repositories_validates_owner_and_bounds():
    with pytest.raises(ValueError):
        discover_owner_repositories("")
    with pytest.raises(ValueError):
        discover_owner_repositories("../bad")
    with pytest.raises(ValueError):
        discover_owner_repositories("bad owner")
    with pytest.raises(ValueError):
        discover_owner_repositories("Gitcoder12", max_pages=25)


def test_discover_owner_repositories_paginates_all_pages(monkeypatch):
    pages = [
        [
            {
                "name": "TinyTool",
                "owner": {"login": "Gitcoder12"},
                "size": 12,
                "stargazers_count": 0,
                "language": "Python",
                "html_url": "https://github.com/Gitcoder12/TinyTool",
            }
        ],
        [
            {
                "name": "BigPlatform",
                "owner": {"login": "Gitcoder12"},
                "size": 15_000,
                "stargazers_count": 42,
                "language": "Rust",
                "html_url": "https://github.com/Gitcoder12/BigPlatform",
            }
        ],
        [],
    ]
    seen_urls: list[str] = []

    class Response:
        status = 200

        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    def fake_urlopen(request, timeout):
        seen_urls.append(request.full_url)
        assert request.get_header("User-agent", "").startswith("RepoForge-Inventory/")
        return Response(pages[len(seen_urls) - 1])

    monkeypatch.setattr(repo_inventory, "urlopen", fake_urlopen)
    result = discover_owner_repositories("Gitcoder12", max_pages=5, per_page=1, timeout=5)
    assert result["partial"] is False
    assert result["returned_count"] == 2
    assert [r["key"] for r in result["repositories"]] == [
        "gitcoder12/bigplatform",
        "gitcoder12/tinytool",
    ]
    assert result["repositories"][0]["size_kb"] == 15_000
    assert result["repositories"][1]["size_kb"] == 12
    assert result["repositories"][0]["source"] == "github-user-repos-api"


def test_classify_size_tier_covers_all_scales():
    assert classify_size_tier(0) == "tiny"
    assert classify_size_tier(99) == "tiny"
    assert classify_size_tier(100) == "small"
    assert classify_size_tier(1023) == "small"
    assert classify_size_tier(1024) == "medium"
    assert classify_size_tier(10_239) == "medium"
    assert classify_size_tier(10_240) == "large"
    assert classify_size_tier(None) == "unknown"
    assert classify_size_tier(-5) == "unknown"


def test_classify_repository_maps_expected_categories():
    assert (
        classify_repository({"name": "EMU-OPS", "description": "Self-healing emulator"})
        == "Emulators & Retro Systems"
    )
    assert (
        classify_repository({"name": "AttackWatch", "description": "Defensive log IDS"})
        == "Security & Privacy"
    )
    assert (
        classify_repository({"name": "ARK", "description": "Alignment for Autonomous AI"})
        == "AI, Agents & ML"
    )
    assert (
        classify_repository({"name": "RepoForge", "description": "Dev automation CLI"})
        == "Developer Tools & Infrastructure"
    )
    assert (
        classify_repository({"name": "Git-Mastery", "description": "Notes and practice"})
        == "Education & Learning"
    )
    assert (
        classify_repository({"name": "UnknownThing", "description": ""}, category_hint=None)
        == "General & Other"
    )


def test_collect_repo_feed_dedups_owner_over_public_and_handles_errors(monkeypatch):
    monkeypatch.setattr(
        repo_feed,
        "discover_owner_repositories",
        lambda owner, **_kwargs: {
            "returned_count": 2,
            "pages_fetched": 1,
            "partial": False,
            "repositories": [
                {
                    "key": "gitcoder12/repoforge",
                    "full_name": "Gitcoder12/RepoForge",
                    "owner": "Gitcoder12",
                    "name": "RepoForge",
                    "description": "AI dev platform",
                    "html_url": "https://github.com/Gitcoder12/RepoForge",
                    "language": "Python",
                    "size_kb": 4200,
                    "stars": 5,
                    "topics": ["cli"],
                    "fork": False,
                    "archived": False,
                    "source": "github-user-repos-api",
                },
                {
                    "key": "gitcoder12/emu-ops",
                    "full_name": "Gitcoder12/EMU-OPS",
                    "owner": "Gitcoder12",
                    "name": "EMU-OPS",
                    "description": "Self-healing emulator",
                    "html_url": "https://github.com/Gitcoder12/EMU-OPS",
                    "language": "Rust",
                    "size_kb": 45,
                    "stars": 1,
                    "topics": [],
                    "fork": False,
                    "archived": False,
                    "source": "github-user-repos-api",
                },
            ],
        },
    )

    def fake_search(query, **_kwargs):
        if "broken" in query:
            raise RepositoryDiscoveryError("rate limited")
        return {
            "returned_count": 2,
            "total_count_reported": 500,
            "pages_fetched": 1,
            "partial": True,
            "repositories": [
                {
                    "key": "gitcoder12/repoforge",
                    "full_name": "Gitcoder12/RepoForge",
                    "owner": "Gitcoder12",
                    "name": "RepoForge",
                    "description": "Duplicate in search",
                    "html_url": "https://github.com/Gitcoder12/RepoForge",
                    "language": "Python",
                    "size_kb": 4200,
                    "stars": 5,
                    "topics": [],
                    "fork": False,
                    "archived": False,
                    "source": "github-search-api",
                },
                {
                    "key": "dolphin-emu/dolphin",
                    "full_name": "dolphin-emu/dolphin",
                    "owner": "dolphin-emu",
                    "name": "dolphin",
                    "description": "GameCube / Wii emulator | fast",
                    "html_url": "https://github.com/dolphin-emu/dolphin",
                    "language": "C++",
                    "size_kb": 52_000,
                    "stars": 12000,
                    "topics": ["emulator"],
                    "fork": False,
                    "archived": False,
                    "source": "github-search-api",
                },
            ],
        }

    monkeypatch.setattr(repo_feed, "discover_github_repositories", fake_search)
    payload = collect_repo_feed(
        owners=["Gitcoder12"],
        public_queries=[
            ("Emulators & Retro Systems", "topic:emulator"),
            ("Security & Privacy", "broken"),
        ],
    )
    assert payload["total_repositories"] == 3
    assert payload["owner_repositories"] == 2
    assert payload["public_repositories"] == 1
    assert payload["partial"] is True
    assert len(payload["errors"]) == 1

    by_key = {r["key"]: r for r in payload["repositories"]}
    assert by_key["gitcoder12/repoforge"]["feed_scope"] == "owner"
    assert by_key["gitcoder12/emu-ops"]["size_tier"] == "tiny"
    assert by_key["dolphin-emu/dolphin"]["size_tier"] == "large"

    md = render_repo_feed_markdown(payload)
    assert "[Gitcoder12/EMU-OPS](https://github.com/Gitcoder12/EMU-OPS)" in md
    assert "[dolphin-emu/dolphin](https://github.com/dolphin-emu/dolphin)" in md
    assert "GameCube / Wii emulator / fast" in md


def test_save_load_and_cli_feed_offline_and_refresh(tmp_path, monkeypatch):
    json_path = tmp_path / "repo_feed.json"
    md_path = tmp_path / "repo-feed.md"

    # Offline on missing file returns empty clean report
    res_empty = CliRunner().invoke(app, ["feed", "--json-out", str(json_path)])
    assert res_empty.exit_code == 0, res_empty.output
    assert '"total_in_feed": 0' in res_empty.output

    sample = {
        "schema_version": 1,
        "generated_at": "2026-12-29T00:00:00+00:00",
        "owners": ["Gitcoder12"],
        "total_repositories": 1,
        "owner_repositories": 1,
        "public_repositories": 0,
        "partial": False,
        "category_counts": {"Emulators & Retro Systems": 1},
        "size_tier_counts": {"tiny": 1, "small": 0, "medium": 0, "large": 0, "unknown": 0},
        "sources": [],
        "errors": [],
        "repositories": [
            {
                "key": "gitcoder12/emu-ops",
                "full_name": "Gitcoder12/EMU-OPS",
                "html_url": "https://github.com/Gitcoder12/EMU-OPS",
                "category": "Emulators & Retro Systems",
                "size_kb": 42,
                "size_tier": "tiny",
                "language": "Rust",
                "stars": 1,
                "description": "Self-healing emulator",
                "topics": ["emulator"],
                "feed_scope": "owner",
            }
        ],
    }
    save_repo_feed(json_path, md_path, sample)
    assert load_repo_feed(json_path)["total_repositories"] == 1
    assert md_path.is_file()

    res_filter = CliRunner().invoke(
        app, ["feed", "emu", "--category", "Emulator", "--json-out", str(json_path)]
    )
    assert res_filter.exit_code == 0, res_filter.output
    assert '"matched_count": 1' in res_filter.output

    monkeypatch.setattr(repo_feed, "collect_repo_feed", lambda **_kwargs: sample)
    res_refresh = CliRunner().invoke(
        app,
        [
            "feed",
            "--refresh",
            "--owner",
            "Gitcoder12",
            "--no-public",
            "--json-out",
            str(json_path),
            "--md-out",
            str(md_path),
        ],
    )
    assert res_refresh.exit_code == 0, res_refresh.output
    assert '"total_in_feed": 1' in res_refresh.output


def test_global_feed_queries_are_public_non_archived_and_broad():
    assert len(repo_feed.DEFAULT_PUBLIC_QUERIES) >= 12
    assert all(
        "is:public" in query and "archived:false" in query
        for _category, query in repo_feed.DEFAULT_PUBLIC_QUERIES
    )
    assert repo_feed.collect_repo_feed.__kwdefaults__["owners"] == ()


def test_global_feed_excludes_private_archived_and_sorts_alphabetically(monkeypatch):
    def fake_search(query, **_kwargs):
        return {
            "returned_count": 3,
            "total_count_reported": 3,
            "pages_fetched": 1,
            "partial": False,
            "repositories": [
                {
                    "key": "z/zulu",
                    "full_name": "z/zulu",
                    "name": "zulu",
                    "owner": "z",
                    "description": "",
                    "html_url": "https://github.com/z/zulu",
                    "visibility": "public",
                    "private": False,
                    "archived": False,
                    "language": "Python",
                    "size_kb": 1,
                    "stars": 1,
                    "topics": [],
                    "source": "github-search-api",
                },
                {
                    "key": "x/hidden",
                    "full_name": "x/hidden",
                    "name": "hidden",
                    "owner": "x",
                    "description": "",
                    "html_url": "https://github.com/x/hidden",
                    "visibility": "private",
                    "private": True,
                    "archived": False,
                    "language": "Python",
                    "size_kb": 1,
                    "stars": 1,
                    "topics": [],
                    "source": "github-search-api",
                },
                {
                    "key": "a/alpha",
                    "full_name": "a/alpha",
                    "name": "alpha",
                    "owner": "a",
                    "description": "",
                    "html_url": "https://github.com/a/alpha",
                    "visibility": "public",
                    "private": False,
                    "archived": True,
                    "language": "Python",
                    "size_kb": 1,
                    "stars": 1,
                    "topics": [],
                    "source": "github-search-api",
                },
            ],
        }

    monkeypatch.setattr(repo_feed, "discover_github_repositories", fake_search)
    payload = repo_feed.collect_repo_feed(
        public_queries=[("General & Other", "is:public archived:false")]
    )
    assert [row["key"] for row in payload["repositories"]] == ["z/zulu"]
    assert payload["owner_repositories"] == 0
    assert payload["public_repositories"] == 1
