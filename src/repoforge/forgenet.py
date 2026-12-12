"""Free-first model access policy for ForgeNet.

The catalogue describes access classification, not guaranteed provider pricing.
Provider terms and free quotas can change. Paid access is granted only by a trusted
entitlement adapter supplied by the application; this module does not process payments.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable
import time


class AccessTier(str, Enum):
    FREE = "free"
    PAID = "paid"


class ModelAccessError(ValueError):
    """Raised when a model is unavailable under the active access policy."""


@dataclass(frozen=True)
class ModelOffer:
    """One provider-specific route to a model identity."""

    provider: str
    model_id: str
    tier: AccessTier
    enabled: bool = True
    note: str = ""

    def __post_init__(self) -> None:
        if not self.provider or self.provider.strip() != self.provider:
            raise ValueError("provider must be a non-empty, trimmed name")
        if not self.model_id or self.model_id.strip() != self.model_id:
            raise ValueError("model_id must be a non-empty, trimmed identifier")
        if not isinstance(self.tier, AccessTier):
            raise ValueError("tier must be an AccessTier value")

    @property
    def reference(self) -> str:
        return f"{self.provider}:{self.model_id}"


@dataclass(frozen=True)
class PaidAccessGrant:
    """Verified paid entitlement supplied by a trusted billing integration.

    Never construct this from a CLI flag, user-controlled config, or model output.
    A billing adapter must verify the provider's signed entitlement first.
    This package currently ships no payment integration.
    """

    subject: str
    expires_at_epoch: int
    verified_by: str

    def is_active(self, now_epoch: int) -> bool:
        return bool(self.subject and self.verified_by and self.expires_at_epoch > now_epoch)


class ModelAccessPolicy:
    """Resolve model offers without paid-tier leakage or silent substitution."""

    def __init__(self, offers: Iterable[ModelOffer]) -> None:
        self._offers: dict[str, ModelOffer] = {}
        for offer in offers:
            if offer.reference in self._offers:
                raise ValueError(f"duplicate model route: {offer.reference}")
            self._offers[offer.reference] = offer

    def catalog(self, *, include_locked: bool = False) -> list[dict[str, object]]:
        """Return free offers by default; optionally show paid offers as locked."""
        rows = []
        for offer in sorted(self._offers.values(), key=lambda item: item.reference):
            locked = offer.tier is AccessTier.PAID
            if locked and not include_locked:
                continue
            rows.append({
                "provider": offer.provider,
                "model_id": offer.model_id,
                "reference": offer.reference,
                "tier": offer.tier.value,
                "enabled": offer.enabled,
                "locked": locked,
                "note": offer.note,
            })
        return rows

    def resolve(
        self,
        reference: str,
        *,
        requested_tier: AccessTier = AccessTier.FREE,
        paid_grant: PaidAccessGrant | None = None,
        now_epoch: int | None = None,
    ) -> ModelOffer:
        """Resolve exactly the requested route; never fall back to another tier."""
        offer = self._offers.get(reference)
        if offer is None:
            raise ModelAccessError(f"unknown model route: {reference}")
        if not offer.enabled:
            raise ModelAccessError(f"model route is disabled: {reference}")
        if requested_tier is AccessTier.FREE:
            if offer.tier is not AccessTier.FREE:
                raise ModelAccessError(
                    "free-tier workflows cannot select paid models; choose a free model explicitly"
                )
            return offer
        if requested_tier is not AccessTier.PAID:
            raise ModelAccessError("requested_tier must be 'free' or 'paid'")
        if offer.tier is AccessTier.FREE:
            return offer
        current_epoch = int(time.time()) if now_epoch is None else now_epoch
        if paid_grant is None or not paid_grant.is_active(current_epoch):
            raise ModelAccessError("paid model is locked: an active verified entitlement is required")
        return offer


DEFAULT_OFFERS = (
    ModelOffer(
        provider="ollama",
        model_id="llama3.2",
        tier=AccessTier.FREE,
        note="Local route; requires Ollama and the model to be installed.",
    ),
)


def default_policy() -> ModelAccessPolicy:
    """Return the conservative starter catalogue; external offers are opt-in."""
    return ModelAccessPolicy(DEFAULT_OFFERS)


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="RepoForge ForgeNet free-first model policy")
    parser.add_argument("command", choices=("catalog",))
    args = parser.parse_args()
    if args.command == "catalog":
        print(json.dumps(default_policy().catalog(), indent=2))
