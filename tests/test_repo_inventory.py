from datetime import datetime, timezone
import json

import pytest

from repoforge.repo_inventory import (
    canonical_repository_key,
    discover_github_repositories,
    merge_repository_inventory,
    parse_github_repository,
    save_repository_inventory,
    load_repository_inventory,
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
