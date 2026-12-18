"""Tests for the read-only AI ecosystem issue intake preset."""

from repoforge import issue_campaign
from repoforge.issue_benchmark import (
    AI_ECOSYSTEM_REPOSITORIES,
    run_ai_ecosystem_intake,
)


def test_ai_ecosystem_preset_covers_expected_public_repositories():
    assert AI_ECOSYSTEM_REPOSITORIES == (
        "openai/openai-python",
        "openai/openai-cookbook",
        "ollama/ollama",
        "godotengine/godot",
        "pytorch/pytorch",
        "tensorflow/tensorflow",
    )


def test_intake_uses_existing_campaign_in_read_only_mode(monkeypatch):
    captured = {}

    def fake_campaign(repositories, **kwargs):
        captured["repositories"] = repositories
        captured["kwargs"] = kwargs
        return {
            "results": [
                {
                    "issue_key": "ollama/ollama#41",
                    "issue": {"repository": "ollama/ollama", "number": 41},
                    "status": "discovered",
                },
                {
                    "issue_key": "ollama/ollama#41",
                    "issue": {"repository": "ollama/ollama", "number": 41},
                    "status": "discovered",
                },
                {
                    "issue_key": "godotengine/godot#99",
                    "issue": {"repository": "godotengine/godot", "number": 99},
                    "status": "discovered",
                },
            ]
        }

    monkeypatch.setattr(issue_campaign, "run_issue_campaign", fake_campaign)
    result = run_ai_ecosystem_intake(max_issues_per_repo=7)

    assert captured["repositories"] == list(AI_ECOSYSTEM_REPOSITORIES)
    assert captured["kwargs"]["max_issues_per_repo"] == 7
    assert captured["kwargs"]["prepare_forks"] is False
    assert captured["kwargs"]["apply"] is False
    assert captured["kwargs"]["run_tests"] is False
    assert captured["kwargs"]["open_prs"] is False
    assert result["issue_count"] == 2
    assert result["issue_counts_by_repository"]["ollama/ollama"] == 1
    assert result["issue_counts_by_repository"]["godotengine/godot"] == 1
    assert result["execution_performed"] is False
    assert result["upstream_mutations"] == 0


def test_intake_rejects_invalid_limits():
    for value in (0, 501, True, 1.5, "10"):
        try:
            run_ai_ecosystem_intake(max_issues_per_repo=value)
        except ValueError:
            continue
        raise AssertionError(f"expected ValueError for {value!r}")
