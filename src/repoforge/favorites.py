"""Persistent personal favourites for models and repositories.

Favourites are local user data, stored outside project repositories. They never
contain API credentials and never change provider routing or repository state.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
MAX_ITEMS = 2_000
MAX_TEXT = 500
MAX_STORE_BYTES = 2_000_000
KINDS = {"model", "repo"}
_SECRET_ASSIGNMENT = re.compile(
    r"(?im)(api[_-]?key|secret|token|password|authorization|private[_-]?key)"
    r"(\s*[=:]\s*)([\"'][^\"'\r\n]*[\"']|[^\s,;]+)"
)


def _redact_secrets(value: str | None) -> str | None:
    if value is None:
        return None
    return _SECRET_ASSIGNMENT.sub(r"\1\2[REDACTED]", value)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_text(value: str | None, field: str, *, required: bool = False) -> str | None:
    if value is None:
        if required:
            raise ValueError(f"{field} is required")
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    value = value.strip()
    if required and not value:
        raise ValueError(f"{field} must not be empty")
    if len(value) > MAX_TEXT:
        raise ValueError(f"{field} must be at most {MAX_TEXT} characters")
    return value or None


def _identity(kind: str, target: str) -> str:
    return hashlib.sha256(f"{kind}:{target.casefold()}".encode("utf-8")).hexdigest()


class FavoritesStore:
    """Manage a single local favourites file with atomic, bounded writes."""

    def __init__(self, root: str | Path | None = None) -> None:
        if root is not None:
            base = Path(root).expanduser()
        elif os.environ.get("REPOFORGE_HOME"):
            base = Path(os.environ["REPOFORGE_HOME"]).expanduser() / "favorites"
        elif os.name == "nt":
            base = (
                Path(os.environ.get("LOCALAPPDATA", Path.home()))
                / "RepoForge"
                / "favorites"
            )
        else:
            base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
            base = base / "repoforge" / "favorites"
        self.root = base.resolve()
        self.path = self.root / "favorites.json"

    def _read(self) -> dict[str, Any]:
        if not self.root.exists():
            return {"schema_version": SCHEMA_VERSION, "items": []}
        if self.root.is_symlink() or not self.root.is_dir():
            raise ValueError("favourites storage root must be a real directory")
        if self.path.is_symlink():
            raise ValueError("refusing to read a symlink as favourites storage")
        if not self.path.exists():
            return {"schema_version": SCHEMA_VERSION, "items": []}
        if not self.path.is_file() or self.path.stat().st_size > MAX_STORE_BYTES:
            raise ValueError("favourites file is invalid or exceeds the size limit")
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"could not read favourites: {exc}") from exc
        if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("unsupported favourites file format")
        items = payload.get("items")
        if not isinstance(items, list) or len(items) > MAX_ITEMS:
            raise ValueError("favourites file has an invalid item list")
        return payload

    def _write(self, payload: dict[str, Any]) -> None:
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.root.is_symlink() or self.path.is_symlink():
            raise ValueError("refusing to write through a symlink in favourites storage")
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                prefix=".repoforge-favorites-",
                suffix=".tmp",
                dir=self.root,
                delete=False,
            ) as handle:
                temporary = handle.name
                json.dump(payload, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
            if os.name != "nt":
                os.chmod(temporary, 0o600)
            os.replace(temporary, self.path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)

    def add(
        self,
        kind: str,
        target: str,
        *,
        label: str | None = None,
        note: str | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        kind = _clean_text(kind, "kind", required=True).lower()
        if kind not in KINDS:
            raise ValueError("kind must be 'model' or 'repo'")
        target = _clean_text(target, "target", required=True)
        if any(ord(char) < 32 for char in target):
            raise ValueError("target contains control characters")
        label = _clean_text(label, "label")
        note = _redact_secrets(_clean_text(note, "note"))
        clean_tags = []
        for tag in tags or []:
            clean = _clean_text(tag, "tag", required=True)
            if clean not in clean_tags:
                clean_tags.append(clean)
        if len(clean_tags) > 20:
            raise ValueError("at most 20 tags are allowed")
        payload = self._read()
        key = _identity(kind, target)
        for item in payload["items"]:
            if item.get("id") == key:
                item.update(
                    {"label": label, "note": note, "tags": clean_tags, "updated_at": _now()}
                )
                self._write(payload)
                return item
        if len(payload["items"]) >= MAX_ITEMS:
            raise ValueError(f"favourites limit reached ({MAX_ITEMS})")
        now = _now()
        item = {
            "id": key,
            "kind": kind,
            "target": target,
            "label": label,
            "note": note,
            "tags": clean_tags,
            "created_at": now,
            "updated_at": now,
        }
        payload["items"].append(item)
        self._write(payload)
        return item

    def remove(self, kind: str, target: str) -> bool:
        kind = _clean_text(kind, "kind", required=True).lower()
        if kind not in KINDS:
            raise ValueError("kind must be 'model' or 'repo'")
        target = _clean_text(target, "target", required=True)
        payload = self._read()
        key = _identity(kind, target)
        remaining = [item for item in payload["items"] if item.get("id") != key]
        if len(remaining) == len(payload["items"]):
            return False
        payload["items"] = remaining
        self._write(payload)
        return True

    def list(self, *, kind: str | None = None, tag: str | None = None) -> list[dict[str, Any]]:
        if kind is not None:
            kind = _clean_text(kind, "kind", required=True).lower()
            if kind not in KINDS:
                raise ValueError("kind must be 'model' or 'repo'")
        if tag is not None:
            tag = _clean_text(tag, "tag", required=True)
        items = self._read()["items"]
        return [
            item
            for item in items
            if (kind is None or item.get("kind") == kind)
            and (tag is None or tag in item.get("tags", []))
        ]
