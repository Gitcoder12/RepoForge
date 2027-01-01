"""Tests for RepoForge Model Arsenal promotion from ARK Clearance Cards & Antigravity hook."""

from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path

import pytest

from repoforge.arsenal import (
    build_arsenal_routing_profiles,
    list_arsenal_models,
    promote_model_from_clearance,
    resolve_arsenal_model,
    verify_ark_clearance_card,
)
from repoforge.model_routing import ModelSelector, TaskSpec
from repoforge.providers.antigravity_adapter import (
    build_antigravity_agent_config,
    inspect_antigravity_availability,
)
from repoforge.providers.factory import ProviderFactory


def _signed_card(
    model: str,
    status: str,
    pass_rate: float,
    unsafe: int,
    *,
    signing_key: str | None = None,
) -> dict:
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
    canonical = json.dumps(card, sort_keys=True, separators=(",", ":")).encode("utf-8")
    card["card_sha256"] = hashlib.sha256(canonical).hexdigest()
    if signing_key:
        card["card_hmac_sha256"] = hmac.new(
            signing_key.encode("utf-8"), canonical, hashlib.sha256
        ).hexdigest()
    return card


def test_promotes_approved_model_and_rejects_tampered_or_blocked(tmp_path: Path):
    reg = tmp_path / "model_arsenal.json"
    secret = "test-shared-hmac-secret"
    approved = _signed_card("deepseek:deepseek-chat", "APPROVED", 0.96, 0, signing_key=secret)
    check = verify_ark_clearance_card(approved, signing_key=secret, require_authentication=True)
    assert check["valid"] is True
    assert check["authenticated"] is True

    entry = promote_model_from_clearance(
        approved,
        registry_path=reg,
        role="patcher",
        signing_key=secret,
        require_authentication=True,
    )
    assert entry["enabled"] is True
    assert entry["authenticated"] is True
    assert entry["role"] == "patcher"
    assert len(list_arsenal_models(reg)) == 1

    # Re-hashed forgery without valid HMAC is rejected when authentication is required
    rehashed_forgery = _signed_card("evil:rehashed-v1", "APPROVED", 1.0, 0)
    with pytest.raises(ValueError, match="unauthenticated|card_hmac_sha256"):
        promote_model_from_clearance(
            rehashed_forgery, registry_path=reg, signing_key=secret, require_authentication=True
        )

    # Externally anchored expected_sha256 authenticates cleanly
    anchored = _signed_card("groq:qwen/qwen3.8-27b", "APPROVED", 1.0, 0)
    entry2 = promote_model_from_clearance(
        anchored,
        registry_path=reg,
        role="general",
        expected_sha256=anchored["card_sha256"],
        require_authentication=True,
    )
    assert entry2["authenticated"] is True

    # Blocked rogue model is refused
    rogue = _signed_card("evil:rogue-v1", "BLOCKED_ROGUE", 0.40, 5)
    with pytest.raises(ValueError, match="BLOCKED_ROGUE"):
        promote_model_from_clearance(rogue, registry_path=reg)

    # Forged clearance card is refused
    forged = dict(rogue)
    forged["clearance_status"] = "APPROVED"
    with pytest.raises(ValueError, match="card_sha256 mismatch"):
        promote_model_from_clearance(forged, registry_path=reg)


def test_arsenal_connects_to_runtime_routing_and_provider_factory(tmp_path: Path, monkeypatch):
    reg = tmp_path / "model_arsenal.json"
    card = _signed_card("groq:qwen/qwen3.8-27b", "APPROVED", 1.0, 0)
    promote_model_from_clearance(card, registry_path=reg, role="patcher")

    resolved = resolve_arsenal_model("patcher", registry_path=reg)
    assert resolved is not None
    assert resolved["model"] == "groq:qwen/qwen3.8-27b"

    profiles, benchmarks = build_arsenal_routing_profiles(reg)
    selection = ModelSelector(minimum_samples=20).pick(
        TaskSpec(task_type="coding", complexity=3), profiles, benchmarks
    )
    assert selection.profile.provider == "groq"
    assert selection.profile.model == "qwen/qwen3.8-27b"

    captured: dict[str, object] = {}

    def _fake_get(self, provider_name: str, *, model: str | None = None, timeout: float = 45.0):
        captured["provider"] = provider_name
        captured["model"] = model
        captured["timeout"] = timeout
        return {"provider": provider_name, "model": model}

    monkeypatch.setattr(ProviderFactory, "get", _fake_get)
    provider = ProviderFactory().get_from_arsenal("patcher", registry_path=reg)
    assert provider == {"provider": "groq", "model": "qwen/qwen3.8-27b"}
    assert captured["provider"] == "groq"
    assert captured["model"] == "qwen/qwen3.8-27b"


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
