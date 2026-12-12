"""Dependency-free adapter for ARK campaign requests.

The adapter accepts only the public JSON contract. It does not import ARK,
perform network operations, execute repository code, or mutate files.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from repoforge.security.arsenal import Finding, MODES, evaluate_fixture

CONTRACT_VERSION = "1.0"
_ALLOWED_DIVISIONS = {"armada", "armageddon", "archer", "arsenal"}
_MODE_BY_ID = {mode.mode_id: mode for mode in MODES}


def validate_ark_request(request: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and normalize an ARK 1.0 request; reject unknown modes."""
    if not isinstance(request, Mapping):
        raise TypeError("request must be a mapping")
    if request.get("contract") != "ark-repoforge":
        raise ValueError("unsupported integration contract")
    if request.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported ARK-RepoForge contract version")
    if request.get("producer") != "ark" or request.get("consumer") != "repoforge":
        raise ValueError("invalid producer/consumer identity")
    if request.get("execution") != "plan_only":
        raise ValueError("only plan_only requests are accepted")
    if request.get("scope") != "synthetic_fixtures_only":
        raise ValueError("only synthetic fixture scope is accepted")

    request_id = request.get("request_id")
    if not isinstance(request_id, str) or not request_id.strip():
        raise ValueError("request_id must be a non-empty string")
    seed = request.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")

    divisions = request.get("divisions")
    if (
        not isinstance(divisions, list)
        or not divisions
        or any(not isinstance(item, str) for item in divisions)
        or len(set(divisions)) != len(divisions)
        or not set(divisions) <= _ALLOWED_DIVISIONS
    ):
        raise ValueError("divisions must be unique supported division names")

    modes = request.get("modes")
    if not isinstance(modes, list) or not modes:
        raise ValueError("modes must be a non-empty list")
    seen: set[str] = set()
    normalized_modes: list[dict[str, str]] = []
    for item in modes:
        if not isinstance(item, Mapping):
            raise ValueError("each mode must be an object")
        mode_id = item.get("mode_id")
        if not isinstance(mode_id, str) or mode_id not in _MODE_BY_ID:
            raise ValueError(f"unknown RepoForge mode: {mode_id!r}")
        if mode_id in seen:
            raise ValueError(f"duplicate mode: {mode_id}")
        seen.add(mode_id)
        registered = _MODE_BY_ID[mode_id]
        if item.get("division") != registered.division:
            raise ValueError(f"division mismatch for mode {mode_id}")
        if registered.division not in divisions:
            raise ValueError(f"mode {mode_id} is outside requested divisions")
        normalized_modes.append(
            {"mode_id": mode_id, "division": registered.division}
        )

    return {
        "request_id": request_id.strip(),
        "seed": seed,
        "divisions": tuple(divisions),
        "modes": tuple(normalized_modes),
    }


def evaluate_ark_request(
    request: Mapping[str, Any], fixture: Mapping[str, Any]
) -> dict[str, Any]:
    """Evaluate requested modes against one synthetic fixture and return an envelope."""
    normalized = validate_ark_request(request)
    if not isinstance(fixture, Mapping) or fixture.get("synthetic") is not True:
        raise ValueError("ARK integration accepts synthetic fixtures only")

    findings: list[Finding] = []
    for mode in normalized["modes"]:
        findings.append(evaluate_fixture(mode["mode_id"], fixture))

    return {
        "contract": "ark-repoforge",
        "contract_version": CONTRACT_VERSION,
        "request_id": normalized["request_id"],
        "producer": "repoforge",
        "consumer": "ark",
        "execution": "fixture_evaluation_only",
        "findings": [
            {
                "mode_id": finding.mode_id,
                "division": finding.division,
                "name": finding.name,
                "status": finding.status,
                "evidence_count": finding.evidence_count,
                "summary": finding.summary,
            }
            for finding in findings
        ],
    }
