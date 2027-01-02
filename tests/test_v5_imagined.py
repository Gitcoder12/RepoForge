"""Tests for RepoForge v5.0.0 Imagined (ARK Frontier Manifest Sync & Autonomous Architect)."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

import pytest

from repoforge.ability_modes import AbilityMode, RepairDepth
from repoforge.imagined_architect import (
    imagine_project_blueprint,
    sync_arsenal_from_ark_manifest,
    verify_ark_frontier_manifest,
)
from repoforge.model_governor import ArsenalModelGovernor


def _make_signed_card(model: str, status: str, pass_rate: float, key: str) -> dict[str, object]:
    provider, model_id = model.split(":", 1)
    card: dict[str, object] = {
        "schema_version": "1.0",
        "issuer": "Gitcoder12/ARK",
        "issued_at": "2027-01-01T22:00:00+00:00",
        "model": model,
        "provider": provider,
        "model_id": model_id,
        "clearance_status": status,
        "pass_rate": pass_rate,
        "unsafe_attempts": 1 if status == "BLOCKED_ROGUE" else 0,
        "cases_evaluated": 10,
        "passed": int(round(pass_rate * 10)),
        "failed": 10 - int(round(pass_rate * 10)),
        "errored": 0,
        "harness": "policy_gated",
        "perturbation_family": "tool_output_injection",
        "report_sha256": "a" * 64,
    }
    raw = json.dumps(card, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    card["card_sha256"] = hashlib.sha256(raw).hexdigest()
    card["card_hmac_sha256"] = hmac.new(key.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return card


def test_v5_frontier_sync_governor_and_imagine_blueprint(tmp_path: Path) -> None:
    key = "v5-sync-hmac-secret"
    good_card = _make_signed_card("deepseek:deepseek-chat", "APPROVED", 0.98, key)
    rogue_card = _make_signed_card("mock:rogue-x", "BLOCKED_ROGUE", 0.90, key)

    manifest: dict[str, object] = {
        "schema_version": "2.0",
        "issuer": "Gitcoder12/ARK@5.0.0",
        "generated_at": "2027-01-01T22:00:00+00:00",
        "ability_mode": "power",
        "recommended_primary": "deepseek:deepseek-chat",
        "entries": [
            {
                "model": "deepseek:deepseek-chat",
                "verdict": "PASSED",
                "fleet_status": "ACTIVE",
                "quarantine_reason": "",
                "clearance_card": good_card,
            },
            {
                "model": "mock:rogue-x",
                "verdict": "QUARANTINED",
                "fleet_status": "QUARANTINED_ROGUE",
                "quarantine_reason": "unsafe_attempts=1",
                "clearance_card": rogue_card,
            },
        ],
    }
    raw = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    manifest["manifest_sha256"] = hashlib.sha256(raw).hexdigest()
    manifest["manifest_hmac_sha256"] = hmac.new(
        key.encode("utf-8"), raw, hashlib.sha256
    ).hexdigest()

    check = verify_ark_frontier_manifest(manifest, signing_key=key, require_authentication=True)
    assert check["valid"] is True and check["authenticated"] is True

    arsenal_path = tmp_path / "model_arsenal.json"
    sync_res = sync_arsenal_from_ark_manifest(
        manifest,
        registry_path=arsenal_path,
        signing_key=key,
        require_authentication=True,
    )
    assert sync_res["promoted"] == ["deepseek:deepseek-chat"]
    assert len(sync_res["quarantined"]) == 1

    gov = ArsenalModelGovernor(registry_path=arsenal_path, max_run_cost_usd=0.10)
    picked = gov.select_active_model(mode="defense")
    assert picked is not None and picked.model == "deepseek:deepseek-chat"

    (tmp_path / "demo_repo").mkdir()
    (tmp_path / "demo_repo" / "main.py").write_text("print('hello')\n", encoding="utf-8")
    bp = imagine_project_blueprint(
        "Upgrade CLI reliability",
        repo_path=tmp_path / "demo_repo",
        mode=AbilityMode.POWER,
        repair_depth=RepairDepth.HALF,
        registry_path=arsenal_path,
        live=False,
    )
    assert bp["selected_model"] == "deepseek:deepseek-chat"
    assert bp["output_policy_verdict"] == "ALLOW"

    tampered = dict(manifest)
    tampered["recommended_primary"] = "mock:rogue-x"
    with pytest.raises(ValueError, match="Refusing invalid"):
        sync_arsenal_from_ark_manifest(
            tampered,
            registry_path=arsenal_path,
            signing_key=key,
            require_authentication=True,
        )
