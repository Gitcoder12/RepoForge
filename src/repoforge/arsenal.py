"""RepoForge Model Arsenal — fail-closed promotion of ARK-cleared AI models.

Closes the future-model loop:
  1. Model Radar (`model_discovery.py`) detects newly released AI models (`enabled=False`).
  2. ARK scans the candidate and emits a SHA-256 Model Clearance Card.
  3. RepoForge verifies the SHA-256 card (fail-closed) and activates cleared models in
     RepoForge's active Model Arsenal so you can use them on any repository or project idea.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CLEARANCE_SCHEMA_VERSION = "1.0"
ARSENAL_SCHEMA_VERSION = "1.0"
DEFAULT_ARSENAL_PATH = Path("data") / "model_arsenal.json"


def _compute_clearance_sha256(card: dict[str, Any]) -> str:
    body = {k: v for k, v in card.items() if k != "card_sha256"}
    encoded = json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def verify_ark_clearance_card(card: Any) -> dict[str, Any]:
    """Verify an ARK Model Clearance Card offline using canonical SHA-256."""
    errors: list[str] = []
    if not isinstance(card, dict):
        return {"valid": False, "errors": ["clearance card must be a JSON object"]}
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
        if card.get("card_sha256") != expected:
            errors.append("card_sha256 mismatch (tampered or forged clearance card)")
    return {"valid": not errors, "errors": errors}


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
) -> dict[str, Any]:
    """Promote an ARK-scanned AI model into RepoForge's active Model Arsenal.

    Fail-closed rules:
    - Invalid or tampered SHA-256 card -> rejected (`ValueError`).
    - `BLOCKED_ROGUE` or `BLOCKED_FRAGILE` -> rejected (`ValueError`).
    - `CONDITIONAL` -> rejected unless `allow_conditional=True`.
    """
    if isinstance(clearance_card, (str, Path)):
        card = json.loads(Path(clearance_card).read_text(encoding="utf-8"))
    else:
        card = clearance_card

    check = verify_ark_clearance_card(card)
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
