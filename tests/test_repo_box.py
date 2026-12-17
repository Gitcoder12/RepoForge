from pathlib import Path

from repoforge.repo_box import _repair_path_preview, build_repair_plan
from repoforge.repo_catalog import build_name_catalog, discover_name_catalog


def test_catalog_groups_common_repository_types_and_excludes_file_paths():
    catalog = build_name_catalog([
        {"name": "vision-lab", "language": "Python", "topics": ["computer-vision", "research"],
         "path": "src/private.py", "files": ["secret.py"]},
        {"name": "web-api", "language": "TypeScript", "topics": ["rest-api", "backend"]},
        {"name": "sim-engine", "language": "Rust", "topics": ["simulation", "game-development"]},
    ])
    categories = {row["category"]: row["repositories"] for row in catalog["categories"]}
    assert categories["AI / Machine Learning"] == ["vision-lab"]
    assert categories["APIs & Integrations"] == ["web-api"]
    assert categories["Games & Simulation"] == ["sim-engine"]
    assert "src/private.py" not in str(catalog)
    assert "secret.py" not in str(catalog)


def test_catalog_uses_repo_inventory_total_count_field():
    result = discover_name_catalog(
        "stars:>0",
        lambda *_args, **_kwargs: {
            "repositories": [{"name": "sample", "language": "Python"}],
            "partial": True,
            "total_count_reported": 250,
            "returned_count": 100,
            "pages_fetched": 1,
        },
    )
    assert result["source_total"] == 250
    assert result["partial"] is True
    assert result["returned_count"] == 100


def test_repair_preview_contains_exact_path_and_unified_diff(tmp_path: Path):
    (tmp_path / "src").mkdir()
    target = tmp_path / "src" / "app.py"
    target.write_text("value = 1\n", encoding="utf-8")
    preview = _repair_path_preview(
        tmp_path,
        {"type": "modify", "file": "src/app.py", "content": "value = 2\n"},
        "fix the constant",
    )
    assert preview["path"] == "src/app.py"
    assert preview["operation"] == "modify"
    assert "-value = 1" in preview["diff"]
    assert "+value = 2" in preview["diff"]
    assert preview["diff_status"] == "available"


def test_repair_plan_is_read_only_and_exposes_candidate_paths(tmp_path: Path, monkeypatch):
    from repoforge import forge

    class FakeWorkflow:
        def run(self, repo_path, request, **kwargs):
            return {"status": "plan_only", "context_files": ["src/app.py"], "actions": []}

    monkeypatch.setattr(forge, "ForgeWorkflow", FakeWorkflow)
    result = build_repair_plan(tmp_path, "repair app")
    assert result["repair_paths"][0]["path"] == "src/app.py"
    assert result["repair_plan_policy"]["files_modified"] is False
