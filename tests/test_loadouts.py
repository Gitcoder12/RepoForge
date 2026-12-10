import json
from pathlib import Path

import pytest

from repoforge.loadouts import (
    LoadoutError,
    activate,
    canonical_hash,
    validate_loadout,
)


def sample():
    slots = {
        "mission": {"goal": "inspect", "mode": "inspect"},
        "models": {
            "primary": None,
            "reviewers": [],
            "min_independent_reviews": 0,
        },
        "routing": {
            "strategy": "single",
            "fallbacks": [],
            "timeout_seconds": 30,
            "retry_limit": 0,
        },
        "languages": {
            "enabled": ["Python"],
            "auto_detect": True,
            "ambiguity_policy": "block",
        },
        "scope": {
            "repositories": [],
            "include": [],
            "exclude": [],
            "max_files": 100,
        },
        "tools": {
            "enabled": ["read"],
            "network": False,
            "execute_target_code": False,
            "write_files": False,
        },
        "safety": {
            "profile": "strict",
            "approval": "read_only",
            "on_warning": "pause",
            "on_stop": "immediate_pause",
            "rollback": "none",
        },
        "measurements": {
            "owner": "user",
            "proposed_by_models": True,
            "metrics": [],
        },
        "evidence": {
            "record_passes": True,
            "record_failures": True,
            "record_skips": True,
            "redact_secrets": True,
            "publish": False,
        },
        "hardware": {
            "enabled": False,
            "profile": None,
            "interlocks_verified": False,
            "emergency_stop_verified": False,
            "operator_supervised": False,
        },
    }
    return {
        "schema": "ecosystem-loadout/v1",
        "name": "safe",
        "description": "test",
        "slots": slots,
        "safety_floor": {
            "models_cannot_approve": True,
            "stop_is_veto": True,
            "preview_default": True,
            "no_implicit_permission_expansion": True,
        },
    }


def test_valid_profile_and_stable_hash():
    data = sample()
    assert validate_loadout(data) == []
    assert canonical_hash(data) == canonical_hash(data)


def test_unknown_slot_rejected():
    data = sample()
    data["slots"]["surprise"] = {}
    assert any("exactly" in error for error in validate_loadout(data))


def test_safety_floor_cannot_be_disabled():
    data = sample()
    data["safety_floor"]["stop_is_veto"] = False
    assert any("stop_is_veto" in error for error in validate_loadout(data))


def test_hardware_requires_all_interlocks():
    data = sample()
    data["slots"]["mission"]["mode"] = "hardware_in_loop"
    data["slots"]["hardware"]["enabled"] = True
    assert any(
        "hardware mode requires" in error for error in validate_loadout(data)
    )


def test_activation_is_explicit_and_does_not_grant_permissions(tmp_path: Path):
    profile = tmp_path / "safe.json"
    profile.write_text(json.dumps(sample()), encoding="utf-8")
    result = activate(profile, state_dir=tmp_path / "state")
    record = json.loads(Path(result["active_file"]).read_text(encoding="utf-8"))
    assert record["permissions_granted"] is False
    assert record["sha256"] == result["sha256"]


def test_invalid_profile_cannot_activate(tmp_path: Path):
    profile = tmp_path / "bad.json"
    data = sample()
    data["safety_floor"]["preview_default"] = False
    profile.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(LoadoutError):
        activate(profile, state_dir=tmp_path / "state")
