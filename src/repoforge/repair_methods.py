"""Multi-method repair planning for RepoForge.

This module produces explainable, non-mutating repair plans. It does not execute
model output, edit files, install packages, or run repository-controlled code.
Execution remains behind Forge's existing approval and validation boundaries.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import PurePosixPath, PureWindowsPath
from typing import Iterable


class RepairMode(str, Enum):
    INDEPENDENT = "independent"
    SEQUENTIAL = "sequential"
    HYBRID = "hybrid"


@dataclass(frozen=True, slots=True)
class Defect:
    """A normalized issue supplied by scanners, validators, or a human."""

    id: str
    category: str
    summary: str
    paths: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not all(isinstance(value, str) for value in (self.id, self.category, self.summary)):
            raise ValueError("defect id, category, and summary must be strings")
        if not self.id.strip() or not self.category.strip() or not self.summary.strip():
            raise ValueError("defect id, category, and summary must be non-empty")
        object.__setattr__(self, "category", self.category.strip().casefold())
        if not isinstance(self.paths, tuple):
            raise ValueError("defect paths must be an immutable tuple")
        normalized_paths: list[str] = []
        for path in self.paths:
            if not isinstance(path, str):
                raise ValueError("defect path must be a string")
            if not path or path != path.strip() or "\x00" in path:
                raise ValueError(f"defect path must be repository-relative: {path!r}")
            normalized = path.replace("\\", "/")
            windows = PureWindowsPath(path)
            parts = normalized.split("/")
            if (
                normalized.startswith("/")
                or windows.is_absolute()
                or windows.drive
                or any(part in {"", ".", ".."} for part in parts)
                or any(
                    ":" in part or part.endswith((".", " ")) or PureWindowsPath(part).is_reserved()
                    for part in parts
                )
            ):
                raise ValueError(f"defect path must be repository-relative: {path!r}")
            normalized_paths.append(PurePosixPath(normalized).as_posix())
        if len({path.casefold() for path in normalized_paths}) != len(normalized_paths):
            raise ValueError(f"defect {self.id!r} contains duplicate paths")
        object.__setattr__(self, "paths", tuple(normalized_paths))


@dataclass(frozen=True, slots=True)
class RepairMethod:
    """A registered strategy descriptor; implementations may be added later."""

    id: str
    title: str
    categories: frozenset[str]
    risk: str
    description: str
    verification: tuple[str, ...]
    priority: int = 50
    requires_approval: bool = True
    enabled: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not isinstance(self.title, str):
            raise ValueError("repair method id and title must be strings")
        if not self.id.strip() or not self.title.strip():
            raise ValueError("repair methods require a non-empty id and title")
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("repair method description must be non-empty text")
        if not isinstance(self.categories, frozenset) or not self.categories:
            raise ValueError("repair method categories must be a non-empty frozenset")
        if any(
            not isinstance(category, str) or not category.strip() for category in self.categories
        ):
            raise ValueError("repair method categories must contain non-empty strings")
        normalized_categories = frozenset(
            category.strip().casefold() for category in self.categories
        )
        object.__setattr__(self, "categories", normalized_categories)
        if not isinstance(self.risk, str) or self.risk.casefold() not in {"low", "medium", "high"}:
            raise ValueError(f"unsupported risk level: {self.risk!r}")
        object.__setattr__(self, "risk", self.risk.casefold())
        if (
            not isinstance(self.verification, tuple)
            or not self.verification
            or any(not isinstance(step, str) or not step.strip() for step in self.verification)
        ):
            raise ValueError("repair methods require non-empty verification steps in a tuple")
        if (
            isinstance(self.priority, bool)
            or not isinstance(self.priority, int)
            or not 0 <= self.priority <= 100
        ):
            raise ValueError("priority must be an integer between 0 and 100")
        if not isinstance(self.requires_approval, bool) or not isinstance(self.enabled, bool):
            raise ValueError("repair method approval and enabled flags must be boolean")


@dataclass(frozen=True, slots=True)
class RepairCandidate:
    method_id: str
    defect_ids: tuple[str, ...]
    title: str
    risk: str
    rationale: str
    verification: tuple[str, ...]
    affected_paths: tuple[str, ...]
    requires_approval: bool


@dataclass(frozen=True, slots=True)
class RepairPlan:
    mode: RepairMode
    candidates: tuple[RepairCandidate, ...]
    unresolved_defects: tuple[str, ...]
    blocked_methods: tuple[str, ...]
    rationale: tuple[str, ...]

    @property
    def ready(self) -> bool:
        return bool(self.candidates) and not self.unresolved_defects and not self.blocked_methods

    def to_dict(self) -> dict:
        return {
            "mode": self.mode.value,
            "ready": self.ready,
            "candidates": [asdict(candidate) for candidate in self.candidates],
            "unresolved_defects": list(self.unresolved_defects),
            "blocked_methods": list(self.blocked_methods),
            "rationale": list(self.rationale),
            "execution": "planning_only_no_repository_mutations",
        }


DEFAULT_METHODS = (
    RepairMethod(
        "precision",
        "Precision Repair",
        frozenset({"bug", "logic_error", "small_fix"}),
        "low",
        "Propose the smallest localized correction.",
        (
            "Add or update a focused regression test.",
            "Run the affected test subset.",
            "Run the full relevant suite.",
        ),
        priority=90,
    ),
    RepairMethod(
        "dependency",
        "Dependency Repair",
        frozenset({"dependency", "package_conflict", "missing_package", "version_conflict"}),
        "medium",
        "Resolve manifest and lockfile inconsistencies without blind upgrades.",
        (
            "Resolve the dependency graph.",
            "Install in a clean environment.",
            "Run package and integration tests.",
        ),
        priority=85,
    ),
    RepairMethod(
        "test_guided",
        "Test-Guided Repair",
        frozenset({"regression", "flaky_test", "unknown_failure", "test_failure"}),
        "medium",
        "Reproduce the failure, establish a regression test, then propose a repair.",
        (
            "Reproduce the failure before editing.",
            "Verify the regression test fails before the fix.",
            "Verify it passes after the fix and run the broader suite.",
        ),
        priority=95,
    ),
    RepairMethod(
        "security",
        "Security Repair",
        frozenset(
            {"security", "injection", "secret_exposure", "unsafe_execution", "vulnerability"}
        ),
        "high",
        "Prioritize threat containment and a security-specific remediation.",
        (
            "Add a negative security test.",
            "Run relevant static/security analysis.",
            "Review permissions and unintended behavior changes.",
        ),
        priority=100,
    ),
    RepairMethod(
        "structural",
        "Structural Repair",
        frozenset({"architecture", "circular_dependency", "module_boundary", "maintainability"}),
        "high",
        "Restructure module boundaries while preserving public behavior.",
        (
            "Capture public API behavior.",
            "Run import and architecture checks.",
            "Run full regression tests.",
        ),
        priority=60,
    ),
    RepairMethod(
        "reconstruction",
        "Reconstruction",
        frozenset({"unrecoverable_component", "obsolete_component", "broken_subsystem"}),
        "high",
        "Plan a controlled replacement when localized repair is not credible.",
        (
            "Document compatibility requirements.",
            "Build replacement behind a reversible boundary.",
            "Run parity, migration, and rollback tests.",
        ),
        priority=20,
    ),
)


class RepairRegistry:
    """Deterministic registry for pluggable repair-method descriptors."""

    def __init__(self, methods: Iterable[RepairMethod] = DEFAULT_METHODS) -> None:
        self._methods: dict[str, RepairMethod] = {}
        for method in methods:
            self.register(method)

    def register(self, method: RepairMethod, *, replace: bool = False) -> None:
        if not isinstance(method, RepairMethod):
            raise TypeError("method must be a RepairMethod")
        if method.id in self._methods and not replace:
            raise ValueError(f"repair method already registered: {method.id}")
        self._methods[method.id] = method

    def get(self, method_id: str) -> RepairMethod | None:
        return self._methods.get(method_id)

    def all(self) -> tuple[RepairMethod, ...]:
        return tuple(sorted(self._methods.values(), key=lambda item: (-item.priority, item.id)))

    def for_category(self, category: str) -> tuple[RepairMethod, ...]:
        if not isinstance(category, str):
            return ()
        normalized = category.strip().casefold()
        return tuple(
            method for method in self.all() if method.enabled and normalized in method.categories
        )


class RepairPlanner:
    """Select explainable strategies and compose them without executing them."""

    def __init__(self, registry: RepairRegistry | None = None) -> None:
        if registry is not None and not isinstance(registry, RepairRegistry):
            raise TypeError("registry must be a RepairRegistry")
        self.registry = registry if registry is not None else RepairRegistry()

    @staticmethod
    def _mode(
        candidates: tuple[RepairCandidate, ...],
        *,
        compare_alternatives: bool,
        allow_hybrid: bool,
    ) -> tuple[RepairMode, str]:
        if len(candidates) < 2:
            return RepairMode.SEQUENTIAL, "A single strategy requires no composition."
        if compare_alternatives:
            return (
                RepairMode.INDEPENDENT,
                "Candidates are alternatives and must be evaluated separately.",
            )
        candidate_scopes = [
            tuple(tuple(path.casefold().split("/")) for path in candidate.affected_paths)
            for candidate in candidates
        ]
        all_scoped = all(candidate_scopes)

        def overlaps(left: tuple[str, ...], right: tuple[str, ...]) -> bool:
            shared = min(len(left), len(right))
            return left[:shared] == right[:shared]

        disjoint = all_scoped and all(
            not overlaps(left_path, right_path)
            for left_index, left_scope in enumerate(candidate_scopes)
            for right_scope in candidate_scopes[left_index + 1 :]
            for left_path in left_scope
            for right_path in right_scope
        )
        if allow_hybrid and disjoint:
            return (
                RepairMode.HYBRID,
                "Explicitly disjoint file scopes permit isolated parallel work "
                "followed by integration.",
            )
        return (
            RepairMode.SEQUENTIAL,
            "Scopes overlap or are unknown; serialize methods to avoid write conflicts.",
        )

    def plan(
        self,
        defects: Iterable[Defect],
        *,
        compare_alternatives: bool = False,
        allow_hybrid: bool = True,
        allow_high_risk: bool = False,
    ) -> RepairPlan:
        controls = (compare_alternatives, allow_hybrid, allow_high_risk)
        if any(not isinstance(value, bool) for value in controls):
            raise TypeError("planner controls must be boolean")
        items = tuple(defects)
        if not items:
            raise ValueError("at least one defect is required")
        if any(not isinstance(item, Defect) for item in items):
            raise TypeError("all planner inputs must be Defect instances")
        ids = [item.id for item in items]
        if len(ids) != len(set(ids)):
            raise ValueError("defect ids must be unique")

        grouped: dict[str, list[Defect]] = {}
        blocked: set[str] = set()
        unresolved: list[str] = []
        rationale: list[str] = []

        for defect in items:
            methods = self.registry.for_category(defect.category.casefold())
            if not methods:
                unresolved.append(defect.id)
                rationale.append(
                    f"{defect.id}: no registered method supports category {defect.category!r}."
                )
                continue
            eligible = [method for method in methods if allow_high_risk or method.risk != "high"]
            blocked.update(method.id for method in methods if method not in eligible)
            if not eligible:
                unresolved.append(defect.id)
                rationale.append(
                    f"{defect.id}: matching methods require explicit high-risk authorization."
                )
                continue
            selected = eligible if compare_alternatives else eligible[:1]
            for method in selected:
                grouped.setdefault(method.id, []).append(defect)
                rationale.append(f"{defect.id}: selected {method.id} ({method.risk} risk).")

        candidates = tuple(
            RepairCandidate(
                method_id=method.id,
                defect_ids=tuple(defect.id for defect in grouped[method.id]),
                title=method.title,
                risk=method.risk,
                rationale=method.description,
                verification=method.verification,
                affected_paths=tuple(
                    sorted({path for defect in grouped[method.id] for path in defect.paths})
                ),
                requires_approval=method.requires_approval or method.risk == "high",
            )
            for method in self.registry.all()
            if method.id in grouped
        )
        mode, mode_reason = self._mode(
            candidates,
            compare_alternatives=compare_alternatives,
            allow_hybrid=allow_hybrid,
        )
        rationale.append(mode_reason)
        if blocked:
            rationale.append("High-risk methods were withheld unless allow_high_risk=True.")
        return RepairPlan(
            mode=mode,
            candidates=candidates,
            unresolved_defects=tuple(unresolved),
            blocked_methods=tuple(sorted(blocked)),
            rationale=tuple(rationale),
        )
