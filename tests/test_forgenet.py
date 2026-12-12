"""Tests for ForgeNet's free-first access boundary."""
import pytest

from repoforge import forgenet

from repoforge.forgenet import (
    AccessTier,
    ModelAccessError,
    ModelAccessPolicy,
    ModelOffer,
    PaidAccessGrant,
)


@pytest.fixture
def policy():
    return ModelAccessPolicy([
        ModelOffer("ollama", "llama3.2", AccessTier.FREE),
        ModelOffer("openrouter", "vendor/free-model", AccessTier.FREE),
        ModelOffer("openai", "premium-model", AccessTier.PAID),
    ])


def test_free_catalog_hides_paid_offers(policy):
    rows = policy.catalog()
    assert {row["reference"] for row in rows} == {
        "ollama:llama3.2", "openrouter:vendor/free-model"
    }


def test_paid_catalog_marks_paid_offer_locked(policy):
    rows = policy.catalog(include_locked=True)
    paid = next(row for row in rows if row["tier"] == "paid")
    assert paid["locked"] is True


def test_free_workflow_can_resolve_free_route(policy):
    assert policy.resolve("ollama:llama3.2").tier is AccessTier.FREE


def test_free_workflow_cannot_select_paid_route(policy):
    with pytest.raises(ModelAccessError, match="free-tier workflows"):
        policy.resolve("openai:premium-model")


def test_paid_route_stays_locked_without_grant(policy):
    with pytest.raises(ModelAccessError, match="verified entitlement"):
        policy.resolve("openai:premium-model", requested_tier=AccessTier.PAID)


def test_paid_route_unlocks_with_active_grant(policy):
    grant = PaidAccessGrant("account-1", 500, "trusted-billing-adapter")
    offer = policy.resolve(
        "openai:premium-model", requested_tier=AccessTier.PAID,
        paid_grant=grant, now_epoch=100,
    )
    assert offer.model_id == "premium-model"


def test_expired_grant_does_not_unlock_paid_route(policy):
    grant = PaidAccessGrant("account-1", 100, "trusted-billing-adapter")
    with pytest.raises(ModelAccessError, match="verified entitlement"):
        policy.resolve(
            "openai:premium-model", requested_tier=AccessTier.PAID,
            paid_grant=grant, now_epoch=100,
        )


def test_free_model_remains_available_in_paid_workflow(policy):
    assert policy.resolve(
        "ollama:llama3.2", requested_tier=AccessTier.PAID
    ).tier is AccessTier.FREE


def test_disabled_route_is_never_selected():
    policy = ModelAccessPolicy([ModelOffer("x", "y", AccessTier.FREE, enabled=False)])
    with pytest.raises(ModelAccessError, match="disabled"):
        policy.resolve("x:y")


def test_unknown_route_does_not_trigger_fallback(policy):
    with pytest.raises(ModelAccessError, match="unknown model route"):
        policy.resolve("missing:model")


def test_duplicate_route_is_rejected():
    offer = ModelOffer("x", "y", AccessTier.FREE)
    with pytest.raises(ValueError, match="duplicate"):
        ModelAccessPolicy([offer, offer])


def test_offer_requires_explicit_tier():
    with pytest.raises(ValueError, match="AccessTier"):
        ModelOffer("x", "y", "free")



def test_openrouter_discovery_keeps_only_zero_priced_models(monkeypatch):
    monkeypatch.setattr(forgenet, "_fetch_json", lambda *a, **k: {
        "data": [
            {"id": "vendor/free:free", "pricing": {"prompt": "0", "completion": "0"}},
            {"id": "vendor/paid", "pricing": {"prompt": "0.0001", "completion": "0.0002"}},
            {"id": "vendor/unknown", "pricing": {}},
        ]
    })
    offers = forgenet.discover_openrouter_free(api_key="test")
    assert [offer.model_id for offer in offers] == ["vendor/free:free"]
    assert all(offer.tier is AccessTier.FREE for offer in offers)


def test_ollama_discovery_is_restricted_to_localhost(monkeypatch):
    monkeypatch.setattr(forgenet, "_fetch_json", lambda *a, **k: {
        "models": [{"name": "qwen2.5:7b"}, {"name": "llama3.2"}]
    })
    offers = forgenet.discover_ollama_local()
    assert {offer.model_id for offer in offers} == {"qwen2.5:7b", "llama3.2"}
    with pytest.raises(ModelAccessError, match="localhost"):
        forgenet.discover_ollama_local(base_url="http://192.168.1.5:11434")


def test_discovery_continues_when_one_source_is_unavailable(monkeypatch):
    def fake_openrouter(**kwargs):
        raise ModelAccessError("offline")
    monkeypatch.setattr(forgenet, "discover_openrouter_free", fake_openrouter)
    monkeypatch.setattr(
        forgenet, "discover_ollama_local",
        lambda **kwargs: [ModelOffer("ollama", "test", AccessTier.FREE)],
    )
    offers, errors = forgenet.discover_free_models()
    assert [offer.reference for offer in offers] == ["ollama:test"]
    assert "openrouter" in errors
