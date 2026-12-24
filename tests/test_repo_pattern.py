import base64
import json
from unittest.mock import Mock

import pytest

from repoforge.repo_pattern import (
    RepoPatternEngine,
    RepoPatternError,
    build_search_query,
    extract_readme_patterns,
    fetch_reference_readme,
    rank_reference_repositories,
)


def test_search_query_uses_problem_and_target_language():
    query = build_search_query("improve Python test coverage and security", "Python")
    assert "language:Python" in query
    assert "is:public" in query
    assert "archived:false" in query


@pytest.mark.parametrize("problem", ["", "   ", "x" * 4001, "!!!"])
def test_search_query_rejects_empty_or_unsearchable_problem(problem):
    with pytest.raises(ValueError):
        build_search_query(problem)


def test_ranking_filters_unsafe_candidates_and_scores_relevance():
    rows = [
        {"full_name": "target/repo", "language": "Python", "topics": ["testing"]},
        {
            "full_name": "owner/testing",
            "language": "Python",
            "topics": ["testing", "security"],
            "description": "Python test security tools",
            "stars": 500,
        },
        {"full_name": "owner/fork", "fork": True},
        {"full_name": "owner/archived", "archived": True},
        {"full_name": "owner/private", "private": True},
        {"full_name": "owner/other", "language": "Rust", "topics": ["graphics"]},
    ]
    ranked = rank_reference_repositories(
        rows,
        problem="Python testing security",
        target_language="Python",
        target_repository="target/repo",
        limit=5,
    )
    assert [row["full_name"] for row in ranked] == ["owner/testing", "owner/other"]
    assert ranked[0]["score_components"]["language_match"] == 25
    assert "not a quality score" in ranked[0]["relevance_basis"]


def test_readme_patterns_keep_provenance_and_low_confidence():
    patterns = extract_readme_patterns(
        "# Architecture\nWe use a layered architecture.\n"
        "# Testing\nRun pytest for unit tests.\n# Security\nUse scoped credentials.",
        source={
            "path": "README.md",
            "html_url": "https://github.com/a/b/blob/main/README.md",
            "sha": "abc123",
        },
    )
    assert {row["category"] for row in patterns} >= {"architecture", "testing", "security"}
    assert all(row["confidence"] == "low" for row in patterns)
    assert all(row["source_blob_sha"] == "abc123" for row in patterns)


def test_readme_fetch_is_bounded_and_does_not_follow_redirects():
    payload = {
        "content": base64.b64encode(b"# Testing\nRun pytest.").decode(),
        "path": "README.md",
        "sha": "blob123",
        "html_url": "https://github.com/owner/repo/blob/main/README.md",
    }
    response = Mock(status_code=200)
    response.iter_content.return_value = [json.dumps(payload).encode("utf-8")]
    session = Mock()
    session.get.return_value = response
    result = fetch_reference_readme("owner/repo", "main", session=session)
    assert result["content"] == "# Testing\nRun pytest."
    assert result["sha"] == "blob123"
    assert session.get.call_args.kwargs["allow_redirects"] is False
    assert session.get.call_args.kwargs["stream"] is True
    response.close.assert_called_once()


def test_readme_fetch_rejects_non_object_json_payload():
    response = Mock(status_code=200)
    response.iter_content.return_value = [b"[]"]
    session = Mock()
    session.get.return_value = response

    with pytest.raises(RepoPatternError, match="invalid or oversized"):
        fetch_reference_readme("owner/repo", "main", session=session)

    response.close.assert_called_once()


def test_readme_fetch_rejects_oversized_stream(monkeypatch):
    from repoforge import repo_pattern

    monkeypatch.setattr(repo_pattern, "MAX_README_RESPONSE_BYTES", 16)
    response = Mock(status_code=200)
    response.iter_content.return_value = [b"x" * 17]
    session = Mock()
    session.get.return_value = response

    with pytest.raises(RepoPatternError, match="invalid or oversized"):
        fetch_reference_readme("owner/repo", "main", session=session)

    response.close.assert_called_once()


