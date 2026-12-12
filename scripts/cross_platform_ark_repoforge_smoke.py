"""Read-only cross-platform smoke test for the ARK + RepoForge pair.

This script checks installed entry points and exercises RepoForge's
read-only repository inspection against both checkouts. It never applies
repairs, writes an index, invokes target tests, or calls a hosted model.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path


def run(label: str, command: list[str], *, cwd: Path, timeout: int = 180) -> None:
    print(f"\n[RUN] {label}: {' '.join(command)}", flush=True)
    completed = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if completed.stdout:
        print(completed.stdout.rstrip())
    if completed.stderr:
        print(completed.stderr.rstrip(), file=sys.stderr)
    if completed.returncode:
        raise SystemExit(
            f"[FAIL] {label}: exit={completed.returncode}; "
            f"platform={platform.platform()}; python={platform.python_version()}"
        )
    print(f"[PASS] {label}", flush=True)


def main() -> int:
    workspace = Path(__file__).resolve().parents[1]
    ark_value = os.environ.get("ARK_REPO_PATH")
    ark_repo = Path(ark_value).resolve() if ark_value else workspace.parent / "ARK"
    if not ark_repo.is_dir():
        raise SystemExit(
            "ARK checkout not found. Set ARK_REPO_PATH to the ARK repository directory."
        )

    print("ARK + RepoForge cross-platform smoke test")
    print(f"Platform: {platform.platform()}")
    print(f"Python: {platform.python_version()}")
    print(f"RepoForge: {workspace}")
    print(f"ARK: {ark_repo}")
    print("Execution policy: read-only; no model calls; no target test execution.")

    run("RepoForge CLI", ["repoforge", "version"], cwd=workspace)
    run("ARK CLI", ["ark", "--help"], cwd=ark_repo)

    # Blacksmith defaults to inspection/dry-run. Do not pass --apply.
    run("RepoForge inspects ARK", ["repoforge", "blacksmith", str(ark_repo)], cwd=workspace)
    run("RepoForge inspects itself", ["repoforge", "blacksmith", str(workspace)], cwd=workspace)

    # Megazords compares repository capabilities and does not modify either checkout.
    run(
        "Joint repository capability comparison",
        ["repoforge", "megazords", str(ark_repo), str(workspace)],
        cwd=workspace,
    )

    print("\n[PASS] Cross-platform ARK + RepoForge smoke test completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
