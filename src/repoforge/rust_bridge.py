"""Python bridge to the compiled `forge-scanner` Rust binary.

Provides high-speed read-only repository scanning, `.bootstrap` contract generation,
path-safety policy evaluation, and deterministic SHA-256 repository tree hashing
via the zero-unsafe `forge-scanner` Rust crate.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


def find_forge_scanner_binary() -> Path | None:
    """Locate a compiled `forge-scanner` binary in PATH or the local Rust target directory."""
    on_path = shutil.which("forge-scanner")
    if on_path:
        return Path(on_path)
    repo_root = Path(__file__).resolve().parents[2]
    for profile in ("release", "debug"):
        candidate = repo_root / "target" / profile / "forge-scanner"
        if candidate.is_file():
            return candidate
    return None


def rust_available() -> bool:
    """Return True if the compiled `forge-scanner` Rust binary is present."""
    return find_forge_scanner_binary() is not None


def _run_rust(args: list[str], *, timeout: float = 30.0) -> dict[str, Any] | None:
    binary = find_forge_scanner_binary()
    if binary is None:
        return None
    proc = subprocess.run(
        [str(binary), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"forge-scanner {' '.join(args)} failed: {proc.stderr.strip()}")
    return dict(json.loads(proc.stdout))


def rust_scan_repository(repo_path: str | Path) -> dict[str, Any] | None:
    """Scan a repository read-only using the compiled Rust `forge-scanner` binary."""
    return _run_rust(["scan", str(Path(repo_path).resolve())])


def rust_generate_bootstrap(repo_path: str | Path) -> dict[str, Any] | None:
    """Generate a `.bootstrap` contract using the compiled Rust `forge-scanner` binary."""
    return _run_rust(["bootstrap", str(Path(repo_path).resolve())])


def rust_hash_tree(repo_path: str | Path) -> dict[str, Any] | None:
    """Compute a deterministic SHA-256 tree digest using the Rust `forge-scanner` binary."""
    return _run_rust(["hash-tree", str(Path(repo_path).resolve())])


def rust_check_path(
    rel_path: str,
    *,
    checkpoint: str = "tool_call",
    allowed_prefixes: list[str] | None = None,
) -> dict[str, Any] | None:
    """Evaluate a repository path against fail-closed Rust policy rules."""
    args = ["check-path", rel_path, checkpoint]
    if allowed_prefixes is not None:
        args.append(",".join(allowed_prefixes))
    return _run_rust(args)