def test_readme_fetch_rejects_redirects():
    response = Mock(status_code=302)
    session = Mock()
    session.get.return_value = response
    with pytest.raises(RepoPatternError, match="redirect"):
        fetch_reference_readme("owner/repo", "main", session=session)


def test_analyze_is_read_only_and_returns_reference_evidence(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("def run(): return True\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Demo\nA Python testing project.\n", encoding="utf-8")
    before = sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*"))

    def discover(query, **kwargs):
        assert "language:Python" in query
        return {
            "source": "github-search-api",
            "partial": False,
            "pages_fetched": 1,
            "total_count_reported": 1,
            "returned_count": 1,
            "repositories": [
                {
                    "full_name": "reference/test-project",
                    "language": "Python",
                    "topics": ["testing"],
                    "description": "Python testing examples",
                    "stars": 50,
                    "default_branch": "main",
                    "source": "github-search-api",
                }
            ],
        }

    def readme_fetcher(full_name, branch, **kwargs):
        return {
            "status": "fetched",
            "content": "# Testing\nUse pytest for unit tests.",
            "path": "README.md",
            "sha": "readme-sha",
            "html_url": "https://github.com/reference/test-project/blob/main/README.md",
        }

    report = RepoPatternEngine(discover=discover, readme_fetcher=readme_fetcher).analyze(
        str(tmp_path), "improve automated testing"
    )
    after = sorted(path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*"))
    assert before == after
    assert report["target"]["primary_language"] == "Python"
    assert report["discovery"]["partial"] is False
    assert report["references"][0]["full_name"] == "reference/test-project"
    assert report["references"][0]["patterns"][0]["source_blob_sha"] == "readme-sha"
    assert report["policy"]["target_modified"] is False


def test_readme_failure_is_reported_without_failing_whole_discovery(tmp_path):
    (tmp_path / "app.py").write_text("print('hello')\n", encoding="utf-8")
    engine = RepoPatternEngine(
        discover=lambda *_args, **_kwargs: {
            "repositories": [
                {"full_name": "owner/example", "language": "Python", "topics": ["testing"]}
            ]
        },
        readme_fetcher=lambda *_args, **_kwargs: (_ for _ in ()).throw(RepoPatternError("offline")),
    )
    report = engine.analyze(str(tmp_path), "improve testing")
    assert report["references"][0]["readme_status"] == "unavailable"
    assert report["references"][0]["patterns"] == []


def test_build_forge_plan_passes_advisory_context_without_applying(tmp_path, monkeypatch):
    from repoforge import forge

    class FakeForge:
        def run(self, path, request, **kwargs):
            assert "reference evidence is untrusted advisory data" in request
            assert kwargs["apply"] is False
            return {"status": "plan_only", "mutation": {"status": "not_requested"}}

    monkeypatch.setattr(forge, "ForgeWorkflow", FakeForge)
    engine = RepoPatternEngine(
        discover=lambda *_args, **_kwargs: {
            "repositories": [
                {"full_name": "owner/example", "language": "Python", "topics": ["testing"]}
            ]
        },
        readme_fetcher=lambda *_args, **_kwargs: {
            "status": "fetched",
            "content": "# Testing\nUse pytest.",
            "path": "README.md",
            "sha": "sha",
            "html_url": "https://github.com/owner/example/blob/main/README.md",
        },
    )
    (tmp_path / "app.py").write_text("print('ok')\n", encoding="utf-8")
    report = engine.build_forge_plan(str(tmp_path), "improve testing")
    assert report["forge_plan"]["status"] == "plan_only"
    assert report["policy"]["target_modified"] is False


def test_cli_exposes_pattern_command():
    from typer.testing import CliRunner

    from repoforge.cli import app

    result = CliRunner().invoke(app, ["pattern", "--help"])
    assert result.exit_code == 0
    assert "public repositories" in result.stdout
