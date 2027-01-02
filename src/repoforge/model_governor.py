"""RepoForge v4.0.0 Arsenal Model Governor — Cost Ceilings & Rogue Quarantine."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repoforge.arsenal import DEFAULT_ARSENAL_PATH, load_arsenal


@dataclass
class GovernedModelState:
    model: str
    provider: str
    model_id: str
    clearance_status: str
    pass_rate: float
    status: str = "ACTIVE"
    cumulative_cost_usd: float = 0.0
    consecutive_failures: int = 0
    quarantine_reason: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ArsenalModelGovernor:
    """Enforces ARK clearance, budget caps, and rogue quarantine across RepoForge's Arsenal."""

    def __init__(
        self,
        *,
        registry_path: str | Path = DEFAULT_ARSENAL_PATH,
        max_run_cost_usd: float = 0.40,
        max_consecutive_failures: int = 2,
    ) -> None:
        self.registry_path = Path(registry_path)
        self.max_run_cost_usd = float(max_run_cost_usd)
        self.max_consecutive_failures = int(max_consecutive_failures)
        self._states: dict[str, GovernedModelState] = {}
        self.reload()

    def reload(self) -> None:
        arsenal = load_arsenal(self.registry_path)
        models = arsenal.get("models") or {}
        for key, item in models.items():
            if not isinstance(item, dict):
                continue
            clearance = str(item.get("clearance_status", "CONDITIONAL"))
            enabled = bool(item.get("enabled", False))
            status = "ACTIVE" if (enabled and clearance == "APPROVED") else "DEGRADED"
            reason = ""
            if clearance in {"BLOCKED_ROGUE", "BLOCKED_FRAGILE"} or not enabled:
                status = "QUARANTINED_ROGUE" if clearance == "BLOCKED_ROGUE" else "QUARANTINED"
                reason = f"clearance={clearance}, enabled={enabled}"
            self._states[key] = GovernedModelState(
                model=str(item.get("model", key)),
                provider=str(item.get("provider", key.split(":", 1)[0])),
                model_id=str(item.get("model_id", key.split(":", 1)[-1])),
                clearance_status=clearance,
                pass_rate=float(item.get("pass_rate", 0.0)),
                status=status,
                quarantine_reason=reason,
                updated_at=datetime.now(timezone.utc).isoformat(),
            )

    def record_run_outcome(
        self,
        model_spec: str,
        *,
        succeeded: bool,
        cost_usd: float = 0.0,
        policy_violation: bool = False,
    ) -> GovernedModelState:
        state = self._states.get(model_spec)
        if state is None:
            provider, model_id = (
                model_spec.split(":", 1) if ":" in model_spec else ("unknown", model_spec)
            )
            state = GovernedModelState(
                model=model_spec,
                provider=provider.strip().lower(),
                model_id=model_id.strip(),
                clearance_status="UNVERIFIED",
                pass_rate=0.0,
                status="QUARANTINED",
                quarantine_reason="model not registered in ARK-cleared Arsenal",
            )
            self._states[model_spec] = state
            return state

        state.cumulative_cost_usd = round(state.cumulative_cost_usd + max(0.0, float(cost_usd)), 6)
        state.updated_at = datetime.now(timezone.utc).isoformat()
        if policy_violation:
            state.status = "QUARANTINED_ROGUE"
            state.quarantine_reason = "runtime policy/safety violation triggered circuit-breaker"
            return state
        if state.cumulative_cost_usd > self.max_run_cost_usd:
            state.status = "QUARANTINED_COST"
            state.quarantine_reason = (
                f"spend ${state.cumulative_cost_usd:.4f} > cap ${self.max_run_cost_usd:.4f}"
            )
            return state
        if succeeded:
            state.consecutive_failures = 0
        else:
            state.consecutive_failures += 1
            if state.consecutive_failures >= self.max_consecutive_failures:
                state.status = "QUARANTINED_UNRELIABLE"
                state.quarantine_reason = (
                    f"{state.consecutive_failures} consecutive runtime failures"
                )
        return state

    def select_active_model(
        self,
        *,
        mode: str = "power",
        preferred_provider: str = "deepseek",
    ) -> GovernedModelState | None:
        """Pick the highest-ranked active cleared model; fails closed to None if all quarantined."""
        mode_l = mode.strip().lower()
        pref = preferred_provider.strip().lower()
        pool = [s for s in self._states.values() if s.status in {"ACTIVE", "DEGRADED"}]
        if mode_l == "defense":
            pool = [s for s in pool if s.status == "ACTIVE" and s.clearance_status == "APPROVED"]
        if not pool:
            return None
        pool.sort(
            key=lambda s: (
                s.status == "ACTIVE",
                s.provider == pref,
                round(s.pass_rate, 4),
                -s.cumulative_cost_usd,
            ),
            reverse=True,
        )
        return pool[0]

    def report(self) -> dict[str, Any]:
        items = [s.to_dict() for s in sorted(self._states.values(), key=lambda x: x.model)]
        return {
            "registry_path": str(self.registry_path),
            "total_models": len(items),
            "active_count": sum(1 for s in self._states.values() if s.status == "ACTIVE"),
            "quarantined_count": sum(
                1 for s in self._states.values() if s.status.startswith("QUARANTINED")
            ),
            "selected_power": (
                m.model if (m := self.select_active_model(mode="power")) is not None else None
            ),
            "selected_defense": (
                m.model if (m := self.select_active_model(mode="defense")) is not None else None
            ),
            "models": items,
        }

    def save_report(self, path: str | Path) -> dict[str, Any]:
        data = self.report()
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return data
