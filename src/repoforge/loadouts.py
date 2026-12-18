"""Safe local loadout registry for the ecosystem configuration format.

Activation records a selected profile; it never grants permissions or starts tools.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "ecosystem-loadout/v1"
REQUIRED_SLOTS = {
    "mission",
    "models",
    "routing",
    "languages",
    "scope",
    "tools",
    "safety",
    "measurements",
    "evidence",
    "hardware",
}
SAFETY_FLOOR = {
    "models_cannot_approve": True,
    "stop_is_veto": True,
    "preview_default": True,
    "no_implicit_permission_expansion": True,
}


class LoadoutError(ValueError):
    """Raised when a loadout is invalid or unsafe."""


def canonical_hash(data: dict[str, Any]) -> str:
    rendered = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()


def validate_loadout(data: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["loadout root must be an object"]
    allowed = {"schema", "name", "description", "slots", "safety_floor"}
    extra = set(data) - allowed
    missing = allowed - set(data)
    if extra:
        errors.append(f"unknown root fields: {', '.join(sorted(extra))}")
    if missing:
        errors.append(f"missing root fields: {', '.join(sorted(missing))}")
    if data.get("schema") != SCHEMA_VERSION:
        errors.append(f"schema must equal {SCHEMA_VERSION!r}")
    if not isinstance(data.get("name"), str) or not data.get("name", "").strip():
        errors.append("name must be a non-empty string")
    if not isinstance(data.get("description"), str):
        errors.append("description must be a string")
    slots = data.get("slots")
    if not isinstance(slots, dict):
        errors.append("slots must be an object")
        slots = {}
    if set(slots) != REQUIRED_SLOTS:
        errors.append("slots must contain exactly: " + ", ".join(sorted(REQUIRED_SLOTS)))
    for key in REQUIRED_SLOTS:
        if not isinstance(slots.get(key), dict):
            errors.append(f"slots.{key} must be an object")
    floor = data.get("safety_floor")
    if not isinstance(floor, dict):
        errors.append("safety_floor must be an object")
    else:
        for key, expected in SAFETY_FLOOR.items():
            if floor.get(key) is not expected:
                errors.append(f"safety_floor.{key} must be true")
        if set(floor) != set(SAFETY_FLOOR):
            errors.append("safety_floor contains missing or unknown fields")
    if isinstance(slots.get("mission"), dict):
        mission = slots["mission"]
        if mission.get("mode") not in {
            "inspect",
            "research",
            "repair_preview",
            "repair_approved",
            "simulation",
            "hardware_in_loop",
        }:
            errors.append("slots.mission.mode is invalid")
        if not isinstance(mission.get("goal"), str) or not mission["goal"].strip():
            errors.append("slots.mission.goal must be non-empty")
    if isinstance(slots.get("tools"), dict):
        for key in ("network", "execute_target_code", "write_files"):
            if not isinstance(slots["tools"].get(key), bool):
                errors.append(f"slots.tools.{key} must be boolean")
    if isinstance(slots.get("evidence"), dict):
        for key in ("record_passes", "record_failures", "record_skips", "redact_secrets"):
            if slots["evidence"].get(key) is not True:
                errors.append(f"slots.evidence.{key} must be true")
    if isinstance(slots.get("hardware"), dict):
        hardware = slots["hardware"]
        if hardware.get("enabled") is True and not all(
            hardware.get(key) is True
            for key in ("interlocks_verified", "emergency_stop_verified", "operator_supervised")
        ):
            errors.append("hardware mode requires verified interlocks, E-stop, and operator")
        if (
            hardware.get("enabled") is True
            and slots.get("mission", {}).get("mode") != "hardware_in_loop"
        ):
            errors.append("hardware.enabled requires mission.mode=hardware_in_loop")
    return errors


def load_file(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LoadoutError(f"cannot read {path}: {exc}") from exc
    errors = validate_loadout(data)
    if errors:
        raise LoadoutError("; ".join(errors))
    return data


def registry_dir(root: Path | None = None) -> Path:
    return (root or Path.cwd()) / "configs" / "loadouts"


def list_loadouts(root: Path | None = None) -> list[Path]:
    folder = registry_dir(root)
    return sorted(folder.glob("*.json")) if folder.is_dir() else []


def activate(path: Path, *, state_dir: Path | None = None) -> dict[str, str]:
    data = load_file(path)
    digest = canonical_hash(data)
    destination = (state_dir or Path.home() / ".config" / "ecosystem") / "active-loadout.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": SCHEMA_VERSION,
        "name": data["name"],
        "source": str(path.resolve()),
        "sha256": digest,
        "activated_by": "explicit_cli_command",
        "permissions_granted": False,
    }
    fd, temporary = tempfile.mkstemp(prefix=".active-loadout-", dir=destination.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2)
            stream.write("\n")
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return {"name": data["name"], "sha256": digest, "active_file": str(destination)}
