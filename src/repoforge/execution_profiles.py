"""Bounded execution speed, evolution depth, and stop-point planning."""

import dataclasses  # noqa: I001


STAGES = ("inspect", "plan", "patch", "validate", "iterate", "release_ready")
EVOLUTION_LEVELS = ("E0", "E1", "E2", "E3", "E4")
EVOLUTION_SCOPES = {
    "E0": {
        "name": "Discover",
        "scope": ["repository inventory", "baseline and risk discovery"],
        "change_policy": "no_changes",
    },
    "E1": {
        "name": "Stabilize",
        "scope": ["bug fixes", "broken tests", "reliability and safety gaps"],
        "change_policy": "small_bounded_changes",
    },
    "E2": {
        "name": "Improve",
        "scope": ["security", "maintainability", "documentation", "test coverage"],
        "change_policy": "targeted_improvements",
    },
    "E3": {
        "name": "Optimize",
        "scope": ["measured performance", "architecture bottlenecks", "dependency efficiency"],
        "change_policy": "measured_optimization",
    },
    "E4": {
        "name": "Evolve",
        "scope": ["major architecture proposals", "new capabilities", "migration plans"],
        "change_policy": "proposal_first_human_approval",
    },
}


@dataclasses.dataclass(frozen=True)
class ExecutionProfile:
    name: str
    description: str
    max_minutes: int
    max_iterations: int
    stages: tuple[str, ...]
    default_stop_after: str


PROFILES = {
    "turbo": ExecutionProfile(
        "turbo",
        "Shortest bounded pass for simple, low-risk tasks.",
        1,
        0,
        ("inspect", "plan", "patch", "validate"),
        "validate",
    ),
    "quick": ExecutionProfile(
        "quick",
        "Fast, focused repository pass.",
        3,
        0,
        ("inspect", "plan", "patch", "validate"),
        "validate",
    ),
    "standard": ExecutionProfile(
        "standard",
        "Balanced improvement with one bounded iteration.",
        15,
        1,
        ("inspect", "plan", "patch", "validate", "iterate"),
        "validate",
    ),
    "deep": ExecutionProfile(
        "deep",
        "Thorough, multi-stage repository evolution.",
        45,
        3,
        STAGES,
        "release_ready",
    ),
}


class ExecutionProfilePlanner:
    """Resolve an inspectable execution contract; never grants mutation permission."""

    @staticmethod
    def _resolve_adaptive(*, complexity: int, urgency: str, is_final: bool) -> str:
        if is_final or complexity >= 4:
            return "deep"
        if urgency == "realtime" or complexity <= 2:
            return "turbo"
        return "quick"

    def resolve(
        self,
        *,
        profile: str = "adaptive",
        stop_after: str | None = None,
        evolution: str = "E2",
        max_minutes: int | None = None,
        max_iterations: int | None = None,
        complexity: int = 3,
        urgency: str = "batch",
        is_final: bool = False,
    ) -> dict[str, object]:
        valid_profiles = {*PROFILES, "adaptive"}
        if not isinstance(profile, str) or profile not in valid_profiles:
            names = ", ".join((*PROFILES, "adaptive"))
            raise ValueError(f"profile must be one of: {names}")
        if evolution not in EVOLUTION_LEVELS:
            raise ValueError(f"evolution must be one of: {', '.join(EVOLUTION_LEVELS)}")
        if (
            isinstance(complexity, bool)
            or not isinstance(complexity, int)
            or not 1 <= complexity <= 5
        ):
            raise ValueError("complexity must be an integer from 1 to 5")
        if not isinstance(urgency, str) or urgency not in {
            "realtime",
            "batch",
            "background",
        }:
            raise ValueError("urgency must be realtime, batch, or background")
        if not isinstance(is_final, bool):
            raise ValueError("is_final must be boolean")

        resolved_profile = (
            self._resolve_adaptive(
                complexity=complexity,
                urgency=urgency,
                is_final=is_final,
            )
            if profile == "adaptive"
            else profile
        )
        if resolved_profile == "turbo" and (complexity > 2 or is_final):
            raise ValueError(
                "turbo is restricted to non-final tasks with complexity 1 or 2; use adaptive"
            )

        selected = PROFILES[resolved_profile]
        stop = stop_after or selected.default_stop_after
        if stop not in selected.stages:
            stages_text = ", ".join(selected.stages)
            raise ValueError(f"stop_after must be one of this profile's stages: {stages_text}")
        if max_minutes is not None and (
            isinstance(max_minutes, bool)
            or not isinstance(max_minutes, int)
            or max_minutes < 1
        ):
            raise ValueError("max_minutes must be a positive integer")
        if max_iterations is not None and (
            isinstance(max_iterations, bool)
            or not isinstance(max_iterations, int)
            or max_iterations < 0
        ):
            raise ValueError("max_iterations must be a non-negative integer")

        minute_budget = (
            min(max_minutes, selected.max_minutes)
            if max_minutes is not None
            else selected.max_minutes
        )
        iteration_budget = (
            min(max_iterations, selected.max_iterations)
            if max_iterations is not None
            else selected.max_iterations
        )
        stages = list(selected.stages[: selected.stages.index(stop) + 1])
        if "iterate" not in stages:
            iteration_budget = 0

        return {
            "engine": "RepoForge Execution Profiles",
            "requested_profile": profile,
            "resolved_profile": resolved_profile,
            "profile": dataclasses.asdict(selected),
            "speed_mode": profile,
            "evolution_level": evolution,
            "evolution_scope": dict(EVOLUTION_SCOPES[evolution]),
            "task": {
                "complexity": complexity,
                "urgency": urgency,
                "is_final": is_final,
            },
            "stop_after": stop,
            "stages": stages,
            "budgets": {
                "max_minutes": minute_budget,
                "max_iterations": iteration_budget,
            },
            "controls": {
                "user_selected_or_deterministically_resolved": True,
                "stop_point_enforced_by_plan": True,
                "target_code_execution": "not_authorized_by_profile",
                "changes_require_existing_approval_policy": True,
                "overwrite_delete_permission": False,
            },
            "notes": [
                (
                    "Adaptive selects the shortest profile permitted by declared task "
                    "complexity and final-review status."
                ),
                "Turbo is limited to non-final tasks with complexity 1 or 2.",
                "Speed mode controls workflow budget, not model quality or correctness.",
                (
                    "The profile does not override repository policy, sandbox requirements, "
                    "or approval gates."
                ),
                "User budgets may reduce, never expand, profile limits.",
            ],
        }

    @staticmethod
    def should_stop(plan: dict[str, object], completed_stage: str) -> bool:
        stages = plan.get("stages", [])
        stop_after = plan.get("stop_after")
        if completed_stage not in stages:
            raise ValueError(f"stage is not part of this plan: {completed_stage}")
        return stages.index(completed_stage) >= stages.index(stop_after)

    @staticmethod
    def remaining_stages(plan: dict[str, object], completed_stage: str) -> list[str]:
        stages = plan.get("stages", [])
        if completed_stage not in stages:
            raise ValueError(f"stage is not part of this plan: {completed_stage}")
        return stages[stages.index(completed_stage) + 1 :]
