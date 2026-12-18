from __future__ import annotations
import json
import pytest
from repoforge.observability import ModuleDescriptor, RepositoryStore, normalize_repository_id

def make_store(tmp_path):
    return RepositoryStore(tmp_path / "observability.sqlite3")

def test_normalizes_github_and_other_provider_urls():
    assert normalize_repository_id("Owner/Repo.git") == "github.com/owner/repo"
    assert normalize_repository_id("https://github.com/Owner/Repo.git") == "github.com/owner/repo"
    assert normalize_repository_id("https://gitlab.com/group/project") == "gitlab.com/group/project"

def test_unlimited_registry_accepts_unrelated_repositories(tmp_path):
    store=make_store(tmp_path)
    for name in ("Gitcoder12/ARK","Gitcoder12/RepoForge","Gitcoder12/Pipe-Web",
                 "someone/another-project","gitlab.com/group/private-project"):
        store.register_repository(name)
    assert store.summary()["repositories"] == 5

def test_upsert_preserves_creation_time(tmp_path):
    store=make_store(tmp_path)
    first=store.register_repository("owner/repo",display_name="First")
    second=store.register_repository("owner/repo",display_name="Renamed",default_branch="trunk")
    assert second["display_name"] == "Renamed"
    assert second["created_at"] == first["created_at"]

def test_modules_group_by_category_and_are_repo_scoped(tmp_path):
    store=make_store(tmp_path); store.register_repository("owner/one"); store.register_repository("owner/two")
    store.register_module("owner/one",ModuleDescriptor("scanner","Scanner","security"))
    store.register_module("owner/one",ModuleDescriptor("pytest","Test Runner","testing"))
    store.register_module("owner/two",ModuleDescriptor("map","Map Layers","geospatial"))
    assert [m["module_id"] for m in store.list_modules("owner/one",category="security")] == ["scanner"]
    assert len(store.list_modules("owner/two")) == 1

def test_events_are_repo_scoped_and_filterable(tmp_path):
    store=make_store(tmp_path); store.register_repository("owner/one"); store.register_repository("owner/two")
    store.append_event("owner/one",category="testing",event_type="test_run",title="Suite passed",
                       details={"passed":18})
    store.append_event("owner/two",category="security",event_type="scan",title="Secret warning",severity="warning")
    assert len(store.list_events("owner/one")) == 1
    assert len(store.list_events(category="security")) == 1
    assert store.list_events("owner/one")[0]["details"] == {"passed":18}

def test_jsonl_export_roundtrip(tmp_path):
    store=make_store(tmp_path); store.register_repository("owner/repo")
    store.append_event("owner/repo",category="repair",event_type="patch",title="Patch proposed",
                       status="fixed_unverified")
    output=tmp_path/"out"/"events.jsonl"
    assert store.export_jsonl(output,identifier="owner/repo") == 1
    rows=[json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["status"] == "fixed_unverified"

def test_rejects_bad_severity_and_non_json_payload(tmp_path):
    store=make_store(tmp_path); store.register_repository("owner/repo")
    with pytest.raises(ValueError):
        store.append_event("owner/repo",category="testing",event_type="test",title="Bad",severity="fatal")
    with pytest.raises(ValueError):
        store.append_event("owner/repo",category="testing",event_type="test",title="Bad",details={"x":object()})

def test_custom_categories_are_extensible(tmp_path):
    store=make_store(tmp_path); store.register_repository("owner/repo")
    store.register_module("owner/repo",ModuleDescriptor("custom","Custom Module","quantum-simulation"))
    assert store.list_modules("owner/repo")[0]["category"] == "quantum-simulation"

def test_rejects_invalid_ids():
    with pytest.raises(ValueError): normalize_repository_id("")
    with pytest.raises(ValueError): normalize_repository_id("owner/../repo")
