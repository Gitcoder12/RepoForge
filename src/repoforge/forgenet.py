"""Free-first model access policy for ForgeNet.

The catalogue describes access classification, not guaranteed provider pricing.
Provider terms and free quotas can change. Paid access is granted only by a trusted
entitlement adapter supplied by the application; this module does not process payments.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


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


def _fetch_json(url: str, *, headers: dict[str, str] | None = None, timeout: float = 8.0) -> object:
    request = Request(url, headers=headers or {"Accept": "application/json"})
    try:
        with urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise ModelAccessError(f"endpoint returned HTTP {response.status}: {url}")
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ModelAccessError(f"model discovery failed for {url}: {type(exc).__name__}") from exc


def discover_openrouter_free(*, api_key: str | None = None, timeout: float = 8.0) -> list[ModelOffer]:
    """Discover only OpenRouter entries whose published input and output prices are zero."""
    key = api_key if api_key is not None else os.getenv("OPENROUTER_API_KEY", "")
    headers = {"Accept": "application/json"}
    if key.strip():
        headers["Authorization"] = f"Bearer {key.strip()}"
    payload = _fetch_json("https://openrouter.ai/api/v1/models", headers=headers, timeout=timeout)
    records = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(records, list):
        raise ModelAccessError("OpenRouter returned an unexpected model catalogue")
    offers: list[ModelOffer] = []
    for item in records:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            continue
        pricing = item.get("pricing")
        if not isinstance(pricing, dict):
            continue
        try:
            input_price = float(pricing.get("prompt", "nan"))
            output_price = float(pricing.get("completion", "nan"))
        except (TypeError, ValueError):
            continue
        if input_price == 0.0 and output_price == 0.0:
            offers.append(ModelOffer(
                provider="openrouter", model_id=item["id"], tier=AccessTier.FREE,
                note="OpenRouter currently publishes zero input/output pricing; recheck quotas and terms.",
            ))
    return offers


def discover_ollama_local(*, base_url: str = "http://localhost:11434", timeout: float = 3.0) -> list[ModelOffer]:
    """Discover models already installed in a local Ollama instance."""
    from urllib.parse import urlsplit
    parsed = urlsplit(base_url)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or parsed.port not in {None, 11434}:
        raise ModelAccessError("Ollama discovery is restricted to localhost HTTP on port 11434")
    payload = _fetch_json(base_url.rstrip("/") + "/api/tags", timeout=timeout)
    records = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(records, list):
        raise ModelAccessError("Ollama returned an unexpected model catalogue")
    offers = []
    for item in records:
        if isinstance(item, dict) and isinstance(item.get("name"), str) and item["name"].strip():
            offers.append(ModelOffer(
                provider="ollama", model_id=item["name"], tier=AccessTier.FREE,
                note="Installed local Ollama model; uses local compute rather than a hosted API quota.",
            ))
    return offers


def discover_free_models(*, include_openrouter: bool = True, include_ollama: bool = True,
                         timeout: float = 8.0) -> tuple[list[ModelOffer], dict[str, str]]:
    """Discover free routes independently; one unavailable source does not hide others."""
    offers: list[ModelOffer] = []
    errors: dict[str, str] = {}
    sources = []
    if include_openrouter:
        sources.append(("openrouter", lambda: discover_openrouter_free(timeout=timeout)))
    if include_ollama:
        sources.append(("ollama", lambda: discover_ollama_local(timeout=min(timeout, 3.0))))
    for name, discover in sources:
        try:
            offers.extend(discover())
        except ModelAccessError as exc:
            errors[name] = str(exc)
    unique = {offer.reference: offer for offer in offers}
    return sorted(unique.values(), key=lambda offer: offer.reference), errors


def default_policy() -> ModelAccessPolicy:
    """Return the conservative starter catalogue; external offers are opt-in."""
    return ModelAccessPolicy(DEFAULT_OFFERS)


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="RepoForge ForgeNet free-first model policy")
    parser.add_argument("command", choices=("catalog", "discover"))
    parser.add_argument("--output")
    args = parser.parse_args()
    if args.command == "catalog":
        result = default_policy().catalog()
    else:
        offers, errors = discover_free_models()
        result = {"tier": "free", "models": [{"provider": offer.provider, "model_id": offer.model_id, "tier": offer.tier.value, "reference": offer.reference, "note": offer.note} for offer in offers], "source_errors": errors}
    rendered = json.dumps(result, indent=2)
    if args.output:
        from pathlib import Path
        Path(args.output).write_text(rendered + "\\n", encoding="utf-8")
    print(rendered)
