"""SWING: the user-facing RepoForge workflow for repository improvement.

The legacy Blacksmith scanner remains an implementation detail for backwards
compatibility. New users should call Swing and receive a SWING explain-back
checkpoint alongside the transparent repository report.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from repoforge.blacksmith import Blacksmith


class Swing:
    """Run the repository assessment and attach a human-understanding checkpoint."""

    def __init__(self, repo_path: str | Path = ".", *, max_files: int = 20_000) -> None:
        self._engine = Blacksmith(repo_path, max_files=max_files)

    def inspect(self) -> dict[str, Any]:
        """Return the deterministic repository snapshot."""
        return self._engine.inspect()

    def run(self, *, apply_fixes: bool = False) -> dict[str, Any]:
        """Run SWING and attach explain-back prompts without blocking execution."""
        from repoforge.cognition import build_swing_checkpoint

        report = self._engine.run(apply_fixes=apply_fixes)
        report["swing_checkpoint"] = build_swing_checkpoint(report)
        return report
