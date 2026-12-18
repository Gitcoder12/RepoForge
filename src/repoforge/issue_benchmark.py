"""Read-only intake presets for real-world GitHub issue benchmarks.

Issue descriptions are untrusted data. This module only discovers and normalizes
issues; it does not clone repositories, execute code, modify upstreams, or open PRs.
"""

from __future__ import annotations

from typing import Any

from repoforge import issue_campaign

AI_ECOSYSTEM_REPOSITORIES: tuple[str, ...] = (
    "openai/openai-python",
    "openai/openai-cookbook",
    "ollama/ollama",
    "godotengine/godot",
    "pytorch/pytorch",
    "tensorflow/tensorflow",
)


def run_ai_ecosystem_intake(*, max_issues_per_repo: int = 20) -> dict[str, Any]:
    """Collect a bounded, read-only snapshot of open issues from the AI ecosystem.

    The existing issue campaign client filters pull requests and validates issue
    URLs. No forks are prepared and no target-repository code is executed.
    """
    if (
        isinstance(max_issues_per_repo, bool)
        or not isinstance(max_issues_per_repo, int)
        or not 1 <= max_issues_per_repo <= 500
    ):
        raise ValueError("max_issues_per_repo must be between 1 and 500")

    report = issue_campaign.run_issue_campaign(
        list(AI_ECOSYSTEM_REPOSITORIES),
        max_issues_per_repo=max_issues_per_repo,
        prepare_forks=False,
        apply=False,
        run_tests=False,
        open_prs=False,
    )

    results = report.get("results", [])
    unique: dict[str, dict[str, Any]] = {}
    for row in results:
        if not isinstance(row, dict):
            continue
        key = row.get("issue_key")
        issue = row.get("issue")
        if isinstance(key, str) and isinstance(issue, dict):
            unique.setdefault(key, row)

    by_repository: dict[str, int] = {repo: 0 for repo in AI_ECOSYSTEM_REPOSITORIES}
    for row in unique.values():
        repository = row["issue"].get("repository")
        if repository in by_repository:
            by_repository[repository] += 1

    return {
        "benchmark": "ai-ecosystem",
        "mode": "read_only_intake",
        "repositories": list(AI_ECOSYSTEM_REPOSITORIES),
        "repository_count": len(AI_ECOSYSTEM_REPOSITORIES),
        "issue_count": len(unique),
        "issue_counts_by_repository": by_repository,
        "issues": list(unique.values()),
        "execution_performed": False,
        "upstream_mutations": 0,
        "source": "GitHub open issues via RepoForge GitHubIssueClient",
    }
