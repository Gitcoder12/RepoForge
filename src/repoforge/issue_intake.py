"""Universal, read-only GitHub issue intake for any public repository.

Fetches every accessible issue by default, across open and closed states, using
GitHub's paginated repository issues endpoint. Pull requests are excluded.
"""
from __future__ import annotations
from typing import Any
from urllib.parse import urlparse
from repoforge.issue_campaign import CampaignError, GitHubIssue, _github_request, validate_repository_name

_GITHUB_HOSTS = {"github.com", "www.github.com"}

def normalize_repository(value: str) -> str:
    """Accept owner/name or a canonical GitHub repository URL."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("provide a GitHub repository as owner/name or URL")
    raw = value.strip()
    if "://" in raw:
        parsed = urlparse(raw)
        if parsed.scheme != "https" or parsed.hostname not in _GITHUB_HOSTS:
            raise ValueError("only HTTPS github.com repository URLs are supported")
        path = parsed.path.strip("/")
        if path.endswith(".git"):
            path = path[:-4]
        if len(path.split("/")) != 2:
            raise ValueError("provide a repository URL, not an issue, pull request, or file URL")
        raw = path
    return validate_repository_name(raw)

def intake_repository_issues(repository: str, *, state: str = "all",
                              limit: int | None = None, timeout: float = 20.0) -> dict[str, Any]:
    """Retrieve all accessible issues from one repository (unlimited by default).

    State accepts open, closed, or all. A None limit follows pagination until
    GitHub reports the final page. Pull requests are filtered from issue results.
    """
    repository = normalize_repository(repository)
    if state not in {"open", "closed", "all"}:
        raise ValueError("state must be one of: open, closed, all")
    if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 1):
        raise ValueError("limit must be a positive integer or None")
    if timeout <= 0:
        raise ValueError("timeout must be positive")

    metadata = _github_request(f"https://api.github.com/repos/{repository}", timeout=timeout)
    if not isinstance(metadata, dict):
        raise CampaignError(f"invalid repository metadata for {repository}")
    default_branch = metadata.get("default_branch")
    if not isinstance(default_branch, str) or not default_branch:
        raise CampaignError(f"repository {repository} has no readable default branch")

    issues: list[GitHubIssue] = []
    seen: set[str] = set()
    page = 1
    while limit is None or len(issues) < limit:
        payload = _github_request(
            f"https://api.github.com/repos/{repository}/issues"
            f"?state={state}&per_page=100&page={page}", timeout=timeout)
        if not isinstance(payload, list):
            raise CampaignError(f"invalid issue response for {repository} page {page}")
        if not payload:
            break
        for item in payload:
            if not isinstance(item, dict) or "pull_request" in item:
                continue
            issue = GitHubIssue.from_payload(repository, item, default_branch)
            if issue.key in seen:
                continue
            seen.add(issue.key)
            issues.append(issue)
            if limit is not None and len(issues) >= limit:
                break
        if len(payload) < 100:
            break
        page += 1

    return {
        "engine": "RepoForge Universal Issue Intake",
        "version": 1,
        "repository": repository,
        "default_branch": default_branch,
        "requested_state": state,
        "issue_count": len(issues),
        "complete": limit is None or len(issues) < limit,
        "limit": limit,
        "issues": [issue.__dict__ for issue in issues],
        "pull_requests_excluded": True,
        "upstream_mutations": 0,
        "execution_performed": False,
    }
