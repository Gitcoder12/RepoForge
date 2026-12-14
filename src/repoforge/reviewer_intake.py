"""Structured human-review intake for RepoForge repair campaigns.

Reviewer input is advisory evidence. It never authorizes repository writes, merges,
or bypasses the repair-branch and approval-path policies.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4


class ReviewStatus(str, Enum):
    OPEN = "open"
    CLARIFICATION_NEEDED = "clarification_needed"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    RESOLVED = "resolved"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ReviewerResponse:
    reviewer: str
    response: str
    created_at: str
    requested_changes: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()


@dataclass
class ReviewerRequest:
    title: str
    requested_by: str
    goal: str
    expected_outcome: str
    acceptance_criteria: tuple[str, ...]
    context: str = ""
    constraints: tuple[str, ...] = ()
    environment: str = ""
    reproduction_steps: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()
    risk_level: RiskLevel = RiskLevel.UNKNOWN
    repository: str | None = None
    issue_or_pr: str | None = None
    status: ReviewStatus = ReviewStatus.OPEN
    request_id: str = field(default_factory=lambda: uuid4().hex)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    responses: list[ReviewerResponse] = field(default_factory=list)

    def __post_init__(self) -> None:
        for name in ("title", "requested_by", "goal", "expected_outcome"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty text")
        if not self.acceptance_criteria or not all(
            isinstance(item, str) and item.strip() for item in self.acceptance_criteria
        ):
            raise ValueError("at least one non-empty acceptance criterion is required")
        for name in ("constraints", "reproduction_steps", "evidence_refs"):
            values = getattr(self, name)
            if not isinstance(values, tuple) or any(
                not isinstance(item, str) or not item.strip() for item in values
            ):
                raise ValueError(f"{name} must be a tuple of non-empty strings")
        if not isinstance(self.risk_level, RiskLevel):
            self.risk_level = RiskLevel(self.risk_level)
        if not isinstance(self.status, ReviewStatus):
            self.status = ReviewStatus(self.status)

    @property
    def actionable(self) -> bool:
        """Whether enough human input exists to start solution design."""
        return bool(
            self.goal.strip()
            and self.expected_outcome.strip()
            and self.acceptance_criteria
            and self.status not in {ReviewStatus.DECLINED, ReviewStatus.RESOLVED}
        )

    def request_clarification(self, reviewer: str, questions: tuple[str, ...]) -> None:
        self._validate_reviewer(reviewer)
        if not questions or any(not q.strip() for q in questions):
            raise ValueError("clarification requires at least one specific question")
        self.responses.append(
            ReviewerResponse(
                reviewer=reviewer.strip(),
                response="Clarification requested",
                created_at=datetime.now(timezone.utc).isoformat(),
                requested_changes=questions,
            )
        )
        self.status = ReviewStatus.CLARIFICATION_NEEDED

    def record_response(
        self,
        reviewer: str,
        response: str,
        *,
        requested_changes: tuple[str, ...] = (),
        evidence_refs: tuple[str, ...] = (),
    ) -> None:
        self._validate_reviewer(reviewer)
        if not isinstance(response, str) or not response.strip():
            raise ValueError("review response must be non-empty text")
        if any(not item.strip() for item in (*requested_changes, *evidence_refs)):
            raise ValueError("requested changes and evidence references cannot be blank")
        self.responses.append(
            ReviewerResponse(
                reviewer=reviewer.strip(),
                response=response.strip(),
                created_at=datetime.now(timezone.utc).isoformat(),
                requested_changes=requested_changes,
                evidence_refs=evidence_refs,
            )
        )
        if requested_changes:
            self.status = ReviewStatus.OPEN

    def set_status(self, status: ReviewStatus | str) -> None:
        parsed = status if isinstance(status, ReviewStatus) else ReviewStatus(status)
        if parsed == ReviewStatus.ACCEPTED and not self.actionable:
            raise ValueError("request is not actionable and cannot be accepted")
        self.status = parsed

    @staticmethod
    def _validate_reviewer(reviewer: str) -> None:
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError("reviewer identity must be non-empty text")

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["risk_level"] = self.risk_level.value
        data["status"] = self.status.value
        data["actionable"] = self.actionable
        return data


def create_reviewer_request(**fields: Any) -> ReviewerRequest:
    """Construct a validated request from trusted application input."""
    return ReviewerRequest(**fields)
