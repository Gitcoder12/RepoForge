"""Cognitive checkpoints for AI-assisted repository engineering.

This module does not grade a person's intelligence. It turns SWING's
machine-generated report into prompts that help the operator retain ownership
of the decisions and understand the changes.
"""

from __future__ import annotations

from typing import Any, Protocol


class CognitionRecorder(Protocol):
    """Minimal interface implemented by ARK's CognitionTracker."""

    def record_work(
        self,
        task: str,
        *,
        ai_assisted: bool,
        attempted_independently: bool = False,
        explanation: str | None = None,
        confidence: int | None = None,
    ) -> dict[str, Any]: ...


def build_swing_checkpoint(report: dict[str, Any]) -> dict[str, Any]:
    """Build a short explain-back and verification checkpoint from a SWING run."""
    if not isinstance(report, dict) or not isinstance(report.get("before"), dict):
        raise ValueError("report must contain a Blacksmith before snapshot")

    before = report["before"]
    after = report.get("after", before)
    before_rank = before.get("rank", {})
    after_rank = after.get("rank", {})
    dimensions = before_rank.get("dimensions", {})
    weakest = sorted(
        ((name, value) for name, value in dimensions.items() if isinstance(value, int)),
        key=lambda item: item[1],
    )[:2]
    weak_names = [name.replace("_", " ") for name, _ in weakest]
    applied = report.get("applied", [])
    changed_paths = [
        item.get("path") for item in applied if isinstance(item, dict) and item.get("path")
    ]

    prompts = [
        (
            "Explain, in your own words, what this repository does and which evidence "
            "SWING used to assess it."
        ),
        (
            "Which repository-hygiene signals most affected the RepoRank, and what does "
            "the score explicitly not prove?"
        ),
        "What would you inspect or test yourself before accepting the proposed repair?",
    ]
    if weak_names:
        prompts[1] = (
            f"Explain why '{', '.join(weak_names)}' were the weakest hygiene dimensions, "
            "and what evidence would demonstrate improvement."
        )
    if changed_paths:
        prompts.append(
            f"SWING created {', '.join(changed_paths)}. Explain why create-if-absent "
            "is safer than overwriting an existing project file."
        )
    else:
        prompts.append(
            "No files were changed in this run. Explain what the repair plan proposes "
            "and why the default dry-run mode protects the repository."
        )

    return {
        "schema_version": 1,
        "module": "ark-cognition",
        "workflow": "repoforge.swing",
        "task": f"Understand the SWING assessment of {before.get('name', 'this repository')}",
        "ai_assisted": True,
        "human_action_required": "Explain the result without copying the generated report.",
        "rank": {
            "before": before_rank.get("score"),
            "after": after_rank.get("score"),
            "delta": report.get("rank_change", 0),
        },
        "prompts": prompts,
        "verification_steps": [
            "Open the repository files named in the report and inspect the actual contents.",
            "Review the Git diff; confirm no existing file was overwritten or deleted.",
            "Rerun SWING in dry-run mode and compare the before/after RepoRank.",
        ],
        "recall_schedule_days": [1, 3, 7],
        "changed_paths": changed_paths,
        "interpretation": (
            "Learning prompts and repository-hygiene signals only; not a cognitive "
            "assessment, code-quality certification, or security certification."
        ),
    }


def record_swing_learning(
    report: dict[str, Any],
    tracker: CognitionRecorder,
    *,
    attempted_independently: bool,
    explanation: str | None = None,
    confidence: int | None = None,
) -> dict[str, Any]:
    """Send an operator-reviewed Blacksmith outcome to an ARK CognitionTracker."""
    checkpoint = build_swing_checkpoint(report)
    return tracker.record_work(
        checkpoint["task"],
        ai_assisted=True,
        attempted_independently=attempted_independently,
        explanation=explanation,
        confidence=confidence,
    )


# Backwards-compatible aliases for integrations created before SWING was named.
build_blacksmith_checkpoint = build_swing_checkpoint
record_blacksmith_learning = record_swing_learning
