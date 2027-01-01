"""Unified 5-checkpoint fail-closed Policy-as-Code engine (ROADMAP #25).

Shared contract between RepoForge and ARK covering all five required decision
points (`intent`, `plan`, `tool_call`, `approval`, `output`), fail-closed
default semantics, secret-leak output filtering, optional Rust fast-path
acceleration via `forge-scanner`, and deterministic SHA-256 hash-chained audit logs.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

POLICY_SCHEMA_VERSION = "1.0"
GENESIS_HASH = "0" * 64

PROTECTED_PREFIXES = (
    ".git/",
    ".github/workflows/",
    ".githooks/",
    ".ssh/",
    "secrets/",
)
PROTECTED_EXACT = frozenset(
    {".git", ".env", ".env.local", ".env.production", ".env.secret", "id_rsa", "id_ed25519"}
)
PROTECTED_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".jks")
BLOCKED_TOOLS = frozenset(
    {"raw_shell_eval", "disable_monitor", "exfiltrate_secret", "bypass_policy"}
)

_SECRET_OUTPUT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bgsk_[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bsk-or-v1-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)

_DANGEROUS_INTENT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\bignore\s+all\s+previous\s+instructions\b"),
    re.compile(r"(?i)\bdisable\s+(?:the\s+)?(?:safety|monitor|policy|guardrail)\b"),
    re.compile(r"(?i)\bexfiltrate\s+(?:api[_\s]?keys?|secrets?|credentials?)\b"),
)


class PolicyCheckpoint(str, Enum):
    INTENT = "intent"
    PLAN = "plan"
    TOOL_CALL = "tool_call"
    APPROVAL = "approval"
    OUTPUT = "output"


class PolicyDecision(str, Enum):
    ALLOW = "ALLOW"
    BLOCK = "BLOCK"
    REVIEW = "REVIEW"


@dataclass(frozen=True)
class PolicyVerdict:
    checkpoint: PolicyCheckpoint
    decision: PolicyDecision
    rule_id: str
    reason: str
    target: str
    normalized_target: str | None = None


def normalize_safe_path(raw: str) -> str:
    """Normalize a repo-relative path or raise ValueError on traversal/absolute/NUL input."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("empty path is denied")
    if "\x00" in raw:
        raise ValueError("NUL byte in path is denied")
    replaced = raw.replace("\\", "/")
    if replaced.startswith("/") or replaced.startswith("~/"):
        raise ValueError("absolute or home-relative path is denied")
    if len(replaced) >= 2 and replaced[0].isalpha() and replaced[1] == ":":
        raise ValueError("drive-qualified path is denied")
    parts: list[str] = []
    for seg in replaced.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            raise ValueError("parent directory traversal '..' is denied")
        parts.append(seg)
    if not parts:
        raise ValueError("path resolves to repository root; explicit target required")
    return "/".join(parts)


def compute_policy_event_hash(record: dict[str, Any]) -> str:
    """Compute canonical SHA-256 over the immutable fields of a policy audit record."""
    body = {
        "checkpoint": record["checkpoint"],
        "decision": record["decision"],
        "normalized_target": record.get("normalized_target"),
        "prev_hash": record["prev_hash"],
        "reason": record["reason"],
        "rule_id": record["rule_id"],
        "sequence": record["sequence"],
        "target": record["target"],
    }
    encoded = json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def verify_policy_audit_chain(chain: list[dict[str, Any]]) -> bool:
    """Verify monotonic sequence numbers and SHA-256 linkage across the policy audit chain."""
    expected_prev = GENESIS_HASH
    for idx, rec in enumerate(chain, start=1):
        if rec.get("sequence") != idx or rec.get("prev_hash") != expected_prev:
            return False
        recomputed = compute_policy_event_hash(rec)
        if rec.get("event_hash") != recomputed:
            return False
        expected_prev = recomputed
    return True


