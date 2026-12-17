from repoforge.repo_catalog import discover_name_catalog


def test_global_catalog_excludes_private_archived_and_owner_repositories():
    def discover(*_args, **_kwargs):
        return {
            "repositories": [
                {"owner": "someone", "name": "public-ai", "private": False, "archived": False,
                 "language": "Python", "topics": ["machine-learning"]},
                {"owner": "Gitcoder12", "name": "my-project", "private": False, "archived": False,
                 "language": "Python"},
                {"owner": "someone", "name": "private-project", "private": True, "archived": False,
                 "language": "Python"},
                {"owner": "someone", "name": "old-project", "private": False, "archived": True,
                 "language": "Python"},
            ],
            "partial": True,
            "total_count_reported": 4,
            "returned_count": 4,
            "pages_fetched": 1,
        }
    result = discover_name_catalog(
        "stars:>0 is:public archived:false",
        discover,
    )
    names = str(result["categories"])
    assert "public-ai" in names
    assert "my-project" not in names
    assert "private-project" not in names
    assert "old-project" not in names
    assert result["scope"] == "global_public_github_repositories"
    assert result["excluded_private"] is True
    assert result["excluded_archived"] is True
