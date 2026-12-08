import json

import pytest
from typer.testing import CliRunner

from repoforge import repo_inventory
from repoforge.cli import app
from repoforge.repo_inventory import (
    canonical_repository_key,
    discover_github_repositories,
    load_repository_inventory,
    merge_repository_inventory,
    parse_github_repository,
    save_repository_inventory,
)


def test_canonical_key_is_case_insensitive():
    assert canonical_repository_key("GitCoder12", "RepoForge") == "gitcoder12/repoforge"


def test_canonical_key_rejects_path_injection():
    with pytest.raises(ValueError):
        canonical_repository_key("../owner", "repo")


def test_parse_repository_keeps_provenance_and_unknowns():
    row = parse_github_repository(
        {"name": "Repo", "owner": {"login": "Owner"}, "private": False},
        discovered_at="2026-12-08T00:00:00+00:00",
    )
    assert row["key"] == "owner/repo"
    assert row["source"] == "github-search-api"
    assert row["status"] == "discovered"
    assert row["enabled"] is False
    assert row["default_branch"] is None
    assert row["stars"] is None


def test_merge_preserves_operator_state():
    old = [{"key": "owner/repo", "status": "blocked", "enabled": False, "operator_note": "review"}]
    new = [{"key": "owner/repo", "status": "discovered", "enabled": True, "description": "fresh"}]
    result = merge_repository_inventory(old, new)
    assert result[0]["status"] == "blocked"
    assert result[0]["enabled"] is False
    assert result[0]["operator_note"] == "review"
    assert result[0]["description"] == "fresh"


def test_discovery_validates_bounds_before_network():
    with pytest.raises(ValueError):
        discover_github_repositories("python", max_pages=11)
    with pytest.raises(ValueError):
        discover_github_repositories("")


def test_inventory_round_trip_is_atomic_metadata(tmp_path):
    path = tmp_path / "inventory.json"
    records = [{"key": "owner/repo", "source": "github-search-api"}]
    save_repository_inventory(path, records)
    assert load_repository_inventory(path) == records
    assert not path.with_name(path.name + ".tmp").exists()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert "token" not in payload


def test_parse_repository_ignores_malformed_topics():
    row = parse_github_repository(
        {"name": "Repo", "owner": {"login": "Owner"}, "topics": None},
        discovered_at="2026-12-08T00:00:00+00:00",
    )
    assert row["topics"] == []


def test_discovery_paginates_and_reports_complete_result(monkeypatch):
    payloads = [
        {
            "total_count": 2,
            "incomplete_results": False,
            "items": [
                {"name": "one", "owner": {"login": "owner"}, "topics": ["python"]}
            ],
        },
        {
            "total_count": 2,
            "incomplete_results": False,
            "items": [
                {"name": "two", "owner": {"login": "owner"}, "topics": []}
            ],
        },
    ]
    calls = []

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
        calls.append((request.full_url, request.get_header("Authorization"), timeout))
        return Response(payloads[len(calls) - 1])

    monkeypatch.setattr(repo_inventory, "urlopen", fake_urlopen)
    result = discover_github_repositories(
        "language:python",
        token="test-token",
        timeout=2,
        max_pages=2,
        per_page=1,
    )
    assert len(calls) == 2
    assert all(call[1] == "Bearer test-token" for call in calls)
    assert result["returned_count"] == 2
    assert result["partial"] is False
    assert [row["key"] for row in result["repositories"]] == [
        "owner/one",
        "owner/two",
    ]
    assert all("token" not in row for row in result["repositories"])


def test_discovery_marks_bounded_results_partial(monkeypatch):
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return json.dumps(
                {
                    "total_count": 2,
                    "incomplete_results": False,
                    "items": [{"name": "one", "owner": {"login": "owner"}}],
                }
            ).encode("utf-8")

    monkeypatch.setattr(repo_inventory, "urlopen", lambda *_args, **_kwargs: Response())
    result = discover_github_repositories("language:python", max_pages=1, per_page=1)
    assert result["returned_count"] == 1
    assert result["partial"] is True



def test_repos_box_cli_persists_inventory(tmp_path, monkeypatch):
    monkeypatch.setattr(
        repo_inventory,
        "discover_github_repositories",
        lambda *_args, **_kwargs: {
            "query": "language:python",
            "repositories": [
                {"key": "owner/repo", "status": "discovered", "enabled": False}
            ],
            "pages_fetched": 1,
            "total_count_reported": 1,
            "partial": False,
        },
    )
    destination = tmp_path / "repos.json"
    result = CliRunner().invoke(
        app,
        ["repos", "language:python", "--output", str(destination)],
    )
    assert result.exit_code == 0, result.output
    assert load_repository_inventory(destination)[0]["key"] == "owner/repo"
    assert '"partial": false' in result.output


def test_models_box_cli_reads_catalog_without_network(tmp_path):
    destination = tmp_path / "models.json"
    result = CliRunner().invoke(app, ["models", "--output", str(destination)])
    assert result.exit_code == 0, result.output
    assert '"catalog_total": 0' in result.output
