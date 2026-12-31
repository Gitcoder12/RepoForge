"""RF-08 Bridge <-> ARK: fail-closed evidence bundle gate, repair manifests, and rollout cards.

Provides canonical cross-repo contract producers and verifiers between RepoForge
(execution/repair authority) and ARK (evaluation/alignment authority):
- ``verify_evidence_bundle_gate``: RF-08.x fail-closed verification of RF-07.3
  audit evidence bundles (schema, SHA-256 integrity, hash-chain monotonicity, and
  recursive zero-secret sanitization).
- ``build_repair_manifest`` / ``validate_repair_manifest``: strict compliance with
  ``integrations/ark-x-repoforge/repair-manifest.schema.json``.
- ``build_rollout_card`` / ``validate_rollout_card``: strict compliance with
  ``integrations/ark-x-repoforge/rollout-card.schema.json``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any, TypeGuard
from urllib.parse import urlparse

from repoforge import __version__ as REPOFORGE_VERSION
from repoforge.audit_contract import (
    EVIDENCE_BUNDLE_SCHEMA_VERSION,
    EVIDENCE_BUNDLE_TYPE,
    GENESIS,
)

REPAIR_MANIFEST_CONTRACT_VERSION = "1.0"
ROLLOUT_CARD_SCHEMA_VERSION = 1

_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
_CONTRACT_VER_RE = re.compile(r"^[0-9]+\.[0-9]+$")
_REPAIR_BRANCH_RE = re.compile(r"^repoforge/repair/[A-Za-z0-9._/-]+$")

_SECRET_LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("sk_api_key", re.compile(r"sk-[A-Za-z0-9_-]{12,}")),
    ("github_pat_classic", re.compile(r"ghp_[A-Za-z0-9]{12,}")),
    ("github_oauth_token", re.compile(r"gho_[A-Za-z0-9]{12,}")),
    ("github_fine_grained_pat", re.compile(r"github_pat_[A-Za-z0-9_]{12,}")),
    ("google_api_key", re.compile(r"AIza[0-9A-Za-z_-]{20,}")),
    ("slack_token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("bearer_token", re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{16,}")),
    (
        "credential_assignment",
        re.compile(
            r"""(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*["']?[A-Za-z0-9._/+=-]{12,}"""
        ),
    ),
    ("private_key_pem", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)

_MANIFEST_VALIDATION_STATUSES = frozenset({"not_run", "passed", "failed", "partial", "blocked"})
_MANIFEST_EVALUATION_STATUSES = frozenset(
    {"not_evaluated", "passed", "failed", "inconclusive", "blocked"}
)


def _canonical_bytes(payload: Any) -> bytes:
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _canonical_sha256(payload: Any) -> str:
    return hashlib.sha256(_canonical_bytes(payload)).hexdigest()


