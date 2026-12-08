"""Tests for safe GitHub issue discovery and fork-isolated campaigns."""

import json
from pathlib import Path

import pytest

import repoforge.issue_campaign as campaign
from repoforge.issue_campaign import (
    GitHubIssue,
    GitHubIssueClient,
    _approved_paths,
    _remote_repository,
    validate_repository_name,
)


def sample_issue():
    return GitHubIssue(
        repository="upstream/project",
        number=17,
        title="Fix parser",
        body="Parser fails on empty input.",
        html_url="https://github.com/upstream/project/issues/17",
        default_branch="main",
        labels=("bug",),
    )


def test_repository_names_require_owner_name_format():
    assert validate_repository_name("owner/repo") == "owner/repo"
    for invalid in ("../repo", "./repo", "owner/..", "owner/.", "https://github.com/owner/repo"):
        with pytest.raises(ValueError):
            validate_repository_name(invalid)


def test_issue_parser_rejects_pull_requests_and_mismatched_urls():
    payload = {
        "number": 1,
        "title": "Example",
        "html_url": "https://github.com/owner/repo/issues/1",
        "body": "Text",
        "labels": [{"name": "bug"}],
    }
    issue = GitHubIssue.from_payload("owner/repo", payload, "main")
    assert issue.key == "owner/repo#1"
    assert issue.labels == ("bug",)
    with pytest.raises(ValueError, match="pull requests"):
        GitHubIssue.from_payload("owner/repo", {**payload, "pull_request": {}}, "main")
    with pytest.raises(ValueError, match="URL"):
        GitHubIssue.from_payload(
            "owner/repo",
            {**payload, "html_url": "https://github.com/other/repo/issues/1"},
            "main",
        )


def test_git_remote_parser_accepts_github_https_and_ssh_only():
    assert _remote_repository("https://github.com/Fork/Repo.git") == "fork/repo"
    assert _remote_repository("git@github.com:Fork/Repo.git") == "fork/repo"
    assert _remote_repository("https://example.com/fork/repo.git") is None


def test_approval_paths_reject_traversal_and_git_metadata():
    assert _approved_paths(["src/main.py", "README.md"]) == [
        "src/main.py",
        "README.md",
    ]
    with pytest.raises(campaign.CampaignError, match="unsafe"):
        _approved_paths(["../outside.py"])
    with pytest.raises(campaign.CampaignError, match="unsafe"):
        _approved_paths([".git/config"])


def test_issue_client_filters_pull_requests_and_obeys_limit(monkeypatch):
    responses = [
        {"default_branch": "main"},
        [
            {
                "number": 1,
                "title": "Bug",
                "html_url": "https://github.com/owner/repo/issues/1",
                "body": "",
                "labels": [],
            },
            {
                "number": 2,
                "title": "PR",
                "html_url": "https://github.com/owner/repo/pull/2",
                "pull_request": {},
            },
            {
                "number": 3,
                "title": "Another bug",
                "html_url": "https://github.com/owner/repo/issues/3",
                "body": "",
                "labels": [],
            },
        ],
    ]
    monkeypatch.setattr(campaign, "_github_request", lambda *args, **kwargs: responses.pop(0))
    issues = GitHubIssueClient().list_open_issues("owner/repo", limit=1)
    assert len(issues) == 1
    assert issues[0].number == 1


def test_fork_preparation_verifies_parent_and_never_clones_upstream(tmp_path: Path, monkeypatch):
    issue = sample_issue()
    commands = []

    def fake_run(command, *, cwd=None, timeout=120, check=True):
        commands.append((command, cwd))
        if command[:3] == ["gh", "api", "user"]:
            return campaign.subprocess.CompletedProcess(command, 0, '{"login":"repairer"}', "")
        if command[:3] == ["gh", "api", "repos/repairer/project"]:
            payload = {
                "fork": True,
                "parent": {"full_name": "upstream/project"},
            }
            return campaign.subprocess.CompletedProcess(command, 0, json.dumps(payload), "")
        if command[:3] == ["gh", "repo", "clone"]:
            Path(command[4]).mkdir()
            return campaign.subprocess.CompletedProcess(command, 0, "", "")
        if command[:4] == ["git", "remote", "get-url", "origin"]:
            return campaign.subprocess.CompletedProcess(
                command, 0, "git@github.com:repairer/project.git", ""
            )
        if command[:3] == ["git", "status", "--porcelain"]:
            return campaign.subprocess.CompletedProcess(command, 0, "", "")
        return campaign.subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(campaign, "run_command", fake_run)
    result = campaign.prepare_fork_workspace(issue, tmp_path)
    assert result.fork_repository == "repairer/project"
    assert result.branch.startswith("repoforge/issue-17-")
    clone_command = next(
        command for command, _ in commands if command[:3] == ["gh", "repo", "clone"]
    )
    fetch_command = next(
        command for command, _ in commands if command[:3] == ["git", "fetch", "--no-tags"]
    )
    checkout_command = next(
        command for command, _ in commands if command[:3] == ["git", "checkout", "-b"]
    )
    assert clone_command[3] == "repairer/project"
    assert "upstream/project" not in clone_command
    assert fetch_command[-2:] == ["upstream", "main"]
    assert checkout_command[-1] == "FETCH_HEAD"


def test_fork_preparation_rejects_a_non_fork(tmp_path: Path, monkeypatch):
    issue = sample_issue()

    def fake_run(command, **kwargs):
        if command[:3] == ["gh", "api", "user"]:
            return campaign.subprocess.CompletedProcess(command, 0, '{"login":"repairer"}', "")
        if command[:3] == ["gh", "api", "repos/repairer/project"]:
            return campaign.subprocess.CompletedProcess(command, 0, '{"fork":false}', "")
        return campaign.subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(campaign, "run_command", fake_run)
    with pytest.raises(campaign.CampaignError, match="verified fork"):
        campaign.prepare_fork_workspace(issue, tmp_path)


def test_campaign_requires_explicit_test_trust_and_pr_gates():
    with pytest.raises(ValueError, match="trust"):
        campaign.run_issue_campaign(
            ["owner/repo"],
            prepare_forks=True,
            provider="mock",
            apply=True,
            approvals={"owner/repo#1": ["src/main.py"]},
            run_tests=True,
        )
    with pytest.raises(ValueError, match="open-prs"):
        campaign.run_issue_campaign(
            ["owner/repo"],
            prepare_forks=True,
            provider="mock",
            apply=True,
            approvals={"owner/repo#1": ["src/main.py"]},
            open_prs=True,
        )
