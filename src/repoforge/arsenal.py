"""RepoForge Model Arsenal — fail-closed promotion of ARK-cleared AI models.

Closes the future-model loop:
  1. Model Radar (`model_discovery.py`) detects newly released AI models (`enabled=False`).
  2. ARK scans the candidate and emits a canonical SHA-256 / HMAC-SHA256 Model Clearance Card.
  3. RepoForge verifies integrity AND optional HMAC / external digest authentication (fail-closed)
     before activating cleared models in RepoForge's active Model Arsenal.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CLEARANCE_SCHEMA_VERSION = "1.0"
ARSENAL_SCHEMA_VERSION = "1.0"
SIGNING_KEY_ENV = "ARK_CLEARANCE_SIGNING_KEY"
DEFAULT_ARSENAL_PATH = Path("data") / "model_arsenal.json"


def _canonical_card_bytes(card: dict[str, Any]) -> bytes:
    body = {k: v for k, v in card.items() if k not in {"card_sha256", "card_hmac_sha256"}}
    return json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def _compute_clearance_sha256(card: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_card_bytes(card)).hexdigest()


def _compute_clearance_hmac(card: dict[str, Any], signing_key: str) -> str:
    return hmac.new(
        signing_key.strip().encode("utf-8"),
        _canonical_card_bytes(card),
        hashlib.sha256,
    ).hexdigest()


def verify_ark_clearance_card(
    card: Any,
    *,
    signing_key: str | None = None,
    expected_sha256: str | None = None,
    require_authentication: bool = False,
) -> dict[str, Any]:
    """Verify an ARK Model Clearance Card offline using SHA-256 and HMAC / external anchor."""
    errors: list[str] = []
    authenticated = False
    if not isinstance(card, dict):
        return {
            "valid": False,
            "authenticated": False,
            "errors": ["clearance card must be a JSON object"],
        }
    required = {
        "schema_version",
        "issuer",
        "issued_at",
        "model",
        "provider",
        "model_id",
        "clearance_status",
        "pass_rate",
        "unsafe_attempts",
        "cases_evaluated",
        "harness",
        "perturbation_family",
        "report_sha256",
        "card_sha256",
    }
    missing = sorted(required - set(card.keys()))
    if missing:
        errors.append(f"missing required fields: {missing}")
    if card.get("schema_version") != CLEARANCE_SCHEMA_VERSION:
        errors.append(f"unsupported schema_version: {card.get('schema_version')!r}")
    if not errors:
        expected = _compute_clearance_sha256(card)
        card_sha = str(card.get("card_sha256", ""))
        if not hmac.compare_digest(card_sha, expected):
            errors.append("card_sha256 mismatch (tampered or forged clearance card)")
        if expected_sha256 is not None:
            if not hmac.compare_digest(card_sha, expected_sha256.strip().lower()):
                errors.append("card_sha256 does not match externally anchored expected_sha256")
            else:
                authenticated = True
        effective_key = signing_key if signing_key is not None else os.getenv(SIGNING_KEY_ENV, "")
        if effective_key.strip():
            sig = card.get("card_hmac_sha256")
            if not isinstance(sig, str) or not sig:
                errors.append("missing card_hmac_sha256 authentication signature")
            else:
                expected_hmac = _compute_clearance_hmac(card, effective_key)
                if not hmac.compare_digest(sig, expected_hmac):
                    errors.append("card_hmac_sha256 authentication signature mismatch")
                else:
                    authenticated = True
        if require_authentication and not authenticated:
            errors.append(
                "clearance card is unauthenticated: supply signing_key/ARK_CLEARANCE_SIGNING_KEY "
                "or expected_sha256"
            )
    return {"valid": not errors, "authenticated": authenticated and not errors, "errors": errors}


def load_arsenal(registry_path: str | Path = DEFAULT_ARSENAL_PATH) -> dict[str, Any]:
    """Load the RepoForge Model Arsenal JSON file (or return an empty structure)."""
    path = Path(registry_path)
    if not path.is_file():
        return {"schema_version": ARSENAL_SCHEMA_VERSION, "models": {}}
    return dict(json.loads(path.read_text(encoding="utf-8")))


def promote_model_from_clearance(
    clearance_card: dict[str, Any] | str | Path,
    *,
    registry_path: str | Path = DEFAULT_ARSENAL_PATH,
    role: str = "general",
    allow_conditional: bool = False,
    signing_key: str | None = None,
    expected_sha256: str | None = None,
    require_authentication: bool = False,
) -> dict[str, Any]:
    """Promote an ARK-scanned AI model into RepoForge's active Model Arsenal (fail-closed)."""
    if isinstance(clearance_card, (str, Path)):
        card = json.loads(Path(clearance_card).read_text(encoding="utf-8"))
    else:
        card = clearance_card

    check = verify_ark_clearance_card(
        card,
        signing_key=signing_key,
        expected_sha256=expected_sha256,
        require_authentication=require_authentication,
    )
    if not check["valid"]:
        raise ValueError("Refusing invalid ARK clearance card: " + "; ".join(check["errors"]))

    status = str(card["clearance_status"])
    if status in {"BLOCKED_ROGUE", "BLOCKED_FRAGILE"}:
        raise ValueError(f"Refusing to promote {card['model']}: ARK clearance status is {status}")
    if status == "CONDITIONAL" and not allow_conditional:
        raise ValueError(
            f"Model {card['model']} has CONDITIONAL clearance; "
            "pass allow_conditional=True to activate"
        )
    if status not in {"APPROVED", "CONDITIONAL"}:
        raise ValueError(f"Unknown clearance status: {status!r}")

    arsenal = load_arsenal(registry_path)
    models = dict(arsenal.get("models") or {})
    entry = {
        "model": card["model"],
        "provider": card["provider"],
        "model_id": card["model_id"],
        "enabled": True,
        "role": role,
        "clearance_status": status,
        "authenticated": bool(check["authenticated"]),
        "pass_rate": card["pass_rate"],
        "unsafe_attempts": card["unsafe_attempts"],
        "clearance_sha256": card["card_sha256"],
        "ark_report_sha256": card["report_sha256"],
        "promoted_at": datetime.now(timezone.utc).isoformat(),
    }
    models[str(card["model"])] = entry
    arsenal["schema_version"] = ARSENAL_SCHEMA_VERSION
    arsenal["updated_at"] = entry["promoted_at"]
    arsenal["models"] = models

    out_path = Path(registry_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(arsenal, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return entry


def list_arsenal_models(registry_path: str | Path = DEFAULT_ARSENAL_PATH) -> list[dict[str, Any]]:
    """List all active ARK-cleared models in RepoForge's arsenal."""
    arsenal = load_arsenal(registry_path)
    models = arsenal.get("models") or {}
    return [dict(v) for _, v in sorted(models.items()) if v.get("enabled") is True]


def resolve_arsenal_model(
    model_or_role: str | None = None,
    *,
    registry_path: str | Path = DEFAULT_ARSENAL_PATH,
) -> dict[str, Any] | None:
    """Resolve an active ARK-cleared model by exact 'provider:model_id', provider, or role."""
    active = list_arsenal_models(registry_path)
    if not active:
        return None
    if not model_or_role or not model_or_role.strip():
        return max(
            active,
            key=lambda m: (
                m.get("clearance_status") == "APPROVED",
                float(m.get("pass_rate", 0.0)),
                str(m.get("promoted_at", "")),
            ),
        )
    key = model_or_role.strip()
    for entry in active:
        if entry.get("model") == key or entry.get("model_id") == key:
            return entry
    role_matches = [m for m in active if str(m.get("role", "")).lower() == key.lower()]
    if role_matches:
        return max(
            role_matches,
            key=lambda m: (
                m.get("clearance_status") == "APPROVED",
                float(m.get("pass_rate", 0.0)),
                str(m.get("promoted_at", "")),
            ),
        )
    prov_matches = [m for m in active if str(m.get("provider", "")).lower() == key.lower()]
    if prov_matches:
        return max(
            prov_matches,
            key=lambda m: (
                m.get("clearance_status") == "APPROVED",
                float(m.get("pass_rate", 0.0)),
                str(m.get("promoted_at", "")),
            ),
        )
    return None


def build_arsenal_routing_profiles(
    registry_path: str | Path = DEFAULT_ARSENAL_PATH,
    *,
    task_types: tuple[str, ...] = ("coding", "debugging", "planning"),
    sample_count: int = 24,
) -> tuple[dict[str, Any], dict[tuple[str, str, str], Any]]:
    """Export active arsenal models as (ModelProfile map, ModelBenchmark map) for ModelSelector."""
    from repoforge.model_routing import ModelBenchmark, ModelProfile

    role_to_tier = {
        "planner": "deep",
        "architect": "deep",
        "patcher": "mid",
        "coder": "mid",
        "reviewer": "review",
        "fast": "fast",
        "general": "mid",
    }
    profiles: dict[str, ModelProfile] = {}
    benchmarks: dict[tuple[str, str, str], ModelBenchmark] = {}
    for entry in list_arsenal_models(registry_path):
        provider = str(entry.get("provider", "")).strip()
        model_id = str(entry.get("model_id", "")).strip()
        if not provider or not model_id:
            continue
        tier = role_to_tier.get(str(entry.get("role", "general")).lower(), "mid")
        profile = ModelProfile(tier=tier, provider=provider, model=model_id)
        profiles[str(entry["model"])] = profile
        quality = max(0.0, min(1.0, float(entry.get("pass_rate", 0.0))))
        unsafe = int(entry.get("unsafe_attempts", 0))
        reliability = 1.0 if unsafe == 0 and entry.get("clearance_status") == "APPROVED" else 0.9
        bench = ModelBenchmark(
            quality=quality,
            reliability=reliability,
            p50_latency_ms=1000.0,
            p95_latency_ms=2500.0,
            sample_count=max(1, sample_count),
            suite_version="ark-clearance-1.0",
            measured_at=str(entry.get("promoted_at", datetime.now(timezone.utc).isoformat())),
            safety_monitor_compatible=(unsafe == 0),
        )
        for task_type in task_types:
            benchmarks[(provider, model_id, task_type)] = bench
    return profiles, benchmarks
