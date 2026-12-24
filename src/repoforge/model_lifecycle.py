"""Provider model lifecycle monitor with fail-closed status semantics.

The monitor reads public/provider model-list endpoints only. It does not make
inference calls, select models, retry paid requests, or infer retirement from
missing catalog entries. Provider credentials are read from environment
variables and never included in returned data.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SCHEMA_VERSION = 1
MAX_RESPONSE_BYTES = 2 * 1024 * 1024

# Fixed endpoints only: never accept a user-supplied URL or arbitrary host.
PROVIDERS: dict[str, dict[str, Any]] = {
    "openai": {"url": "https://api.openai.com/v1/models", "env": "OPENAI_API_KEY", "adapter_supported": True},
    "anthropic": {"url": "https://api.anthropic.com/v1/models?limit=1000", "env": "ANTHROPIC_API_KEY", "adapter_supported": False},
    "gemini": {"url": "https://generativelanguage.googleapis.com/v1beta/models", "env": "GEMINI_API_KEY", "adapter_supported": False},
    "deepseek": {"url": "https://api.deepseek.com/models", "env": "DEEPSEEK_API_KEY", "adapter_supported": True},
    "groq": {"url": "https://api.groq.com/openai/v1/models", "env": "GROQ_API_KEY", "adapter_supported": True},
    "openrouter": {"url": "https://openrouter.ai/api/v1/models", "env": "OPENROUTER_API_KEY", "adapter_supported": True, "optional_key": True},
    "mistral": {"url": "https://api.mistral.ai/v1/models", "env": "MISTRAL_API_KEY", "adapter_supported": False},
    "xai": {"url": "https://api.x.ai/v1/models", "env": "XAI_API_KEY", "adapter_supported": False},
    "ollama": {"url": "http://127.0.0.1:11434/api/tags", "env": None, "adapter_supported": True, "local_only": True},
}

def _safe_text(value: Any, limit: int = 300) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""

def _model_rows(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        raise ValueError("provider catalog response must be a JSON object")
    rows = payload.get("data")
    if not isinstance(rows, list):
        rows = payload.get("models")
    if not isinstance(rows, list):
        raise ValueError("provider catalog response has no model list")
    output: dict[str, dict[str, Any]] = {}
    for item in rows:
        if not isinstance(item, dict):
            continue
        model_id = _safe_text(item.get("id") or item.get("name") or item.get("model"))
        if not model_id or any(ch.isspace() for ch in model_id):
            continue
        record: dict[str, Any] = {"model_id": model_id}
        for key in ("name", "display_name", "owned_by", "created", "created_at",
                    "context_length", "max_output_tokens", "input_token_limit",
                    "output_token_limit", "supported_parameters", "pricing",
                    "architecture", "top_provider", "description"):
            value = item.get(key)
            if isinstance(value, (str, int, float, bool, list, dict)) and value is not None:
                record[key] = value
        if isinstance(item.get("capabilities"), dict):
            record["capabilities"] = item["capabilities"]
        output[model_id.casefold()] = record
    return [output[key] for key in sorted(output)]

def parse_catalog(provider: str, payload: Any) -> list[dict[str, Any]]:
    """Normalize provider model-list payloads without inventing missing metadata."""
    if provider not in PROVIDERS:
        raise ValueError(f"unsupported provider: {provider}")
    return _model_rows(payload)

def _headers(provider: str, api_key: str) -> dict[str, str]:
    headers = {"Accept": "application/json", "User-Agent": "ModelLifecycleMonitor/1.0"}
    if provider == "anthropic":
        headers.update({"x-api-key": api_key, "anthropic-version": "2023-06-01"})
    elif provider == "gemini":
        headers["x-goog-api-key"] = api_key
    elif api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _with_query(url: str, **updates: str) -> str:
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
    parsed = urlsplit(url)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query.update(updates)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), ""))


def _fetch_catalog_pages(provider: str, spec: dict[str, Any], api_key: str,
                         timeout: float) -> tuple[list[dict[str, Any]], bool, int]:
    """Follow documented Anthropic/Gemini cursors with bounded page and byte limits."""
    url = spec["url"]
    if provider == "gemini":
        url = _with_query(url, pageSize="1000")
    models: dict[str, dict[str, Any]] = {}
    complete = True
    pages = 0
    for page_index in range(20):
        request = Request(url, headers=_headers(provider, api_key))
        with urlopen(request, timeout=float(timeout)) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise ValueError("provider catalog exceeded the response-size limit")
            payload = json.loads(raw.decode("utf-8"))
        for row in _model_rows(payload):
            models[row["model_id"].casefold()] = row
        pages += 1
        if provider == "anthropic" and payload.get("has_more") is True:
            cursor = _safe_text(payload.get("last_id"))
            if not cursor:
                complete = False
                break
            url = _with_query(spec["url"], limit="1000", after_id=cursor)
        elif provider == "gemini" and _safe_text(payload.get("nextPageToken")):
            url = _with_query(
                spec["url"], pageSize="1000",
                pageToken=_safe_text(payload.get("nextPageToken"), 2000),
            )
        else:
            break
    else:
        complete = False
    return [models[key] for key in sorted(models)], complete, pages

def scan_provider(provider: str, *, environ: dict[str, str] | None = None,
                  timeout: float = 12.0) -> dict[str, Any]:
    """Read one allowlisted model catalog. This is not an inference/API-key test."""
    if provider not in PROVIDERS:
        raise ValueError(f"unsupported provider: {provider}")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 1 <= timeout <= 30:
        raise ValueError("timeout must be between 1 and 30 seconds")
    spec = PROVIDERS[provider]
    env = os.environ if environ is None else environ
    key_name = spec["env"]
    api_key = env.get(key_name, "").strip() if key_name else ""
    if key_name and not api_key and not spec.get("optional_key"):
        return {
            "provider": provider, "status": "credentials_missing",
            "credential_variable": key_name, "adapter_supported": spec["adapter_supported"],
            "models": [], "checked_at": datetime.now(timezone.utc).isoformat(),
        }
    checked_at = datetime.now(timezone.utc).isoformat()
    try:
        models, pagination_complete, pages = _fetch_catalog_pages(
            provider, spec, api_key, timeout
        )
        return {
            "provider": provider, "status": "catalog_reachable",
            "credential_variable": key_name, "adapter_supported": spec["adapter_supported"],
            "model_count": len(models), "models": models, "checked_at": checked_at,
            "pagination_complete": pagination_complete, "pages_read": pages,
        }
    except HTTPError as exc:
        status = {401: "credentials_invalid", 403: "access_restricted",
                  404: "catalog_endpoint_not_found", 429: "rate_limited"}.get(
                      exc.code, "provider_http_error")
        return {
            "provider": provider, "status": status, "http_status": exc.code,
            "credential_variable": key_name, "adapter_supported": spec["adapter_supported"],
            "models": [], "checked_at": checked_at,
        }
    except (URLError, TimeoutError, OSError):
        return {
            "provider": provider, "status": "provider_unreachable",
            "credential_variable": key_name, "adapter_supported": spec["adapter_supported"],
            "models": [], "checked_at": checked_at,
        }
    except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
        return {
            "provider": provider, "status": "invalid_catalog_response",
            "error_type": type(exc).__name__, "credential_variable": key_name,
            "adapter_supported": spec["adapter_supported"], "models": [],
            "checked_at": checked_at,
        }

def compare_expected_models(scan: dict[str, Any], expected_ids: list[str]) -> list[dict[str, str]]:
    """Compare exact IDs; absence is not proof of retirement or shutdown."""
    present = {row["model_id"].casefold() for row in scan.get("models", [])}
    result = []
    for model_id in expected_ids:
        if not isinstance(model_id, str) or not model_id.strip():
            continue
        state = "catalog_present" if model_id.casefold() in present else "not_listed"
        result.append({"model_id": model_id, "status": state})
    return result

def build_snapshot(providers: list[str] | None = None, *,
                   environ: dict[str, str] | None = None,
                   timeout: float = 12.0) -> dict[str, Any]:
    names = providers or list(PROVIDERS)
    unknown = sorted(set(names) - set(PROVIDERS))
    if unknown:
        raise ValueError("unsupported providers: " + ", ".join(unknown))
    scans = [scan_provider(name, environ=environ, timeout=timeout) for name in names]
    return {
        "schema_version": SCHEMA_VERSION,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "semantics": {
            "catalog_reachable": "The provider model-list endpoint responded; individual inference is not verified.",
            "catalog_present": "The exact ID appeared in the current model list; inference still needs a live test.",
            "not_listed": "The ID was absent from this list; this does not prove retirement.",
            "retirement": "Only an explicit provider deprecation notice with a shutdown date can mark a model deprecated or shut down.",
        },
        "providers": scans,
    }

def save_snapshot(path: str | Path, snapshot: dict[str, Any]) -> Path:
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, target)
    return target


OFFICIAL_NOTICE_HOSTS = {
    "openai": {"developers.openai.com"},
    "anthropic": {"platform.claude.com", "docs.anthropic.com"},
    "gemini": {"ai.google.dev", "cloud.google.com", "docs.cloud.google.com"},
    "deepseek": {"api-docs.deepseek.com"},
    "groq": {"console.groq.com"},
    "openrouter": {"openrouter.ai"},
    "mistral": {"docs.mistral.ai"},
    "xai": {"docs.x.ai"},
    "ollama": {"github.com"},
}

def load_notices(path: str | Path) -> list[dict[str, Any]]:
    """Load manually reviewed lifecycle notices from official provider sources."""
    target = Path(path).expanduser()
    if not target.exists():
        return []
    payload = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"unsupported lifecycle notice format: {target}")
    notices = payload.get("notices")
    if not isinstance(notices, list):
        raise ValueError("lifecycle notice file must contain a notices list")
    for notice in notices:
        if not isinstance(notice, dict):
            raise ValueError("each lifecycle notice must be an object")
        provider = notice.get("provider")
        model_id = _safe_text(notice.get("model_id"))
        status = notice.get("status")
        source_url = _safe_text(notice.get("source_url"), 1000)
        if provider not in PROVIDERS or not model_id or status not in {"deprecated", "legacy_alias", "shutdown_confirmed"}:
            raise ValueError("lifecycle notice has invalid provider, model_id or status")
        from urllib.parse import urlparse
        parsed = urlparse(source_url)
        if parsed.scheme != "https" or parsed.hostname not in OFFICIAL_NOTICE_HOSTS[provider]:
            raise ValueError("lifecycle notice source must use the provider's official HTTPS domain")
        shutdown_date = notice.get("shutdown_date")
        if shutdown_date is not None:
            datetime.strptime(shutdown_date, "%Y-%m-%d")
        if status == "deprecated" and shutdown_date is None:
            raise ValueError("deprecated lifecycle notices require a shutdown_date")
    return notices

def apply_lifecycle_notices(snapshot: dict[str, Any], notices: list[dict[str, Any]],
                            *, today: str | None = None) -> dict[str, Any]:
    """Annotate exact model IDs from explicit notices; never auto-migrate them."""
    import copy
    result = copy.deepcopy(snapshot)
    day = today or datetime.now(timezone.utc).date().isoformat()
    by_key = {(n["provider"], n["model_id"].casefold()): n for n in notices}
    result["lifecycle_notices"] = []
    for provider_scan in result.get("providers", []):
        provider = provider_scan.get("provider")
        for model in provider_scan.get("models", []):
            notice = by_key.get((provider, model.get("model_id", "").casefold()))
            if not notice:
                model["lifecycle"] = {"status": "no_notice_recorded"}
                continue
            status = notice["status"]
            if status == "deprecated" and notice["shutdown_date"] < day:
                status = "shutdown_date_passed_unverified"
            model["lifecycle"] = {
                "status": status,
                "announced_at": notice.get("announced_at"),
                "shutdown_date": notice.get("shutdown_date"),
                "replacement_model_id": notice.get("replacement_model_id"),
                "source_url": notice["source_url"],
            }
            result["lifecycle_notices"].append({
                "provider": provider, "model_id": model["model_id"],
                **model["lifecycle"],
            })
    # Preserve notices for models absent from the current catalog too.
    known = {(row["provider"], row["model_id"].casefold()) for row in result["lifecycle_notices"]}
    for notice in notices:
        key = (notice["provider"], notice["model_id"].casefold())
        if key not in known:
            status = notice["status"]
            if status == "deprecated" and notice["shutdown_date"] < day:
                status = "shutdown_date_passed_unverified"
            result["lifecycle_notices"].append({
                "provider": notice["provider"], "model_id": notice["model_id"],
                "status": status, "announced_at": notice.get("announced_at"),
                "shutdown_date": notice.get("shutdown_date"),
                "replacement_model_id": notice.get("replacement_model_id"),
                "source_url": notice["source_url"],
                "catalog_presence": "not_checked_or_not_listed",
            })
    return result

def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect provider model catalogs without inference calls.")
    parser.add_argument("--provider", action="append", choices=sorted(PROVIDERS),
                        help="Provider to inspect; repeat to select multiple. Default: all.")
    parser.add_argument("--timeout", type=float, default=12.0)
    parser.add_argument("--output", default="data/model_lifecycle_snapshot.json")
    parser.add_argument("--no-write", action="store_true")
    parser.add_argument("--notices", default="data/model_lifecycle_notices.json")
    args = parser.parse_args()
    snapshot = build_snapshot(args.provider, timeout=args.timeout)
    snapshot = apply_lifecycle_notices(snapshot, load_notices(args.notices))
    if not args.no_write:
        save_snapshot(args.output, snapshot)
    print(json.dumps(snapshot, indent=2, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
