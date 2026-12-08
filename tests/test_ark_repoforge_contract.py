import json
from pathlib import Path


CONTRACT_DIR = Path(__file__).parents[1] / "integrations" / "ark-x-repoforge"



def test_repair_manifest_schema_is_valid_json_and_versioned():
    schema = json.loads((CONTRACT_DIR / "repair-manifest.schema.json").read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("2020-12/schema")
    assert schema["title"] == "ARK × RepoForge Repair Manifest"
    assert schema["additionalProperties"] is False
    assert "contract_version" in schema["required"]


def test_repair_manifest_contract_keeps_system_authority_separate():
    readme = (CONTRACT_DIR / "README.md").read_text(encoding="utf-8")
    assert "RepoForge owns execution" in readme
    assert "ARK owns evaluation" in readme
    assert "No automatic merge" in readme
    assert "Contract foundation only" in readme


def test_schema_requires_isolated_repair_and_human_merge():
    schema = json.loads((CONTRACT_DIR / "repair-manifest.schema.json").read_text(encoding="utf-8"))
    repair = schema["properties"]["repair"]
    safety = schema["properties"]["safety"]
    assert repair["properties"]["branch"]["pattern"].startswith("^repoforge/repair/")
    assert safety["properties"]["original_branch_untouched"]["const"] is True
    assert safety["properties"]["human_merge_required"]["const"] is True
