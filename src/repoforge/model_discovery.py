"""Automatic model-catalog discovery; discoveries are never auto-activated.

Sources are public catalog metadata only. Provider credentials, benchmark scores,
routing preferences, and safety approvals are deliberately outside this module.
"""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
HUGGINGFACE_MODELS_URL = "https://huggingface.co/api/models?sort=createdAt&direction=-1&limit=100"
PROVIDER_DOCS = {
    "openrouter": "https://openrouter.ai/docs",
    "huggingface": "https://huggingface.co/docs",
}
SCHEMA_VERSION = 1
MAX_CATALOG_BYTES = 10 * 1024 * 1024
TEXT_PIPELINES = {"text-generation", "conversational", "text2text-generation"}


def _clean_text(value: Any, *, limit: int = 240) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def _model_page_url(provider: str, model_id: str) -> str | None:
    """Build a provider-specific public model-card URL from a validated model ID."""
    provider_value = provider.casefold()
    parts = model_id.split("/")
    if (
        provider_value not in {"openrouter", "huggingface"}
        or not model_id
        or model_id.startswith("/")
        or "\\" in model_id
        or any(part in {"", ".", ".."} for part in parts)
        or any(char.isspace() for char in model_id)
    ):
        return None
    base = "https://openrouter.ai" if provider_value == "openrouter" else "https://huggingface.co"
    return f"{base}/{quote(model_id, safe='/')}"


def parse_openrouter_catalog(payload: Any, *, discovered_at: str) -> list[dict[str, Any]]:
    """Parse OpenRouter's public model catalog into inactive discovery candidates."""
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("OpenRouter catalog must contain a data list")
    models: dict[str, dict[str, Any]] = {}
    for item in payload["data"]:
        if not isinstance(item, dict):
            continue
        model_id = _clean_text(item.get("id"), limit=300)
        model_url = _model_page_url("openrouter", model_id)
        if not model_url:
            continue
        architecture = item.get("architecture")
        architecture = architecture if isinstance(architecture, dict) else {}
        modalities = architecture.get("input_modalities", [])
        if not isinstance(modalities, list):
            modalities = []
        record = {
            "provider": "openrouter",
            "model_id": model_id,
            "name": _clean_text(item.get("name"), limit=300) or model_id,
            "source": "openrouter",
            "source_url": OPENROUTER_MODELS_URL,
            "model_url": model_url,
            "provider_docs_url": PROVIDER_DOCS["openrouter"],
            "discovered_at": discovered_at,
            "source_created_at": item.get("created"),
            "context_length": item.get("context_length")
            if isinstance(item.get("context_length"), int)
            else None,
            "modalities": sorted({value for value in modalities if isinstance(value, str)}),
            "status": "discovered",
            "enabled": False,
            "catalog_only": False,
        }
        key = model_id.casefold()
        previous = models.get(key, {})
        merged = dict(previous)
        for field, value in record.items():
            if value not in (None, "", []):
                merged[field] = value
        models[key] = merged
    return [models[key] for key in sorted(models)]


def parse_huggingface_catalog(payload: Any, *, discovered_at: str) -> list[dict[str, Any]]:
    """Parse recent Hugging Face text-model cards as catalog-only candidates."""
    if not isinstance(payload, list):
        raise ValueError("Hugging Face catalog must be a list")
    models: dict[str, dict[str, Any]] = {}
    for item in payload:
        if not isinstance(item, dict):
            continue
        pipeline = _clean_text(item.get("pipeline_tag"), limit=80)
        if pipeline not in TEXT_PIPELINES:
            continue
        model_id = _clean_text(item.get("modelId") or item.get("id"), limit=300)
        model_url = _model_page_url("huggingface", model_id)
        if not model_url:
            continue
        models[model_id.casefold()] = {
            "provider": "huggingface",
            "model_id": model_id,
            "name": model_id,
            "source": "huggingface",
            "source_url": "https://huggingface.co/api/models",
            "model_url": model_url,
            "provider_docs_url": PROVIDER_DOCS["huggingface"],
            "discovered_at": discovered_at,
            "source_created_at": _clean_text(item.get("createdAt"), limit=80) or None,
            "pipeline": pipeline,
            "downloads": item.get("downloads") if isinstance(item.get("downloads"), int) else None,
            "status": "discovered",
            "enabled": False,
            "catalog_only": True,
        }
    return [models[key] for key in sorted(models)]