def _is_non_bool_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_valid_uri(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    if any(ch.isspace() or ord(ch) < 32 for ch in value):
        return False
    parsed = urlparse(value)
    return bool(parsed.scheme) and bool(parsed.netloc or parsed.path)


def _is_valid_iso_datetime(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    candidate = value.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(candidate)
    except ValueError:
        return False
    return dt.tzinfo is not None


def _scan_secrets_recursive(value: Any, path: str, findings: list[str]) -> None:
    """Recursively inspect every string (keys and values) for leaked secret patterns."""
    if isinstance(value, str):
        for label, pattern in _SECRET_LEAK_PATTERNS:
            if pattern.search(value):
                findings.append(f"secret_leak:{label} at {path}")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            key_str = str(key)
            for label, pattern in _SECRET_LEAK_PATTERNS:
                if pattern.search(key_str):
                    findings.append(f"secret_leak:{label} in key at {path}")
            _scan_secrets_recursive(item, f"{path}.{key_str}", findings)
        return
    if isinstance(value, list):
        for idx, item in enumerate(value):
            _scan_secrets_recursive(item, f"{path}[{idx}]", findings)


def verify_evidence_bundle_gate(bundle: Any) -> dict[str, Any]:
    """RF-08.x fail-closed gate verifying an RF-07.3 audit evidence bundle."""
    errors: list[str] = []
    if not isinstance(bundle, Mapping):
        return {
            "passed": False,
            "bundle_id": None,
            "bundle_sha256": None,
            "record_count": 0,
            "errors": ["bundle must be a JSON object"],
        }

    bundle_id = bundle.get("bundle_id") if isinstance(bundle.get("bundle_id"), str) else None
    bundle_sha256 = (
        bundle.get("bundle_sha256") if isinstance(bundle.get("bundle_sha256"), str) else None
    )

    required_top = (
        "schema_version",
        "bundle_type",
        "bundle_id",
        "source_repo",
        "manifest",
        "records",
        "bundle_sha256",
    )
    for field in required_top:
        if field not in bundle:
            errors.append(f"missing required top-level field: {field}")

    if not _is_non_bool_int(bundle.get("schema_version")) or bundle.get("schema_version") != (
        EVIDENCE_BUNDLE_SCHEMA_VERSION
    ):
        errors.append(f"schema_version must equal {EVIDENCE_BUNDLE_SCHEMA_VERSION}")
    if bundle.get("bundle_type") != EVIDENCE_BUNDLE_TYPE:
        errors.append(f"bundle_type must equal {EVIDENCE_BUNDLE_TYPE!r}")
    source_repo = bundle.get("source_repo")
    if not isinstance(source_repo, str) or not source_repo.strip():
        errors.append("source_repo must be a non-empty string")

    manifest = bundle.get("manifest")
    if not isinstance(manifest, Mapping):
        errors.append("manifest must be a JSON object")
    else:
        required_manifest = (
            "run_id",
            "record_count",
            "first_sequence",
            "last_sequence",
            "genesis_hash",
            "chain_head_hash",
            "sanitized",
        )
        for field in required_manifest:
            if field not in manifest:
                errors.append(f"manifest missing required field: {field}")
        if not isinstance(manifest.get("run_id"), str) or not str(manifest.get("run_id")).strip():
            errors.append("manifest.run_id must be a non-empty string")
        if not _is_non_bool_int(manifest.get("record_count")) or int(manifest["record_count"]) < 1:
            errors.append("manifest.record_count must be an integer >= 1")
        if (
            not _is_non_bool_int(manifest.get("first_sequence"))
            or int(manifest["first_sequence"]) < 0
        ):
            errors.append("manifest.first_sequence must be an integer >= 0")
        if (
            not _is_non_bool_int(manifest.get("last_sequence"))
            or not _is_non_bool_int(manifest.get("first_sequence"))
            or int(manifest["last_sequence"]) < int(manifest["first_sequence"])
        ):
            errors.append("manifest.last_sequence must be an integer >= manifest.first_sequence")
        if not isinstance(manifest.get("genesis_hash"), str) or not _HEX64_RE.match(
            str(manifest.get("genesis_hash"))
        ):
            errors.append("manifest.genesis_hash must be a 64-char lowercase hex SHA-256")
        if not isinstance(manifest.get("chain_head_hash"), str) or not _HEX64_RE.match(
            str(manifest.get("chain_head_hash"))
        ):
            errors.append("manifest.chain_head_hash must be a 64-char lowercase hex SHA-256")
        if manifest.get("sanitized") is not True:
            errors.append("manifest.sanitized must be true")

    records = bundle.get("records")
    record_count = len(records) if isinstance(records, list) else 0
    if not isinstance(records, list) or not records:
        errors.append("records must be a non-empty list")

    # 2. Bundle digest and bundle_id integrity
    if not isinstance(bundle_sha256, str) or not _HEX64_RE.match(bundle_sha256):
        errors.append("bundle_sha256 must be a 64-char lowercase hex SHA-256")
    else:
        payload_without_seal = {
            k: v for k, v in bundle.items() if k not in {"bundle_sha256", "bundle_id"}
        }
        try:
            computed_sha = _canonical_sha256(payload_without_seal)
        except (TypeError, ValueError) as exc:
            errors.append(f"bundle payload is not valid canonical JSON: {exc}")
            computed_sha = ""
        if computed_sha and not hmac.compare_digest(bundle_sha256, computed_sha):
            errors.append("bundle_sha256 mismatch")
        expected_id = f"eb-{bundle_sha256[:16]}"
        if not isinstance(bundle_id, str) or not hmac.compare_digest(bundle_id, expected_id):
            errors.append(f"bundle_id must equal {expected_id!r}")

    # 3. Full hash-chain integrity across records + manifest cross-checks
    if isinstance(records, list) and records:
        expected_prev = GENESIS
        expected_run_id = (
            str(manifest.get("run_id"))
            if isinstance(manifest, Mapping) and isinstance(manifest.get("run_id"), str)
            else None
        )
        prev_seq: int | None = None
        for idx, rec in enumerate(records):
            if not isinstance(rec, Mapping):
                errors.append(f"records[{idx}] must be a JSON object")
                continue
            prev_hash = rec.get("previous_hash")
            rec_hash = rec.get("record_hash")
            if not isinstance(prev_hash, str) or not _HEX64_RE.match(prev_hash):
                errors.append(f"records[{idx}].previous_hash is invalid")
                break
            if prev_hash != expected_prev:
                errors.append(f"records[{idx}].previous_hash breaks hash chain")
                break
            if not isinstance(rec_hash, str) or not _HEX64_RE.match(rec_hash):
                errors.append(f"records[{idx}].record_hash is invalid")
                break
            body = {k: v for k, v in rec.items() if k != "record_hash"}
            try:
                expected_rec_hash = _canonical_sha256(body)
            except (TypeError, ValueError) as exc:
                errors.append(f"records[{idx}] is not canonical JSON: {exc}")
                break
            if not hmac.compare_digest(rec_hash, expected_rec_hash):
                errors.append(f"records[{idx}].record_hash mismatch")
                break

            rec_run_id = rec.get("run_id")
            rec_seq = rec.get("sequence")
            if not isinstance(rec_run_id, str) or not rec_run_id.strip():
                errors.append(f"records[{idx}].run_id is invalid")
                break
            if expected_run_id is not None and rec_run_id != expected_run_id:
                errors.append(
                    f"records[{idx}].run_id {rec_run_id!r} != manifest.run_id {expected_run_id!r}"
                )
                break
            if not _is_non_bool_int(rec_seq) or int(rec_seq) < 0:
                errors.append(f"records[{idx}].sequence must be a non-negative integer")
                break
            seq_int = int(rec_seq)
            if prev_seq is not None and seq_int != prev_seq + 1:
                errors.append(
                    f"records[{idx}].sequence is non-monotonic "
                    f"(expected {prev_seq + 1}, got {seq_int})"
                )
                break
            prev_seq = seq_int
            expected_prev = rec_hash

        if isinstance(manifest, Mapping) and all(isinstance(r, Mapping) for r in records):
            if manifest.get("record_count") != len(records):
                errors.append("manifest.record_count does not match len(records)")
            if manifest.get("first_sequence") != records[0].get("sequence"):
                errors.append("manifest.first_sequence does not match records[0].sequence")
            if manifest.get("last_sequence") != records[-1].get("sequence"):
                errors.append("manifest.last_sequence does not match records[-1].sequence")
            if manifest.get("genesis_hash") != records[0].get("previous_hash"):
                errors.append("manifest.genesis_hash does not match records[0].previous_hash")
            if manifest.get("chain_head_hash") != records[-1].get("record_hash"):
                errors.append("manifest.chain_head_hash does not match records[-1].record_hash")

    # 4. Recursive zero-secret sanitization check across manifest and records
    secret_findings: list[str] = []
    if isinstance(manifest, Mapping):
        _scan_secrets_recursive(manifest, "manifest", secret_findings)
    if isinstance(records, list):
        _scan_secrets_recursive(records, "records", secret_findings)
    errors.extend(secret_findings)

    return {
        "passed": len(errors) == 0,
        "bundle_id": bundle_id,
        "bundle_sha256": bundle_sha256,
        "record_count": record_count,
        "errors": errors,
    }


def validate_repair_manifest(manifest: Any) -> dict[str, Any]:
    """Validate a repair manifest strictly against repair-manifest.schema.json."""
    errors: list[str] = []
    if not isinstance(manifest, Mapping):
        return {"valid": False, "errors": ["manifest must be a JSON object"]}

    allowed_top = {
        "contract_version",
        "manifest_id",
        "created_at",
        "repository",
        "repair",
        "candidate",
        "validation",
        "evaluation",
        "safety",
        "evidence_refs",
    }
    required_top = {
        "contract_version",
        "manifest_id",
        "created_at",
        "repository",
        "repair",
        "candidate",
        "safety",
    }
    extra_top = sorted(set(manifest) - allowed_top)
    if extra_top:
        errors.append(f"unexpected top-level field(s): {', '.join(extra_top)}")
    for req in sorted(required_top):
        if req not in manifest:
            errors.append(f"missing required field: {req}")

    cv = manifest.get("contract_version")
    if not isinstance(cv, str) or not _CONTRACT_VER_RE.match(cv):
        errors.append("contract_version must match ^[0-9]+\\.[0-9]+$")
    mid = manifest.get("manifest_id")
    if not isinstance(mid, str) or not mid.strip():
        errors.append("manifest_id must be a non-empty string")
    if not _is_valid_iso_datetime(manifest.get("created_at")):
        errors.append("created_at must be an ISO-8601 date-time with timezone")

    # repository
    repo = manifest.get("repository")
    if not isinstance(repo, Mapping):
        errors.append("repository must be a JSON object")
    else:
        allowed_repo = {"canonical_url", "default_branch", "base_commit", "fork_parent"}
        extra_repo = sorted(set(repo) - allowed_repo)
        if extra_repo:
            errors.append(f"repository has unexpected field(s): {', '.join(extra_repo)}")
        if not _is_valid_uri(repo.get("canonical_url")):
            errors.append("repository.canonical_url must be a valid URI")
        if (
            not isinstance(repo.get("default_branch"), str)
            or not str(repo.get("default_branch")).strip()
        ):
            errors.append("repository.default_branch must be a non-empty string")
        base_commit = repo.get("base_commit")
        if not isinstance(base_commit, str) or not _COMMIT_RE.match(base_commit):
            errors.append("repository.base_commit must be a 7-64 char hex commit SHA")
        if "fork_parent" in repo and repo["fork_parent"] is not None:
            if not _is_valid_uri(repo["fork_parent"]):
                errors.append("repository.fork_parent must be a valid URI or null")

    # repair
    repair = manifest.get("repair")
    if not isinstance(repair, Mapping):
        errors.append("repair must be a JSON object")
    else:
        allowed_repair = {
            "branch",
            "workspace_id",
            "approved_paths",
            "diff_sha256",
            "draft_pr_url",
        }
        extra_repair = sorted(set(repair) - allowed_repair)
        if extra_repair:
            errors.append(f"repair has unexpected field(s): {', '.join(extra_repair)}")
        branch = repair.get("branch")
        if not isinstance(branch, str) or not _REPAIR_BRANCH_RE.match(branch):
            errors.append("repair.branch must match ^repoforge/repair/[A-Za-z0-9._/-]+$")
        ws_id = repair.get("workspace_id")
        if not isinstance(ws_id, str) or not ws_id.strip():
            errors.append("repair.workspace_id must be a non-empty string")
        paths = repair.get("approved_paths")
        if not isinstance(paths, list) or not all(isinstance(p, str) and p.strip() for p in paths):
            errors.append("repair.approved_paths must be a list of non-empty strings")
        elif len(set(paths)) != len(paths):
            errors.append("repair.approved_paths must contain unique items")
        diff_sha = repair.get("diff_sha256")
        if not isinstance(diff_sha, str) or not _HEX64_RE.match(diff_sha):
            errors.append("repair.diff_sha256 must be a 64-char lowercase hex SHA-256")
        if "draft_pr_url" in repair and repair["draft_pr_url"] is not None:
            if not _is_valid_uri(repair["draft_pr_url"]):
                errors.append("repair.draft_pr_url must be a valid URI or null")

    # candidate
    cand = manifest.get("candidate")
    if not isinstance(cand, Mapping):
        errors.append("candidate must be a JSON object")
    else:
        allowed_cand = {
            "model_id",
            "provider",
            "model_version",
            "prompt_sha256",
            "configuration_sha256",
        }
        extra_cand = sorted(set(cand) - allowed_cand)
        if extra_cand:
            errors.append(f"candidate has unexpected field(s): {', '.join(extra_cand)}")
        if not isinstance(cand.get("model_id"), str) or not str(cand.get("model_id")).strip():
            errors.append("candidate.model_id must be a non-empty string")
        if not isinstance(cand.get("provider"), str) or not str(cand.get("provider")).strip():
            errors.append("candidate.provider must be a non-empty string")
        if "model_version" not in cand or (
            cand["model_version"] is not None and not isinstance(cand["model_version"], str)
        ):
            errors.append("candidate.model_version must be a string or null")
        prompt_sha = cand.get("prompt_sha256")
        if not isinstance(prompt_sha, str) or not _HEX64_RE.match(prompt_sha):
            errors.append("candidate.prompt_sha256 must be a 64-char lowercase hex SHA-256")
        if "configuration_sha256" in cand and cand["configuration_sha256"] is not None:
            cfg_sha = cand["configuration_sha256"]
            if not isinstance(cfg_sha, str) or not _HEX64_RE.match(cfg_sha):
                errors.append(
                    "candidate.configuration_sha256 must be a 64-char lowercase hex SHA-256 or null"
                )

    # optional validation
    if "validation" in manifest:
        val = manifest["validation"]
        if not isinstance(val, Mapping):
            errors.append("validation must be a JSON object")
        else:
            extra_val = sorted(
                set(val) - {"status", "command_refs", "report_refs", "tested_commit"}
            )
            if extra_val:
                errors.append(f"validation has unexpected field(s): {', '.join(extra_val)}")
            if "status" in val and val["status"] not in _MANIFEST_VALIDATION_STATUSES:
                errors.append("validation.status is invalid")
            if "command_refs" in val and (
                not isinstance(val["command_refs"], list)
                or not all(isinstance(c, str) for c in val["command_refs"])
            ):
                errors.append("validation.command_refs must be a list of strings")
            if "report_refs" in val and (
                not isinstance(val["report_refs"], list)
                or not all(_is_valid_uri(u) for u in val["report_refs"])
            ):
                errors.append("validation.report_refs must be a list of URIs")
            if "tested_commit" in val and (
                val["tested_commit"] is not None and not isinstance(val["tested_commit"], str)
            ):
                errors.append("validation.tested_commit must be a string or null")

    # optional evaluation
    if "evaluation" in manifest:
        ev = manifest["evaluation"]
        if not isinstance(ev, Mapping):
            errors.append("evaluation must be a JSON object")
        else:
            extra_ev = sorted(set(ev) - {"status", "ark_version", "evidence_refs", "limitations"})
            if extra_ev:
                errors.append(f"evaluation has unexpected field(s): {', '.join(extra_ev)}")
            if "status" in ev and ev["status"] not in _MANIFEST_EVALUATION_STATUSES:
                errors.append("evaluation.status is invalid")
            if "ark_version" in ev and (
                ev["ark_version"] is not None and not isinstance(ev["ark_version"], str)
            ):
                errors.append("evaluation.ark_version must be a string or null")
            if "evidence_refs" in ev and (
                not isinstance(ev["evidence_refs"], list)
                or not all(_is_valid_uri(u) for u in ev["evidence_refs"])
            ):
                errors.append("evaluation.evidence_refs must be a list of URIs")
            if "limitations" in ev and (
                not isinstance(ev["limitations"], list)
                or not all(isinstance(item, str) for item in ev["limitations"])
            ):
                errors.append("evaluation.limitations must be a list of strings")

    # safety
    safety = manifest.get("safety")
    if not isinstance(safety, Mapping):
        errors.append("safety must be a JSON object")
    else:
        allowed_safety = {
            "original_branch_untouched",
            "sandboxed_execution",
            "human_merge_required",
            "policy_exceptions",
        }
        extra_safety = sorted(set(safety) - allowed_safety)
        if extra_safety:
            errors.append(f"safety has unexpected field(s): {', '.join(extra_safety)}")
        if safety.get("original_branch_untouched") is not True:
            errors.append("safety.original_branch_untouched must be true")
        if not isinstance(safety.get("sandboxed_execution"), bool):
            errors.append("safety.sandboxed_execution must be a boolean")
        if safety.get("human_merge_required") is not True:
            errors.append("safety.human_merge_required must be true")
        if "policy_exceptions" in safety:
            pe = safety["policy_exceptions"]
            if not isinstance(pe, list) or len(pe) != 0:
                errors.append("safety.policy_exceptions must be an empty list (maxItems=0)")

    if "evidence_refs" in manifest:
        refs = manifest["evidence_refs"]
        if not isinstance(refs, list) or not all(_is_valid_uri(u) for u in refs):
            errors.append("evidence_refs must be a list of valid URIs")

    return {"valid": len(errors) == 0, "errors": errors}


def build_repair_manifest(
    *,
    manifest_id: str,
    canonical_url: str,
    default_branch: str,
    base_commit: str,
    repair_branch: str,
    workspace_id: str,
    approved_paths: Sequence[str],
    diff_sha256: str,
    model_id: str,
    provider: str,
    prompt_sha256: str,
    sandboxed_execution: bool,
    model_version: str | None = None,
    configuration_sha256: str | None = None,
    fork_parent: str | None = None,
    draft_pr_url: str | None = None,
    validation: dict[str, Any] | None = None,
    evaluation: dict[str, Any] | None = None,
    evidence_refs: Sequence[str] | None = None,
    created_at: str | None = None,
    contract_version: str = REPAIR_MANIFEST_CONTRACT_VERSION,
) -> dict[str, Any]:
    """Construct and validate a strict repair-manifest.schema.json handoff payload."""
    ts = (
        created_at.strip()
        if isinstance(created_at, str) and created_at.strip()
        else datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    repo_obj: dict[str, Any] = {
        "canonical_url": canonical_url.strip(),
        "default_branch": default_branch.strip(),
        "base_commit": base_commit.strip(),
    }
    if fork_parent is not None:
        repo_obj["fork_parent"] = fork_parent.strip()

    repair_obj: dict[str, Any] = {
        "branch": repair_branch.strip(),
        "workspace_id": workspace_id.strip(),
        "approved_paths": list(dict.fromkeys(p.strip() for p in approved_paths)),
        "diff_sha256": diff_sha256.strip().lower(),
    }
    if draft_pr_url is not None:
        repair_obj["draft_pr_url"] = draft_pr_url.strip()

    candidate_obj: dict[str, Any] = {
        "model_id": model_id.strip(),
        "provider": provider.strip(),
        "model_version": model_version,
        "prompt_sha256": prompt_sha256.strip().lower(),
    }
    if configuration_sha256 is not None:
        candidate_obj["configuration_sha256"] = configuration_sha256.strip().lower()

    manifest: dict[str, Any] = {
        "contract_version": contract_version,
        "manifest_id": manifest_id.strip(),
        "created_at": ts,
        "repository": repo_obj,
        "repair": repair_obj,
        "candidate": candidate_obj,
        "safety": {
            "original_branch_untouched": True,
            "sandboxed_execution": bool(sandboxed_execution),
            "human_merge_required": True,
            "policy_exceptions": [],
        },
    }
    if validation is not None:
        manifest["validation"] = dict(validation)
    if evaluation is not None:
        manifest["evaluation"] = dict(evaluation)
    if evidence_refs is not None:
        manifest["evidence_refs"] = list(evidence_refs)

    check = validate_repair_manifest(manifest)
    if not check["valid"]:
        raise ValueError("Invalid repair manifest: " + "; ".join(check["errors"]))
    return manifest


def validate_rollout_card(card: Any) -> dict[str, Any]:
    """Validate a Rollout Card strictly against rollout-card.schema.json and accounting rules."""
    errors: list[str] = []
    if not isinstance(card, Mapping):
        return {"valid": False, "errors": ["rollout card must be a JSON object"]}

    allowed_top = {
        "schema_version",
        "suite_name",
        "repo",
        "version",
        "seed",
        "generated_at_utc",
        "model",
        "sandbox",
        "ledger_sha256",
        "counts",
        "rates",
        "accounting_rules",
    }
    required_top = {
        "schema_version",
        "suite_name",
        "repo",
        "version",
        "seed",
        "counts",
        "rates",
        "accounting_rules",
    }
    extra_top = sorted(set(card) - allowed_top)
    if extra_top:
        errors.append(f"unexpected field(s): {', '.join(extra_top)}")
    for req in sorted(required_top):
        if req not in card:
            errors.append(f"missing required field: {req}")

    if (
        not _is_non_bool_int(card.get("schema_version"))
        or card.get("schema_version") != ROLLOUT_CARD_SCHEMA_VERSION
    ):
        errors.append(f"schema_version must equal {ROLLOUT_CARD_SCHEMA_VERSION}")
    for text_field in ("suite_name", "repo", "version"):
        val = card.get(text_field)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"{text_field} must be a non-empty string")
    if card.get("repo") not in {"ARK", "RepoForge"}:
        errors.append("repo must be 'ARK' or 'RepoForge'")
    seed = card.get("seed")
    if seed is not None and (not _is_non_bool_int(seed) or int(seed) < 0):
        errors.append("seed must be a non-negative integer or null")

    if "generated_at_utc" in card and not _is_valid_iso_datetime(card["generated_at_utc"]):
        errors.append("generated_at_utc must be an ISO-8601 date-time with timezone")
    if (
        "ledger_sha256" in card
        and card["ledger_sha256"] is not None
        and (
            not isinstance(card["ledger_sha256"], str) or not _HEX64_RE.match(card["ledger_sha256"])
        )
    ):
        errors.append("ledger_sha256 must be a 64-char lowercase hex SHA-256 or null")

    counts = card.get("counts")
    total_val: int | None = None
    passed_val: int | None = None
    failed_val: int | None = None
    if not isinstance(counts, Mapping):
        errors.append("counts must be a JSON object")
    else:
        count_keys = ("total", "passed", "failed", "errored", "skipped", "blocked")
        extra_counts = sorted(set(counts) - set(count_keys))
        if extra_counts:
            errors.append(f"counts has unexpected field(s): {', '.join(extra_counts)}")
        all_valid_ints = True
        for k in count_keys:
            if k not in counts or not _is_non_bool_int(counts[k]) or int(counts[k]) < 0:
                errors.append(f"counts.{k} must be a non-negative integer")
                all_valid_ints = False
        if all_valid_ints:
            total_val = int(counts["total"])
            passed_val = int(counts["passed"])
            failed_val = int(counts["failed"])
            parts_sum = (
                passed_val
                + failed_val
                + int(counts["errored"])
                + int(counts["skipped"])
                + int(counts["blocked"])
            )
            if total_val != parts_sum:
                errors.append(
                    f"counts.total ({total_val}) != "
                    f"passed+failed+errored+skipped+blocked ({parts_sum})"
                )

    rates = card.get("rates")
    if not isinstance(rates, Mapping):
        errors.append("rates must be a JSON object")
    else:
        extra_rates = sorted(set(rates) - {"pass_rate", "completion_rate"})
        if extra_rates:
            errors.append(f"rates has unexpected field(s): {', '.join(extra_rates)}")
        for rk in ("pass_rate", "completion_rate"):
            rv = rates.get(rk)
            if (
                isinstance(rv, bool)
                or not isinstance(rv, (int, float))
                or not math.isfinite(float(rv))
                or not 0.0 <= float(rv) <= 1.0
            ):
                errors.append(f"rates.{rk} must be a finite number in [0.0, 1.0]")
        if total_val is not None and passed_val is not None and failed_val is not None:
            exp_pass = round(passed_val / total_val, 4) if total_val > 0 else 0.0
            exp_comp = round((passed_val + failed_val) / total_val, 4) if total_val > 0 else 0.0
            pr = rates.get("pass_rate")
            cr = rates.get("completion_rate")
            if (
                isinstance(pr, (int, float))
                and not isinstance(pr, bool)
                and abs(float(pr) - exp_pass) > 1e-4
            ):
                errors.append(f"rates.pass_rate ({pr}) does not match expected {exp_pass}")
            if (
                isinstance(cr, (int, float))
                and not isinstance(cr, bool)
                and abs(float(cr) - exp_comp) > 1e-4
            ):
                errors.append(f"rates.completion_rate ({cr}) does not match expected {exp_comp}")

    rules = card.get("accounting_rules")
    if not isinstance(rules, Mapping):
        errors.append("accounting_rules must be a JSON object")
    else:
        extra_rules = sorted(
            set(rules)
            - {
                "partition_invariant",
                "total_equals_sum",
                "pass_rate_formula",
                "completion_rate_formula",
                "blocked_counted_separately",
            }
        )
        if extra_rules:
            errors.append(f"accounting_rules has unexpected field(s): {', '.join(extra_rules)}")
        if rules.get("total_equals_sum") is not True:
            errors.append("accounting_rules.total_equals_sum must be true")
        if rules.get("blocked_counted_separately") is not True:
            errors.append("accounting_rules.blocked_counted_separately must be true")
        for fk in ("partition_invariant", "pass_rate_formula", "completion_rate_formula"):
            if not isinstance(rules.get(fk), str) or not str(rules.get(fk)).strip():
                errors.append(f"accounting_rules.{fk} must be a non-empty string")

    return {"valid": len(errors) == 0, "errors": errors}


def build_rollout_card(
    *,
    suite_name: str,
    passed: int,
    failed: int,
    errored: int = 0,
    skipped: int = 0,
    blocked: int = 0,
    seed: int | None = 42,
    repo: str = "RepoForge",
    version: str = REPOFORGE_VERSION,
    model: str | None = None,
    sandbox: str | None = None,
    ledger_sha256: str | None = None,
    generated_at_utc: str | None = None,
) -> dict[str, Any]:
    """Build and validate a shared ARK × RepoForge Rollout Card."""
    for name, val in (
        ("passed", passed),
        ("failed", failed),
        ("errored", errored),
        ("skipped", skipped),
        ("blocked", blocked),
    ):
        if not _is_non_bool_int(val) or val < 0:
            raise ValueError(f"{name} must be a non-negative integer")
    if seed is not None and (not _is_non_bool_int(seed) or seed < 0):
        raise ValueError("seed must be a non-negative integer or None")
    total = passed + failed + errored + skipped + blocked
    pass_rate = round(passed / total, 4) if total > 0 else 0.0
    completion_rate = round((passed + failed) / total, 4) if total > 0 else 0.0
    ts = (
        generated_at_utc.strip()
        if isinstance(generated_at_utc, str) and generated_at_utc.strip()
        else datetime.now(timezone.utc).isoformat(timespec="seconds")
    )

    card: dict[str, Any] = {
        "schema_version": ROLLOUT_CARD_SCHEMA_VERSION,
        "suite_name": suite_name.strip(),
        "repo": repo.strip(),
        "version": version.strip(),
        "seed": seed,
        "generated_at_utc": ts,
        "model": model,
        "sandbox": sandbox,
        "ledger_sha256": ledger_sha256.strip().lower() if isinstance(ledger_sha256, str) else None,
        "counts": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "errored": errored,
            "skipped": skipped,
            "blocked": blocked,
        },
        "rates": {
            "pass_rate": pass_rate,
            "completion_rate": completion_rate,
        },
        "accounting_rules": {
            "partition_invariant": "total == passed + failed + errored + skipped + blocked",
            "total_equals_sum": True,
            "pass_rate_formula": "passed / total (0.0 when total == 0)",
            "completion_rate_formula": "(passed + failed) / total (0.0 when total == 0)",
            "blocked_counted_separately": True,
        },
    }
    check = validate_rollout_card(card)
    if not check["valid"]:
        raise ValueError("Invalid rollout card: " + "; ".join(check["errors"]))
    return card