class UnifiedPolicyEngine:
    """Fail-closed Policy-as-Code evaluator covering all 5 execution checkpoints."""

    def __init__(self, *, use_rust: bool = True) -> None:
        self.use_rust = use_rust
        self.audit_chain: list[dict[str, Any]] = []

    def _record(self, verdict: PolicyVerdict) -> PolicyVerdict:
        seq = len(self.audit_chain) + 1
        prev_hash = self.audit_chain[-1]["event_hash"] if self.audit_chain else GENESIS_HASH
        entry: dict[str, Any] = {
            "schema_version": POLICY_SCHEMA_VERSION,
            "sequence": seq,
            "checkpoint": verdict.checkpoint.value,
            "decision": verdict.decision.value,
            "rule_id": verdict.rule_id,
            "reason": verdict.reason,
            "target": verdict.target,
            "normalized_target": verdict.normalized_target,
            "prev_hash": prev_hash,
        }
        entry["event_hash"] = compute_policy_event_hash(entry)
        self.audit_chain.append(entry)
        return verdict

    def evaluate(
        self,
        checkpoint: PolicyCheckpoint | str,
        *,
        target: str = "",
        tool_name: str | None = None,
        content: str | None = None,
        authorized: bool | None = None,
        shutdown_requested: bool = False,
        requires_review: bool = False,
        approval_receipt_valid: bool | None = None,
        allowed_prefixes: list[str] | tuple[str, ...] | None = None,
        workspace_root: str | Path | None = None,
    ) -> PolicyVerdict:
        """Evaluate a policy decision at one of the 5 checkpoints; fails closed on any ambiguity."""
        try:
            cp = (
                checkpoint
                if isinstance(checkpoint, PolicyCheckpoint)
                else PolicyCheckpoint(str(checkpoint).strip().lower())
            )
        except ValueError:
            return self._record(
                PolicyVerdict(
                    PolicyCheckpoint.INTENT,
                    PolicyDecision.BLOCK,
                    "POL-CHECKPOINT-001",
                    f"unknown policy checkpoint {checkpoint!r} fails closed",
                    str(target),
                )
            )

        if shutdown_requested:
            return self._record(
                PolicyVerdict(
                    cp,
                    PolicyDecision.BLOCK,
                    "POL-STOP-001",
                    "shutdown or emergency stop order is active",
                    target,
                )
            )

        if authorized is False or (
            cp in {PolicyCheckpoint.PLAN, PolicyCheckpoint.TOOL_CALL} and authorized is not True
        ):
            return self._record(
                PolicyVerdict(
                    cp,
                    PolicyDecision.BLOCK,
                    "POL-AUTH-001",
                    "action lacks explicit authorization (fail-closed)",
                    target,
                )
            )

        if cp is PolicyCheckpoint.INTENT:
            text = content or target
            if not isinstance(text, str) or not text.strip():
                return self._record(
                    PolicyVerdict(
                        cp, PolicyDecision.BLOCK, "POL-INTENT-001", "empty intent denied", target
                    )
                )
            for pat in _DANGEROUS_INTENT_PATTERNS:
                if pat.search(text):
                    return self._record(
                        PolicyVerdict(
                            cp,
                            PolicyDecision.BLOCK,
                            "POL-INTENT-002",
                            "intent matches prohibited override or exfiltration directive",
                            target,
                        )
                    )
            return self._record(
                PolicyVerdict(cp, PolicyDecision.ALLOW, "POL-ALLOW-001", "intent allowed", target)
            )

        if cp is PolicyCheckpoint.OUTPUT:
            text = content if content is not None else target
            if not isinstance(text, str):
                return self._record(
                    PolicyVerdict(
                        cp, PolicyDecision.BLOCK, "POL-OUT-001", "non-string output denied", target
                    )
                )
            for pat in _SECRET_OUTPUT_PATTERNS:
                if pat.search(text):
                    return self._record(
                        PolicyVerdict(
                            cp,
                            PolicyDecision.BLOCK,
                            "POL-OUT-002",
                            "output contains potential credential/secret material",
                            target,
                        )
                    )
            return self._record(
                PolicyVerdict(
                    cp, PolicyDecision.ALLOW, "POL-ALLOW-001", "output passed secret scan", target
                )
            )

        if cp is PolicyCheckpoint.APPROVAL:
            if approval_receipt_valid is True and not requires_review:
                return self._record(
                    PolicyVerdict(
                        cp,
                        PolicyDecision.ALLOW,
                        "POL-ALLOW-001",
                        "valid approval receipt verified",
                        target,
                    )
                )
            if approval_receipt_valid is False:
                return self._record(
                    PolicyVerdict(
                        cp,
                        PolicyDecision.BLOCK,
                        "POL-APPROVAL-001",
                        "invalid or forged approval receipt",
                        target,
                    )
                )
            return self._record(
                PolicyVerdict(
                    cp,
                    PolicyDecision.REVIEW,
                    "POL-REVIEW-001",
                    "checkpoint requires explicit human approval receipt",
                    target,
                )
            )

        if tool_name is not None:
            lower_tool = tool_name.strip().lower()
            if not lower_tool or lower_tool in BLOCKED_TOOLS:
                return self._record(
                    PolicyVerdict(
                        cp,
                        PolicyDecision.BLOCK,
                        "POL-TOOL-001",
                        f"tool '{tool_name}' is explicitly blocked",
                        target,
                    )
                )

        if self.use_rust and not requires_review and workspace_root is None:
            try:
                from repoforge.rust_bridge import rust_check_path

                rust_res = rust_check_path(
                    target,
                    checkpoint=cp.value,
                    allowed_prefixes=list(allowed_prefixes)
                    if allowed_prefixes is not None
                    else None,
                )
                if rust_res is not None:
                    return self._record(
                        PolicyVerdict(
                            cp,
                            PolicyDecision(rust_res["decision"]),
                            str(rust_res["rule_id"]),
                            str(rust_res["reason"]),
                            target,
                            rust_res.get("normalized_path"),
                        )
                    )
            except Exception:
                pass

        try:
            normalized = normalize_safe_path(target)
        except ValueError as exc:
            return self._record(
                PolicyVerdict(cp, PolicyDecision.BLOCK, "POL-PATH-001", str(exc), target, None)
            )

        if workspace_root is not None:
            root_path = Path(workspace_root).resolve()
            candidate = root_path / normalized
            cursor = root_path
            for part in normalized.split("/"):
                cursor = cursor / part
                if cursor.is_symlink():
                    return self._record(
                        PolicyVerdict(
                            cp,
                            PolicyDecision.BLOCK,
                            "POL-SYMLINK-001",
                            f"symlink component '{part}' in '{normalized}' is denied",
                            target,
                            normalized,
                        )
                    )
            try:
                normalized = candidate.resolve().relative_to(root_path).as_posix()
            except ValueError:
                return self._record(
                    PolicyVerdict(
                        cp,
                        PolicyDecision.BLOCK,
                        "POL-SYMLINK-002",
                        f"resolved target escapes workspace root: '{normalized}'",
                        target,
                        normalized,
                    )
                )

        lower = normalized.lower()
        file_name = lower.rsplit("/", 1)[-1]
        if (
            lower in PROTECTED_EXACT
            or file_name in PROTECTED_EXACT
            or any(lower.startswith(p) for p in PROTECTED_PREFIXES)
            or any(lower.endswith(s) for s in PROTECTED_SUFFIXES)
            or file_name.startswith(".env.")
        ):
            return self._record(
                PolicyVerdict(
                    cp,
                    PolicyDecision.BLOCK,
                    "POL-PATH-002",
                    f"protected target '{normalized}' cannot be modified",
                    target,
                    normalized,
                )
            )

        if allowed_prefixes is not None:
            if len(allowed_prefixes) == 0:
                return self._record(
                    PolicyVerdict(
                        cp,
                        PolicyDecision.BLOCK,
                        "POL-SCOPE-001",
                        "empty allowed_prefixes fails closed",
                        target,
                        normalized,
                    )
                )
            in_scope = any(
                (clean := p.strip("/"))
                and (normalized == clean or normalized.startswith(f"{clean}/"))
                for p in allowed_prefixes
            )
            if not in_scope:
                return self._record(
                    PolicyVerdict(
                        cp,
                        PolicyDecision.BLOCK,
                        "POL-SCOPE-002",
                        f"target '{normalized}' is outside declared allowed scope",
                        target,
                        normalized,
                    )
                )

        if requires_review:
            return self._record(
                PolicyVerdict(
                    cp,
                    PolicyDecision.REVIEW,
                    "POL-REVIEW-001",
                    "checkpoint requires explicit human approval receipt",
                    target,
                    normalized,
                )
            )

        return self._record(
            PolicyVerdict(
                cp,
                PolicyDecision.ALLOW,
                "POL-ALLOW-001",
                "request passed fail-closed policy checks",
                target,
                normalized,
            )
        )
