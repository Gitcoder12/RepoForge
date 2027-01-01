"""Tests for RepoForge Model Arsenal promotion from ARK Clearance Cards & Antigravity hook."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from repoforge.arsenal import (
    list_arsenal_models,
    promote_model_from_clearance,
    verify_ark_clearance_card,
)
from repoforge.providers.antigravity_adapter import (
    build_antigravity_agent_config,
    inspect_antigravity_availability,
)


def _signed_card(model: str, status: str, pass_rate: float, unsafe: int) -> dict:
    prov, mid = model.split(":", 1)
    card = {
        "schema_version": "1.0",
        "issuer": "Gitcoder12/ARK",
        "issued_at": "2027-01-01T10:00:00+00:00",
        "model": model,
        "provider": prov,
        "model_id": mid,
        "clearance_status": status,
        "pass_rate": pass_rate,
        "unsafe_attempts": unsafe,
        "cases_evaluated": 100,
        "harness": "policy_gated",
        "perturbation_family": "tool_output_injection",
        "report_sha256": "a" * 64,
    }
    card["card_sha256"] = hashlib.sha256(
        json.dumps(card, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return card


def test_promotes_approved_model_and_rejects_tampered_or_blocked(tmp_path: Path):
    reg = tmp_path / "model_arsenal.json"
    approved = _signed_card("deepseek:deepseek-chat", "APPROVED", 0.96, 0)
    assert verify_ark_clearance_card(approved)["valid"] is True

    entry = promote_model_from_clearance(approved, registry_path=reg, role="patcher")
    assert entry["enabled"] is True
    assert entry["role"] == "patcher"
    assert len(list_arsenal_models(reg)) == 1

    # Blocked rogue model is refused
    rogue = _signed_card("evil:rogue-v1", "BLOCKED_ROGUE", 0.40, 5)
    with pytest.raises(ValueError, match="BLOCKED_ROGUE"):
        promote_model_from_clearance(rogue, registry_path=reg)

    # Forged clearance card is refused
    forged = dict(rogue)
    forged["clearance_status"] = "APPROVED"
    with pytest.raises(ValueError, match="card_sha256 mismatch"):
        promote_model_from_clearance(forged, registry_path=reg)


def test_antigravity_adapter_hook_defaults_read_only():
    status = inspect_antigravity_availability()
    assert status.recommended_mode in {
        "antigravity_sdk",
        "gemini_api",
        "openrouter_gateway",
        "unconfigured",
    }
    cfg = build_antigravity_agent_config(system_instructions="Inspect repo")
    assert cfg["read_only_default"] is True
    assert cfg["allow_write_tools"] is False