def fetch_json(url: str, *, timeout: float = 15.0) -> Any:
    """Fetch JSON from a fixed, allowlisted public catalog endpoint."""
    if url not in {OPENROUTER_MODELS_URL, HUGGINGFACE_MODELS_URL}:
        raise ValueError("catalog URL is not allowlisted")
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "ARK-RepoForge-ModelRadar/1.0",
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(f"catalog returned HTTP {response.status}")
            raw = response.read(MAX_CATALOG_BYTES + 1)
            if len(raw) > MAX_CATALOG_BYTES:
                raise RuntimeError(f"catalog response exceeded {MAX_CATALOG_BYTES} bytes: {url}")
            return json.loads(raw.decode("utf-8"))
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"catalog fetch failed: {url}") from exc


def discover_models(*, timeout: float = 15.0, now: datetime | None = None) -> list[dict[str, Any]]:
    """Discover candidates from independent public catalogs; fail if both are unavailable."""
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    timestamp = (
        (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
    )
    found: list[dict[str, Any]] = []
    errors: list[str] = []
    sources = (
        (OPENROUTER_MODELS_URL, parse_openrouter_catalog),
        (HUGGINGFACE_MODELS_URL, parse_huggingface_catalog),
    )
    # The catalog endpoints are independent network calls. Fetch them concurrently,
    # while preserving deterministic parser/merge order and bounded resource use.
    with ThreadPoolExecutor(max_workers=len(sources), thread_name_prefix="model-catalog") as pool:
        pending = [
            (url, parser, pool.submit(fetch_json, url, timeout=timeout)) for url, parser in sources
        ]
        for url, parser, future in pending:
            try:
                found.extend(parser(future.result(), discovered_at=timestamp))
            except (RuntimeError, ValueError) as exc:
                errors.append(f"{url}: {exc}")
    if not found:
        raise RuntimeError("No model catalog could be read. " + " | ".join(errors))
    return found


def load_catalog(path: str | Path) -> list[dict[str, Any]]:
    target = Path(path).expanduser()
    if not target.exists():
        return []
    payload = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"unsupported model catalog format: {target}")
    records = payload.get("models")
    if not isinstance(records, list) or not all(isinstance(row, dict) for row in records):
        raise ValueError(f"invalid model catalog records: {target}")
    return records


def merge_catalog(
    existing: list[dict[str, Any]], discovered: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Idempotently add new candidates while preserving operator approval/block states."""
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for row in existing:
        provider = _clean_text(row.get("provider")).casefold()
        model_id = _clean_text(row.get("model_id"), limit=300).casefold()
        if provider and model_id:
            merged[(provider, model_id)] = dict(row)
    for row in discovered:
        provider = _clean_text(row.get("provider")).casefold()
        model_id = _clean_text(row.get("model_id"), limit=300).casefold()
        if not provider or not model_id:
            continue
        key = (provider, model_id)
        previous = merged.get(key)
        if previous is None:
            merged[key] = dict(row)
            continue
        # Refresh catalog metadata but never silently promote, enable, or unblock.
        preserved = {
            field: previous[field]
            for field in ("status", "enabled", "operator_note")
            if field in previous
        }
        merged[key] = {**previous, **row, **preserved}
    return [merged[key] for key in sorted(merged)]


def save_catalog(path: str | Path, records: list[dict[str, Any]]) -> Path:
    """Atomically persist catalog metadata; no executable model code is stored."""
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    payload = {"schema_version": SCHEMA_VERSION, "models": records}
    temporary.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, target)
    return target


def scan_and_update(path: str | Path, *, timeout: float = 15.0) -> dict[str, int]:
    current = load_catalog(path)
    discovered = discover_models(timeout=timeout)
    merged = merge_catalog(current, discovered)
    save_catalog(path, merged)
    keys = {(row.get("provider"), row.get("model_id")) for row in current}
    new_count = sum((row.get("provider"), row.get("model_id")) not in keys for row in discovered)
    return {"discovered": len(discovered), "added": new_count, "catalog_total": len(merged)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Discover new public AI model catalog entries.")
    parser.add_argument("--output", default="data/discovered_models.json")
    parser.add_argument("--timeout", type=float, default=15.0)
    args = parser.parse_args()
    result = scan_and_update(args.output, timeout=args.timeout)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
