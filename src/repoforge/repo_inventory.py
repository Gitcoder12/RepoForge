"""Remote repository inventory primitives for the RepoForge Repos Box.

Discovery is read-only. Records describe repositories; they never authorize cloning,
test execution, branch creation, or source mutation.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GITHUB_API = "https://api.github.com"
SCHEMA_VERSION = 1


class RepositoryDiscoveryError(RuntimeError):
    """A repository source could not be queried safely or completely."""


def _text(value: Any, limit: int = 500) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def canonical_repository_key(owner: str, name: str) -> str:
    owner_clean, name_clean = _text(owner, 100), _text(name, 100)
    if not owner_clean or not name_clean or "/" in owner_clean or "/" in name_clean:
        raise ValueError("owner and repository name must be simple non-empty values")
    return f"{owner_clean.casefold()}/{name_clean.casefold()}"


def parse_github_repository(
    item: Any, *, discovered_at: str, source: str = "github-search-api"
) -> dict[str, Any] | None:
    """Convert one GitHub repository API item into a provenance-labelled record."""
    if not isinstance(item, dict):
        return None
    owner = item.get("owner") if isinstance(item.get("owner"), dict) else {}
    owner_name = _text(owner.get("login"), 100)
    name = _text(item.get("name"), 100)
    if not owner_name or not name:
        return None
    key = canonical_repository_key(owner_name, name)
    topics = item.get("topics", [])
    if not isinstance(topics, list):
        topics = []
    license_obj = item.get("license") if isinstance(item.get("license"), dict) else {}
    license_id = _text(license_obj.get("spdx_id"), 40) or None
    if license_id == "NOASSERTION":
        license_id = None
    size_val = item.get("size")
    size_kb = size_val if isinstance(size_val, int) and not isinstance(size_val, bool) else None
    stars_val = item.get("stargazers_count")
    stars = stars_val if isinstance(stars_val, int) and not isinstance(stars_val, bool) else None
    issues_val = item.get("open_issues_count")
    open_issues = (
        issues_val if isinstance(issues_val, int) and not isinstance(issues_val, bool) else None
    )
    return {
        "key": key,
        "provider": "github",
        "owner": owner_name,
        "name": name,
        "full_name": f"{owner_name}/{name}",
        "description": _text(item.get("description"), 1000),
        "html_url": _text(item.get("html_url"), 1000) or f"https://github.com/{owner_name}/{name}",
        "clone_url": _text(item.get("clone_url"), 1000)
        or f"https://github.com/{owner_name}/{name}.git",
        "default_branch": _text(item.get("default_branch"), 200) or None,
        "visibility": _text(item.get("visibility"), 40)
        or ("private" if item.get("private") is True else "public"),
        "private": item.get("private") if isinstance(item.get("private"), bool) else None,
        "archived": item.get("archived") if isinstance(item.get("archived"), bool) else None,
        "fork": item.get("fork") if isinstance(item.get("fork"), bool) else None,
        "language": _text(item.get("language"), 80) or None,
        "license": license_id,
        "size_kb": size_kb,
        "topics": sorted(
            {_text(topic, 80) for topic in topics if isinstance(topic, str) and _text(topic, 80)}
        ),
        "stars": stars,
        "open_issues": open_issues,
        "updated_at": _text(item.get("updated_at"), 80) or None,
        "source": source,
        "discovered_at": discovered_at,
        "status": "discovered",
        "enabled": False,
    }


def _github_headers(credential: str | None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "RepoForge-Inventory/1.0 (+https://github.com/Gitcoder12/RepoForge)",
    }
    if credential:
        headers["Authorization"] = f"Bearer {credential}"
    return headers


def discover_owner_repositories(
    owner: str,
    *,
    token: str | None = None,
    timeout: float = 15.0,
    max_pages: int = 10,
    per_page: int = 100,
    now: datetime | None = None,
) -> dict[str, Any]:
    """List all public repositories for a GitHub user/owner with bounded pagination.

    Read-only metadata collection; never clones, mutates, or persists credentials.
    """
    clean_owner = _text(owner, 100)
    if (
        not clean_owner
        or "/" in clean_owner
        or "\\" in clean_owner
        or ".." in clean_owner
        or any(ch.isspace() for ch in clean_owner)
    ):
        raise ValueError("owner must be a valid GitHub username without slashes or whitespace")
    if timeout <= 0 or not 1 <= max_pages <= 20 or not 1 <= per_page <= 100:
        raise ValueError("timeout, max_pages, or per_page is outside the supported bounds")
    timestamp = (
        (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
    )
    credential = token if token is not None else os.getenv("GITHUB_TOKEN")
    if credential is not None and not isinstance(credential, str):
        raise ValueError("token must be a string or None")

    records: dict[str, dict[str, Any]] = {}
    pages_fetched = 0
    partial = False
    for page in range(1, max_pages + 1):
        params = urlencode({"type": "owner", "sort": "updated", "per_page": per_page, "page": page})
        request = Request(
            f"{GITHUB_API}/users/{clean_owner}/repos?{params}",
            headers=_github_headers(credential),
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                if response.status != 200:
                    raise RepositoryDiscoveryError(f"GitHub returned HTTP {response.status}")
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RepositoryDiscoveryError(
                f"GitHub owner repository discovery failed for {clean_owner}"
            ) from exc
        if not isinstance(payload, list):
            raise RepositoryDiscoveryError("GitHub owner response did not contain a list")
        pages_fetched += 1
        for item in payload:
            record = parse_github_repository(
                item, discovered_at=timestamp, source="github-user-repos-api"
            )
            if record:
                records[record["key"]] = record
        if len(payload) < per_page:
            break
        if page == max_pages:
            partial = True

    return {
        "schema_version": SCHEMA_VERSION,
        "source": "github-user-repos-api",
        "owner": clean_owner,
        "discovered_at": timestamp,
        "returned_count": len(records),
        "pages_fetched": pages_fetched,
        "partial": partial,
        "repositories": [records[key] for key in sorted(records)],
    }


def discover_github_repositories(
    query: str,
    *,
    token: str | None = None,
    timeout: float = 15.0,
    max_pages: int = 3,
    per_page: int = 100,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Search public/accessibly authenticated GitHub repositories with bounded pagination.

    A token is read from the explicit argument or GITHUB_TOKEN; it is never persisted.
    The result reports partial coverage rather than implying global completeness.
    """
    clean_query = _text(query, 256)
    if not clean_query:
        raise ValueError("query must be a non-empty GitHub search expression")
    if timeout <= 0 or not 1 <= max_pages <= 10 or not 1 <= per_page <= 100:
        raise ValueError("timeout, max_pages, or per_page is outside the supported bounds")
    timestamp = (
        (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
    )
    credential = token if token is not None else os.getenv("GITHUB_TOKEN")
    if credential is not None and not isinstance(credential, str):
        raise ValueError("token must be a string or None")

    records: dict[str, dict[str, Any]] = {}
    total_count: int | None = None
    incomplete_results = False
    pages_fetched = 0
    items_seen = 0
    for page in range(1, max_pages + 1):
        params = urlencode({"q": clean_query, "per_page": per_page, "page": page})
        request = Request(
            f"{GITHUB_API}/search/repositories?{params}",
            headers=_github_headers(credential),
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                if response.status != 200:
                    raise RepositoryDiscoveryError(f"GitHub returned HTTP {response.status}")
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RepositoryDiscoveryError("GitHub repository discovery failed") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise RepositoryDiscoveryError("GitHub response did not contain an items list")
        pages_fetched += 1
        count = payload.get("total_count")
        if isinstance(count, int):
            total_count = count
        incomplete_results = incomplete_results or payload.get("incomplete_results") is True
        items_seen += len(payload["items"])
        for item in payload["items"]:
            record = parse_github_repository(item, discovered_at=timestamp)
            if record:
                records[record["key"]] = record
        if len(payload["items"]) < per_page or pages_fetched * per_page >= (total_count or 0):
            break

    partial = incomplete_results or (total_count is not None and items_seen < total_count)
    return {
        "schema_version": SCHEMA_VERSION,
        "source": "github-search-api",
        "query": clean_query,
        "discovered_at": timestamp,
        "total_count_reported": total_count,
        "returned_count": len(records),
        "pages_fetched": pages_fetched,
        "partial": partial,
        "repositories": [records[key] for key in sorted(records)],
    }


def merge_repository_inventory(
    existing: list[dict[str, Any]], discovered: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Merge by canonical owner/name while preserving local operator state."""
    merged: dict[str, dict[str, Any]] = {}
    for row in [*existing, *discovered]:
        if not isinstance(row, dict):
            continue
        key = _text(row.get("key"), 220).casefold()
        if not key or "/" not in key:
            continue
        previous = merged.get(key, {})
        preserved = {
            field: previous[field]
            for field in ("status", "enabled", "operator_note", "tags")
            if field in previous
        }
        merged[key] = {**previous, **row, **preserved}
    return [merged[key] for key in sorted(merged)]


def load_repository_inventory(path: str | Path) -> list[dict[str, Any]]:
    target = Path(path).expanduser()
    if not target.exists():
        return []
    payload = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"unsupported repository inventory format: {target}")
    rows = payload.get("repositories")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"invalid repository inventory records: {target}")
    return rows


def save_repository_inventory(path: str | Path, records: list[dict[str, Any]]) -> Path:
    """Atomically persist metadata only; never store tokens or clone credentials."""
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    payload = {"schema_version": SCHEMA_VERSION, "repositories": records}
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, target)
    return target
