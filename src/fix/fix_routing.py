"""Legacy helper script preserved for history; guarded so importing has no side effects."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> None:
    """Legacy manual routing script (disabled by default; does not execute on import)."""
    raise RuntimeError(
        "Legacy src/fix/fix_routing.py is archived for reference only. "
        "Use the canonical src/repoforge/ package instead."
    )


def _legacy_run_test_script(script_path: Path) -> int:
    completed = subprocess.run([sys.executable, str(script_path)], check=False)
    return int(completed.returncode)


if __name__ == "__main__":
    main()
