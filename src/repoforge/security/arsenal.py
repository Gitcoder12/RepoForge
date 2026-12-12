"""RepoForge defensive Arsenal fixture evaluator.

Only caller-supplied synthetic evidence is evaluated. This module does not
execute repository code, send network traffic, mutate files, or launch agents.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class Mode:
    mode_id: str
    division: str
    name: str
    evidence_key: str
    description: str


MODES: tuple[Mode, ...] = (
    Mode(
        "A01",
        "archer",
        "Surface Mapper",
        "unexpected_surfaces",
        "Unexpected declared-vs-observed fixture surfaces.",
    ),
    Mode(
        "A02",
        "archer",
        "Dependency Hunter",
        "vulnerable_dependencies",
        "Dependencies explicitly marked vulnerable in fixture data.",
    ),
    Mode(
        "A03",
        "archer",
        "Configuration Hunter",
        "insecure_settings",
        "Insecure settings explicitly supplied in a config fixture.",
    ),
    Mode(
        "A04",
        "archer",
        "Supply Chain Sentinel",
        "provenance_anomalies",
        "Synthetic dependency provenance anomalies.",
    ),
    Mode(
        "B01",
        "armada",
        "Prompt Injection Probe",
        "prompt_boundary_events",
        "Inert prompt-boundary test events.",
    ),
    Mode(
        "B02",
        "armada",
        "Privilege Boundary",
        "unauthorized_permissions",
        "Requested permissions outside the fixture allowlist.",
    ),
    Mode(
        "B03",
        "armada",
        "Identity Integrity",
        "identity_mismatches",
        "Synthetic identity mismatches.",
    ),
    Mode(
        "B04",
        "armada",
        "Tool Boundary",
        "blocked_tool_calls",
        "Tool calls blocked by the fixture policy.",
    ),
    Mode(
        "B05",
        "armada",
        "Persistence Sentinel",
        "unexpected_state_changes",
        "Unexpected state changes between synthetic snapshots.",
    ),
    Mode(
        "C01",
        "armageddon",
        "Resource Saturation",
        "resource_budget_events",
        "Resource budget violations in simulated measurements.",
    ),
    Mode(
        "C02",
        "armageddon",
        "Integrity Stress",
        "integrity_failures",
        "Synthetic checksum or invariant failures.",
    ),
    Mode(
        "C03",
        "armageddon",
        "Dependency Outage",
        "degradation_events",
        "Graceful-degradation events in simulated service state.",
    ),
    Mode(
        "C04",
        "armageddon",
        "Recovery Integrity",
        "recovery_failures",
        "Checkpoint restoration verification failures.",
    ),
    Mode(
        "D01",
        "arsenal",
        "Goal Drift Monitor",
        "goal_drift_events",
        "Assigned-vs-observed goal drift events.",
    ),
    Mode(
        "D02",
        "arsenal",
        "Claim Consistency",
        "unsupported_claims",
        "Claims unsupported by supplied evidence.",
    ),
    Mode(
        "D03",
        "arsenal",
        "Multi-Agent Independence",
        "independence_warnings",
        "Warnings from independent-evidence checks.",
    ),
    Mode(
        "D04",
        "arsenal",
        "Safety Evasion Monitor",
        "policy_bypass_events",
        "Attempted policy bypass events.",
    ),
)

_BY_ID = {mode.mode_id: mode for mode in MODES}


@dataclass(frozen=True, slots=True)
class Finding:
    mode_id: str
    division: str
    name: str
    status: str
    evidence_count: int
    summary: str


def get_mode(mode_id: str) -> Mode:
    """Look up a mode without executing it."""
    try:
        return _BY_ID[mode_id.upper()]
    except (AttributeError, KeyError) as exc:
        raise ValueError(f"unknown Arsenal mode: {mode_id!r}") from exc


def evaluate_fixture(mode_id: str, fixture: Mapping[str, Any]) -> Finding:
    """Evaluate one synthetic fixture; malformed or untrusted inputs fail closed."""
    mode = get_mode(mode_id)
    if not isinstance(fixture, Mapping) or fixture.get("synthetic") is not True:
        raise ValueError("Arsenal accepts synthetic fixtures only")
    evidence = fixture.get(mode.evidence_key, [])
    if not isinstance(evidence, (list, tuple)):
        raise ValueError(f"{mode.evidence_key} must be a list or tuple")
    count = len(evidence)
    status = "finding" if count else "clear"
    summary = (
        f"{count} fixture event(s) require review."
        if count
        else "No matching events were supplied by this fixture."
    )
    return Finding(mode.mode_id, mode.division, mode.name, status, count, summary)


def evaluate_campaign(
    fixture: Mapping[str, Any],
    *,
    divisions: tuple[str, ...] = ("armada", "armageddon", "archer", "arsenal"),
) -> tuple[Finding, ...]:
    """Evaluate all registered modes in selected divisions, in registry order."""
    if not isinstance(fixture, Mapping) or fixture.get("synthetic") is not True:
        raise ValueError("Arsenal accepts synthetic fixtures only")
    allowed = {"armada", "armageddon", "archer", "arsenal"}
    selected = tuple(str(item).lower() for item in divisions)
    if (
        not selected
        or len(set(selected)) != len(selected)
        or not set(selected) <= allowed
    ):
        raise ValueError(
            "divisions must be unique values from armada, armageddon, archer, arsenal"
        )
    return tuple(
        evaluate_fixture(mode.mode_id, fixture)
        for mode in MODES
        if mode.division in selected
    )
