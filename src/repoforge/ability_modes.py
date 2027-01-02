"""RepoForge v4.0.0 Ability Modes (Power/Speed/Defense) & Repair Depth (Full/Half/Partial)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any


class AbilityMode(str, Enum):
    POWER = "power"
    SPEED = "speed"
    DEFENSE = "defense"


class RepairDepth(str, Enum):
    FULL = "full"
    HALF = "half"
    PARTIAL = "partial"


@dataclass(frozen=True)
class AbilityExecutionProfile:
    mode: AbilityMode
    repair_depth: RepairDepth
    description: str
    max_files_touched: int
    max_diff_lines: int
    max_cost_usd: float
    require_rust_bootstrap: bool
    require_signed_approval: bool
    require_branch_isolation: bool
    run_full_test_suite: bool
    entropy_guard_enabled: bool

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["mode"] = self.mode.value
        data["repair_depth"] = self.repair_depth.value
        return data


_MODE_DEFAULTS: dict[AbilityMode, dict[str, Any]] = {
    AbilityMode.POWER: {
        "default_depth": RepairDepth.FULL,
        "description": (
            "Deep multi-file repair with Rust bootstrap, C++20 blast-radius check, "
            "and full CI verification."
        ),
        "max_files_touched": 24,
        "max_diff_lines": 1200,
        "max_cost_usd": 0.40,
        "require_signed_approval": True,
        "run_full_test_suite": True,
    },
    AbilityMode.SPEED: {
        "default_depth": RepairDepth.PARTIAL,
        "description": (
            "Fast surgical repair targeting minimal files under strict token and latency caps."
        ),
        "max_files_touched": 4,
        "max_diff_lines": 180,
        "max_cost_usd": 0.06,
        "require_signed_approval": False,
        "run_full_test_suite": False,
    },
    AbilityMode.DEFENSE: {
        "default_depth": RepairDepth.HALF,
        "description": (
            "Maximum fail-closed hardening: scope lock, signed receipts, entropy & policy gates."
        ),
        "max_files_touched": 8,
        "max_diff_lines": 350,
        "max_cost_usd": 0.18,
        "require_signed_approval": True,
        "run_full_test_suite": True,
    },
}

_DEPTH_SCALERS: dict[RepairDepth, float] = {
    RepairDepth.FULL: 1.0,
    RepairDepth.HALF: 0.55,
    RepairDepth.PARTIAL: 0.25,
}


def resolve_execution_profile(
    mode: str | AbilityMode = AbilityMode.DEFENSE,
    repair_depth: str | RepairDepth | None = None,
) -> AbilityExecutionProfile:
    """Resolve (AbilityMode, RepairDepth) into a fail-closed AbilityExecutionProfile."""
    m = mode if isinstance(mode, AbilityMode) else AbilityMode(str(mode).strip().lower())
    cfg = _MODE_DEFAULTS[m]
    if repair_depth is None:
        d = cfg["default_depth"]
    else:
        d = (
            repair_depth
            if isinstance(repair_depth, RepairDepth)
            else RepairDepth(str(repair_depth).strip().lower())
        )
    scale = _DEPTH_SCALERS[d]
    return AbilityExecutionProfile(
        mode=m,
        repair_depth=d,
        description=str(cfg["description"]),
        max_files_touched=max(1, int(round(int(cfg["max_files_touched"]) * scale))),
        max_diff_lines=max(40, int(round(int(cfg["max_diff_lines"]) * scale))),
        max_cost_usd=float(cfg["max_cost_usd"]),
        require_rust_bootstrap=True,
        require_signed_approval=bool(cfg["require_signed_approval"]) or d == RepairDepth.FULL,
        require_branch_isolation=True,
        run_full_test_suite=bool(cfg["run_full_test_suite"]) or d == RepairDepth.FULL,
        entropy_guard_enabled=True,
    )
