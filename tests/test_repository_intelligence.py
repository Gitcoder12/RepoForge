from __future__ import annotations

import json

import pytest

from repoforge.repository_intelligence import (
    RepositoryCatalog,
    build_evolution_plan,
    clone_repository,
    inspect_repository,
    normalize_github_url,
)


def test_normalize_github_repository():
    assert normalize_github_url("https://github.com/owner/project") == (
        "owner/project",
        "https://github.com/owner/project.git",
    )
    assert normalize_github_url("owner/project")[0] == "owner/project"


@pytest.mark.parametrize("value", ["git://github.com/a/b", "https://evil.example/a/b", "owner"])
def test_rejects_non_github_or_invalid_urls(value):
    with pytest.raises(ValueError):
        normalize_github_url(value)


def test_catalog_add_and_deduplicate(tmp_path):
    catalog = RepositoryCatalog(tmp_path / "catalog.json")
    first = catalog.add("owner/project", category="Tools")
    second = catalog.add("https://github.com/owner/project")
    assert first == second
    assert len(catalog.list()) == 1
    assert catalog.list(category="tools")[0]["full_name"] == "owner/project"


def test_import_version_archive_manifest(tmp_path):
    archive = tmp_path / "archive"
    (archive / "data").mkdir(parents=True)
    (archive / "data" / "software.json").write_text(
        json.dumps([
            {"name": "Example", "repository": "owner/example", "category": "Tools"},
            {"name": "Invalid", "repository": "not-a-repo"},
        ]),
        encoding="utf-8",
    )
    result = RepositoryCatalog(tmp_path / "catalog.json").import_version_archive(archive)
    assert result["added"] == 1
    assert result["total_in_archive"] == 2


def test_inspection_is_read_only_and_reports_signals(tmp_path):
    (tmp_path / "README.md").write_text("# Example", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_app.py").write_text("def test_ok(): pass", encoding="utf-8")
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "ci.yml").write_text("name: ci", encoding="utf-8")
    before = sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("*"))
    report = inspect_repository(tmp_path)
    after = sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("*"))
    assert before == after
    assert report["signals"]["readme"] is True
    assert report["signals"]["tests_detected"] is True
    assert report["signals"]["ci_detected"] is True
    assert report["summary"]["source_files"] == 1


def test_evolution_plan_is_review_only():
    plan = build_evolution_plan({
        "repository_path": "/tmp/repo",
        "recommendations": [{"id": "tests", "priority": "normal", "title": "Add tests"}],
    })
    assert plan["mode"] == "plan-only"
    assert plan["automatic_fixes"] == 0
    assert plan["items"][0]["mutation_allowed"] is False


def test_clone_refuses_existing_destination(tmp_path):
    destination = tmp_path / "owner-project"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        clone_repository("owner/project", tmp_path)



def test_archive_import_skips_invalid_optional_field_types(tmp_path):
    archive = tmp_path / "archive"
    (archive / "data").mkdir(parents=True)
    (archive / "data" / "software.json").write_text(
        json.dumps([
            {"repository": "owner/invalid", "category": None, "description": None},
            {"repository": "owner/valid", "category": "Tools"},
        ]),
        encoding="utf-8",
    )
    result = RepositoryCatalog(tmp_path / "catalog.json").import_version_archive(archive)
    assert result["added"] == 1
    assert result["already_present_or_invalid"] == 1


def test_inspection_file_limit_counts_oversized_files(tmp_path):
    for index in range(5):
        (tmp_path / f"large-{index}.bin").write_bytes(b"x" * 20)
    report = inspect_repository(tmp_path, max_files=2, max_file_bytes=1)
    assert report["summary"]["files_scanned"] == 2
    assert report["summary"]["skipped_large_files"] == 2
    assert report["summary"]["file_limit_reached"] is True


def test_nested_license_does_not_count_as_root_license(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "LICENSE").write_text("license", encoding="utf-8")
    report = inspect_repository(tmp_path)
    assert report["signals"]["license"] is False


def test_catalog_tracks_clone_path_and_latest_audit(tmp_path):
    catalog = RepositoryCatalog(tmp_path / "catalog.json")
    workspace = tmp_path / "workspace" / "owner-project"
    workspace.mkdir(parents=True)
    catalog.add("owner/project")
    catalog.update_workspace_path("owner/project", workspace)
    audit = {
        "generated_at": "2026-12-07T00:00:00+00:00",
        "summary": {"files_scanned": 4},
        "signals": {"readme": True},
        "recommendations": [{"id": "tests"}],
    }
    assert catalog.record_audit_for_workspace(workspace, audit) is True
    item = catalog.list()[0]
    assert item["workspace_path"] == str(workspace.resolve())
    assert item["latest_audit"]["summary"]["files_scanned"] == 4
    assert item["latest_audit"]["recommendations_count"] == 1
