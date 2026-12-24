"""Legacy helper script preserved for history; guarded so importing has no side effects."""

from __future__ import annotations


def main() -> None:
    """Legacy manual file generator (disabled by default; does not execute on import)."""
    raise RuntimeError(
        "Legacy src/fix/fix_files.py is archived for reference only. "
        "Use `repoforge create` or `src/repoforge/action_runner.py` instead."
    )


if __name__ == "__main__":
    main()
