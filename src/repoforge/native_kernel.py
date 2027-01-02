"""Python bridge for RepoForge's native C++20 blast-radius & entropy kernel (v4.0.0 Ability)."""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
CPP_SOURCE = REPO_ROOT / "native" / "forge_kernel.cpp"
KERNEL_BIN = (
    REPO_ROOT / "build" / "native" / ("forge_kernel.exe" if os.name == "nt" else "forge_kernel")
)


def ensure_native_kernel(*, rebuild: bool = False) -> Path | None:
    """Locate or compile `native/forge_kernel.cpp` using `g++`/`clang++` when available."""
    if not CPP_SOURCE.exists():
        return None
    if (
        KERNEL_BIN.exists()
        and not rebuild
        and KERNEL_BIN.stat().st_mtime >= CPP_SOURCE.stat().st_mtime
    ):
        return KERNEL_BIN
    compiler = shutil.which("g++") or shutil.which("clang++")
    if not compiler:
        return None
    KERNEL_BIN.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            compiler,
            "-O3",
            "-std=c++20",
            "-Wall",
            "-Wextra",
            "-Werror",
            str(CPP_SOURCE),
            "-o",
            str(KERNEL_BIN),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    if proc.returncode != 0:
        return None
    return KERNEL_BIN


def compute_blast_radius(
    *,
    changed_files: int,
    total_files: int,
    dependency_edges: int = 0,
    test_coverage_ratio: float = 0.5,
    prefer_native: bool = True,
) -> dict[str, Any]:
    """Compute change blast-radius score & recommended repair depth via C++20 kernel."""
    if changed_files < 0 or total_files <= 0 or dependency_edges < 0:
        raise ValueError("changed_files/dependency_edges must be >=0 and total_files > 0")
    if prefer_native:
        binary = ensure_native_kernel()
        if binary is not None:
            proc = subprocess.run(
                [
                    str(binary),
                    "blast-radius",
                    str(changed_files),
                    str(total_files),
                    str(dependency_edges),
                    f"{float(test_coverage_ratio):.6f}",
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return dict(json.loads(proc.stdout.strip()))

    file_frac = max(0.0, min(1.0, changed_files / total_files))
    edge_factor = max(0.0, min(1.0, math.log10(1.0 + dependency_edges) / 3.0))
    cov = max(0.0, min(1.0, float(test_coverage_ratio)))
    score = max(
        0.0, min(100.0, 100.0 * (0.50 * file_frac + 0.30 * edge_factor + 0.20 * (1.0 - cov)))
    )
    if score >= 70.0:
        risk, depth = "CRITICAL", "full"
    elif score >= 45.0:
        risk, depth = "HIGH", "full"
    elif score >= 20.0:
        risk, depth = "MEDIUM", "half"
    else:
        risk, depth = "LOW", "partial"
    return {
        "engine": "python-parity-fallback",
        "changed_files": changed_files,
        "total_files": total_files,
        "dependency_edges": dependency_edges,
        "test_coverage_ratio": round(cov, 4),
        "blast_radius_score": round(score, 4),
        "risk_tier": risk,
        "recommended_depth": depth,
    }


def scan_file_entropy(file_path: str | Path, *, prefer_native: bool = True) -> dict[str, Any]:
    """Scan a file for high Shannon-entropy lines via C++20 kernel (or Python fallback)."""
    p = Path(file_path)
    if not p.is_file():
        raise FileNotFoundError(f"file not found: {p}")
    if prefer_native:
        binary = ensure_native_kernel()
        if binary is not None:
            proc = subprocess.run(
                [str(binary), "entropy-scan", str(p)],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return dict(json.loads(proc.stdout.strip()))

    raw = p.read_bytes()[: 2 * 1024 * 1024]
    lines_list = raw.decode("utf-8", errors="replace").splitlines()
    max_h = 0.0
    high_lines = 0
    for line in lines_list:
        if len(line) >= 24:
            counts = Counter(line)
            n = len(line)
            h = -sum((c / n) * math.log2(c / n) for c in counts.values())
            if h > max_h:
                max_h = h
            if h >= 4.75:
                high_lines += 1
    return {
        "engine": "python-parity-fallback",
        "lines_scanned": len(lines_list),
        "bytes_scanned": len(raw),
        "max_line_entropy": round(max_h, 4),
        "high_entropy_lines": high_lines,
        "safe": high_lines == 0,
    }
