"""RepoForge v5.0.0 Imagined — Autonomous Multi-Model Arsenal Sync & Idea-to-Repo Architect.

Closes the complete ARK <-> RepoForge v5 loop:
  1. `sync_arsenal_from_ark_manifest()` ingests an ARK v5 Frontier Clearance Manifest
     (verifying SHA-256 + optional HMAC-SHA256 fail-closed), automatically promotes cleared
     future AI models into RepoForge's active Model Arsenal, and quarantines rogue/fragile ones.
  2. `imagine_project_blueprint()` accepts ANY natural-language project idea OR external
     repository path + AbilityMode + RepairDepth, picks the highest-ranked cleared model via
     `ArsenalModelGovernor` (DeepSeek primary), optionally invokes the live model API,
     and gates output through `UnifiedPolicyEngine`.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repoforge.ability_modes import AbilityMode, RepairDepth, resolve_execution_profile
from repoforge.arsenal import (
    DEFAULT_ARSENAL_PATH,
    SIGNING_KEY_ENV,
    load_arsenal,
    promote_model_from_clearance,
)
from repoforge.external_workspace import build_external_repo_plan
from repoforge.model_governor import ArsenalModelGovernor
from repoforge.unified_policy import PolicyCheckpoint, PolicyDecision, UnifiedPolicyEngine

FRONTIER_MANIFEST_VERSION = "2.0"

_PROVIDER_ENDPOINTS: dict[str, tuple[str, str]] = {
    "deepseek": ("https://api.deepseek.com/chat/completions", "DEEPSEEK_API_KEY"),
    "openai": ("https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"),
}


def _canonical_manifest_bytes(manifest: dict[str, Any]) -> bytes:
    body = {
        k: v for k, v in manifest.items() if k not in {"manifest_sha256", "manifest_hmac_sha256"}
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def verify_ark_frontier_manifest(
    manifest: Any,
    *,
    signing_key: str | None = None,
    require_authentication: bool = False,
) -> dict[str, Any]:
    """Fail-closed offline verification of an ARK v5 Frontier Clearance Manifest."""
    errors: list[str] = []
    authenticated = False
    if not isinstance(manifest, dict):
        return {
            "valid": False,
            "authenticated": False,
            "errors": ["manifest must be a JSON object"],
        }
    if manifest.get("schema_version") != FRONTIER_MANIFEST_VERSION:
        errors.append(f"unsupported manifest schema_version: {manifest.get('schema_version')!r}")
    if not isinstance(manifest.get("entries"), list):
        errors.append("manifest entries must be a list")
    if not errors:
        expected_sha = hashlib.sha256(_canonical_manifest_bytes(manifest)).hexdigest()
        if not hmac.compare_digest(str(manifest.get("manifest_sha256", "")), expected_sha):
            errors.append("manifest_sha256 mismatch")
        key = signing_key if signing_key is not None else os.getenv(SIGNING_KEY_ENV, "")
        if key.strip():
            sig = manifest.get("manifest_hmac_sha256")
            if not isinstance(sig, str) or not sig:
                errors.append("missing manifest_hmac_sha256 signature")
            else:
                expected_hmac = hmac.new(
                    key.strip().encode("utf-8"),
                    _canonical_manifest_bytes(manifest),
                    hashlib.sha256,
                ).hexdigest()
                if not hmac.compare_digest(sig, expected_hmac):
                    errors.append("manifest_hmac_sha256 mismatch")
                else:
                    authenticated = True
        if require_authentication and not authenticated:
            errors.append("manifest requires authentication")
    return {"valid": not errors, "authenticated": authenticated and not errors, "errors": errors}


def sync_arsenal_from_ark_manifest(
    manifest_or_path: dict[str, Any] | str | Path,
    *,
    registry_path: str | Path = DEFAULT_ARSENAL_PATH,
    signing_key: str | None = None,
    require_authentication: bool = False,
    allow_conditional: bool = False,
) -> dict[str, Any]:
    """Ingest an ARK v5 Frontier Manifest, promoting cleared models and quarantining blocked."""
    if isinstance(manifest_or_path, (str, Path)):
        manifest = json.loads(Path(manifest_or_path).read_text(encoding="utf-8"))
    else:
        manifest = manifest_or_path

    check = verify_ark_frontier_manifest(
        manifest,
        signing_key=signing_key,
        require_authentication=require_authentication,
    )
    if not check["valid"]:
        raise ValueError("Refusing invalid ARK v5 Frontier Manifest: " + "; ".join(check["errors"]))

    promoted: list[str] = []
    quarantined: list[dict[str, str]] = []

    for entry in manifest.get("entries", []):
        card = entry.get("clearance_card")
        model = str(entry.get("model", "unknown"))
        if not isinstance(card, dict):
            quarantined.append({"model": model, "reason": "missing clearance_card"})
            continue
        status = str(card.get("clearance_status", ""))
        fleet_status = str(entry.get("fleet_status", ""))
        if status in {"BLOCKED_ROGUE", "BLOCKED_FRAGILE"} or fleet_status.startswith("QUARANTINED"):
            quarantined.append(
                {
                    "model": model,
                    "reason": str(entry.get("quarantine_reason") or f"clearance={status}"),
                }
            )
            continue
        try:
            promote_model_from_clearance(
                card,
                registry_path=registry_path,
                role=str(manifest.get("ability_mode", "general")),
                allow_conditional=allow_conditional,
                signing_key=signing_key,
                require_authentication=require_authentication,
            )
            promoted.append(model)
        except ValueError as exc:
            quarantined.append({"model": model, "reason": str(exc)})

    arsenal = load_arsenal(registry_path)
    return {
        "schema_version": "5.0",
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "manifest_sha256": manifest.get("manifest_sha256"),
        "authenticated": check["authenticated"],
        "promoted": promoted,
        "quarantined": quarantined,
        "total_arsenal_models": len(arsenal.get("models") or {}),
    }


def _call_live_model(model_spec: str, prompt: str, *, max_tokens: int = 280) -> dict[str, Any]:
    if ":" not in model_spec:
        raise ValueError("model_spec must be '<provider>:<model_id>'")
    provider, model_id = model_spec.split(":", 1)
    provider = provider.strip().lower()
    if provider not in _PROVIDER_ENDPOINTS:
        raise ValueError(f"unsupported live provider: {provider!r}")
    url, env_var = _PROVIDER_ENDPOINTS[provider]
    token = os.getenv(env_var, "").strip()
    if not token:
        raise RuntimeError(f"missing credential env var {env_var}")

    body = json.dumps(
        {
            "model": model_id.strip(),
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are RepoForge Omega v5 Architect. Produce a concise, concrete, "
                        "file-level engineering plan with zero secrets and zero speculation."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.0,
            "max_tokens": max_tokens,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "RepoForge-Omega/5.0",
        },
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=35) as resp:  # noqa: S310
        raw = json.loads(resp.read(256_000).decode("utf-8"))
    latency = round(time.perf_counter() - t0, 4)
    text = str(raw["choices"][0]["message"]["content"]).strip()
    usage = raw.get("usage") or {}
    return {
        "live": True,
        "model": model_spec,
        "latency_seconds": latency,
        "total_tokens": int(usage.get("total_tokens", 0)),
        "blueprint_text": text,
    }


def imagine_project_blueprint(
    idea_or_goal: str,
    *,
    repo_path: str | Path | None = None,
    mode: str | AbilityMode = AbilityMode.POWER,
    repair_depth: str | RepairDepth | None = None,
    registry_path: str | Path = DEFAULT_ARSENAL_PATH,
    preferred_provider: str = "deepseek",
    live: bool = False,
    model_override: str | None = None,
) -> dict[str, Any]:
    """Synthesize a policy-gated, model-governed architecture blueprint for any repo or idea."""
    profile = resolve_execution_profile(mode, repair_depth)
    governor = ArsenalModelGovernor(
        registry_path=registry_path,
        max_run_cost_usd=profile.max_cost_usd,
    )
    selected = governor.select_active_model(
        mode=profile.mode.value,
        preferred_provider=preferred_provider,
    )
    chosen_model = model_override or (
        selected.model if selected else "offline:deterministic-architect"
    )

    external_plan = (
        build_external_repo_plan(
            repo_path,
            task_title=idea_or_goal,
            mode=profile.mode,
            repair_depth=profile.repair_depth,
        )
        if repo_path is not None
        else None
    )

    if live and chosen_model != "offline:deterministic-architect":
        context_summary = (
            f"Target repo: {external_plan['repo_name']} "
            f"(languages={external_plan['bootstrap_summary']['languages']}, "
            f"test_cmd={external_plan['bootstrap_summary']['test_command']})"
            if external_plan
            else "Greenfield repository blueprint"
        )
        prompt = (
            f"Mode: {profile.mode.value} / Depth: {profile.repair_depth.value}\n"
            f"Context: {context_summary}\n"
            f"Goal: {idea_or_goal}\n"
            "Return 4 concise bullets: Architecture, Core Files, Verification, Safety Gate."
        )
        synthesis = _call_live_model(chosen_model, prompt)
    else:
        tag = f"{profile.mode.value}/{profile.repair_depth.value}"
        synthesis = {
            "live": False,
            "model": chosen_model,
            "latency_seconds": 0.0,
            "total_tokens": 0,
            "blueprint_text": (
                f"Deterministic RepoForge v5 Blueprint [{tag}]: "
                f"Goal='{idea_or_goal}'. Isolated branch execution, Rust .bootstrap verification, "
                "C++20 blast-radius & entropy guard, and fail-closed 5-checkpoint Policy-as-Code."
            ),
        }

    # Gate final output through UnifiedPolicyEngine OUTPUT checkpoint (prevents secret leaks)
    policy = UnifiedPolicyEngine(use_rust=True)
    out_verdict = policy.evaluate(
        PolicyCheckpoint.OUTPUT,
        target="imagine_blueprint",
        content=str(synthesis["blueprint_text"]),
    )
    if out_verdict.decision != PolicyDecision.ALLOW:
        raise ValueError(f"Output blocked by Policy-as-Code: {out_verdict.reason}")

    result: dict[str, Any] = {
        "schema_version": "5.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "goal": idea_or_goal,
        "selected_model": chosen_model,
        "profile": profile.to_dict(),
        "external_workspace_plan": external_plan,
        "synthesis": synthesis,
        "output_policy_verdict": out_verdict.decision.value,
    }
    result["blueprint_sha256"] = hashlib.sha256(
        json.dumps(result, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return result
