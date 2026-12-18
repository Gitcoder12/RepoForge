"""Tests for universal, paginated GitHub issue intake."""
from repoforge import issue_intake

def _issue(number, *, pull_request=False):
    payload = {"number": number, "title": f"Issue {number}", "body": "description",
               "html_url": f"https://github.com/acme/project/issues/{number}",
               "labels": [{"name": "bug"}]}
    if pull_request:
        payload["pull_request"] = {"url": "https://api.github.com/pulls/9"}
    return payload

def test_normalize_repository_accepts_slug_and_https_url():
    assert issue_intake.normalize_repository("acme/project") == "acme/project"
    assert issue_intake.normalize_repository("https://github.com/acme/project.git") == "acme/project"

def test_normalize_repository_rejects_non_github_and_nested_urls():
    for value in ("http://github.com/acme/project", "https://example.com/acme/project",
                  "https://github.com/acme/project/issues/1", "../project"):
        try:
            issue_intake.normalize_repository(value)
        except ValueError:
            continue
        raise AssertionError(f"expected ValueError for {value!r}")

def test_intake_fetches_all_pages_and_excludes_pull_requests(monkeypatch):
    calls = []
    def fake_request(url, *, timeout):
        calls.append(url)
        if url.endswith("/repos/acme/project"):
            return {"default_branch": "main"}
        if "page=1" in url:
            return [_issue(i) for i in range(1, 100)] + [_issue(100, pull_request=True)]
        if "page=2" in url:
            return [_issue(101), _issue(102)]
        raise AssertionError(url)
    monkeypatch.setattr(issue_intake, "_github_request", fake_request)
    result = issue_intake.intake_repository_issues("https://github.com/acme/project")
    assert result["issue_count"] == 101
    assert result["complete"] is True
    assert result["pull_requests_excluded"] is True
    assert result["upstream_mutations"] == 0
    assert "state=all&per_page=100&page=1" in calls[1]
    assert "state=all&per_page=100&page=2" in calls[2]

def test_intake_supports_state_and_limit(monkeypatch):
    def fake_request(url, *, timeout):
        if url.endswith("/repos/acme/project"):
            return {"default_branch": "main"}
        assert "state=closed" in url
        return [_issue(1), _issue(2)]
    monkeypatch.setattr(issue_intake, "_github_request", fake_request)
    result = issue_intake.intake_repository_issues("acme/project", state="closed", limit=1)
    assert result["issue_count"] == 1
    assert result["requested_state"] == "closed"
    assert result["complete"] is False

def test_intake_validates_state_limit_and_timeout():
    for kwargs in ({"state": "merged"}, {"limit": 0}, {"limit": True}, {"timeout": 0}):
        try:
            issue_intake.intake_repository_issues("acme/project", **kwargs)
        except ValueError:
            continue
        raise AssertionError(f"expected ValueError for {kwargs!r}")
