"""REA — Defensive Codebase Reverse Engineering Analyzer & Sparse-Clone Planner.

Reconstructs the architecture, entry points, public interfaces, runtime
footprint (environment variables, external hosts, process hotspots), coupling
hubs, and untested core files of any repository strictly in read-only mode.

Also generates Git partial-clone + sparse-checkout plans
(``--filter=blob:none`` + ``git sparse-checkout``) so very large repositories
can be surgically inspected and repaired on a dedicated ``repoforge/repair/*``
branch without cloning gigabytes of unrelated blobs locally.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from repoforge.blacksmith import SKIP_DIRS, Blacksmith
from repoforge.graph import RepoKnowledgeGraph

REA_SCHEMA_VERSION = "1.0"
DEFAULT_MAX_SCAN_FILES = 2_000
DEFAULT_MAX_FILE_BYTES = 512_000

_ENTRY_BASENAMES = frozenset(
    {
        "main.py",
        "__main__.py",
        "cli.py",
        "app.py",
        "server.py",
        "main.rs",
        "lib.rs",
        "main.cpp",
        "main.c",
        "main.go",
        "index.ts",
        "index.js",
        "server.ts",
        "server.js",
    }
)
_SOURCE_EXTS = frozenset(
    {".py", ".rs", ".c", ".cc", ".cpp", ".h", ".hpp", ".cu", ".cuh", ".js", ".ts", ".tsx", ".go"}
)

_ENV_RE = re.compile(
    r"""(?:os\.environ(?:\.get)?|os\.getenv|env::var|std::getenv|process\.env)\s*[\(\.\[]\s*["']?([A-Z][A-Z0-9_]{2,60})["']?"""
)
_CLI_CMD_RE = re.compile(
    r"""@(?:app|cli)\.command\(\s*["']([A-Za-z0-9_:-]+)["']|add_parser\(\s*["']([A-Za-z0-9_:-]+)["']"""
)
_HTTP_ROUTE_RE = re.compile(
    r"""@(?:app|router)\.(get|post|put|patch|delete)\(\s*["']([^"']+)["']""",
    re.IGNORECASE,
)
_CUDA_KERNEL_RE = re.compile(r"""__global__\s+void\s+([A-Za-z_][A-Za-z0-9_]*)""")
_EXTERN_C_RE = re.compile(
    r"""extern\s+"C"\s+(?:[A-Za-z_][A-Za-z0-9_:*&\s]+?)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\("""
)
_HOST_RE = re.compile(r"""https://([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})(?:[:/"']|$)""")
_PROC_HOTSPOT_RE = re.compile(
    r"""\b(?:subprocess\.(?:run|Popen|check_output|call)|os\.system|Command::new|exec\.Command)\b"""
)
_TASK_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,47}$")


def infer_repo_class(profile: dict[str, Any], entry_points: list[str]) -> str:
    """Infer a coarse RepoClass label from Blacksmith profile and entry points."""
    manifests = set(profile.get("manifests") or [])
    languages: dict[str, int] = profile.get("languages") or {}
    caps = set(profile.get("capabilities") or [])
    files_scanned = int(profile.get("files_scanned") or 0)
    total_lang_files = max(1, sum(languages.values()))
    native_files = sum(languages.get(k, 0) for k in ("C++", "C", "C/C++", "CUDA", "Rust"))
    web_files = sum(languages.get(k, 0) for k in ("JavaScript", "TypeScript", "HTML", "CSS"))
    has_cli_entry = any(p.endswith(("cli.py", "__main__.py")) for p in entry_points)
    has_main_entry = any(p.endswith("main.py") for p in entry_points)
    has_py_web_entry = any(p.endswith(("app.py", "server.py")) for p in entry_points)
    has_frontend_config = any(
        p.endswith(
            (
                "next.config.js",
                "next.config.mjs",
                "next.config.ts",
                "vite.config.ts",
                "vite.config.js",
            )
        )
        for p in entry_points
    )

    if len(manifests) >= 4 or any("workspace" in m.lower() for m in manifests):
        return "monorepo"
    if native_files / total_lang_files >= 0.40 and (
        "CMakeLists.txt" in manifests or "Cargo.toml" in manifests or native_files >= 3
    ):
        return "systems_native"
    if (
        has_frontend_config
        or (web_files / total_lang_files >= 0.45 and web_files >= 2)
        or ("frontend" in caps and ("JavaScript" in languages or "TypeScript" in languages))
    ):
        return "web_app"
    if "ai_ml" in caps and "research" in caps:
        return "ml_research"
    if has_cli_entry:
        return "cli_tool"
    if has_py_web_entry:
        return "web_app"
    if "ai_ml" in caps or "research" in caps:
        return "ml_research"
    if has_main_entry:
        return "cli_tool"
    if "pyproject.toml" in manifests or "setup.py" in manifests or "package.json" in manifests:
        return "library_package"
    if files_scanned <= 10 and not manifests:
        return "tiny_script"
    return "general_repo"


def _scan_static_surfaces(
    repo_root: Path,
    *,
    max_files: int = DEFAULT_MAX_SCAN_FILES,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> dict[str, Any]:
    entry_points: list[str] = []
    cli_commands: list[dict[str, str]] = []
    http_routes: list[dict[str, str]] = []
    native_exports: list[dict[str, str]] = []
    env_vars: Counter[str] = Counter()
    external_hosts: Counter[str] = Counter()
    process_hotspots: list[str] = []
    largest_files: list[tuple[int, str]] = []

    scanned = 0
    truncated = False
    for current_root, dirs, files in os.walk(repo_root, followlinks=False):
        current_path = Path(current_root)
        dirs[:] = sorted(
            d for d in dirs if d not in SKIP_DIRS and not (current_path / d).is_symlink()
        )
        for filename in sorted(files):
            file_path = current_path / filename
            if file_path.is_symlink():
                continue
            rel = file_path.relative_to(repo_root).as_posix()
            ext = file_path.suffix.lower()
            if filename in _ENTRY_BASENAMES:
                entry_points.append(rel)
            if ext not in _SOURCE_EXTS:
                continue
            scanned += 1
            if scanned > max_files:
                truncated = True
                break
            try:
                size = file_path.stat().st_size
            except OSError:
                continue
            largest_files.append((size, rel))
            if size > max_file_bytes:
                continue
            try:
                text = file_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            for match in _ENV_RE.finditer(text):
                env_vars[match.group(1)] += 1
            for match in _CLI_CMD_RE.finditer(text):
                cmd = match.group(1) or match.group(2)
                if cmd:
                    cli_commands.append({"command": cmd, "file": rel})
            for match in _HTTP_ROUTE_RE.finditer(text):
                http_routes.append(
                    {"method": match.group(1).upper(), "path": match.group(2), "file": rel}
                )
            if ext in {".cu", ".cuh", ".c", ".cc", ".cpp", ".h", ".hpp"}:
                for match in _CUDA_KERNEL_RE.finditer(text):
                    native_exports.append(
                        {"kind": "cuda_kernel", "symbol": match.group(1), "file": rel}
                    )
                for match in _EXTERN_C_RE.finditer(text):
                    native_exports.append(
                        {"kind": "extern_c", "symbol": match.group(1), "file": rel}
                    )
            for match in _HOST_RE.finditer(text):
                host = match.group(1).lower()
                if host not in {"example.com", "localhost"}:
                    external_hosts[host] += 1
            if _PROC_HOTSPOT_RE.search(text):
                process_hotspots.append(rel)
        if truncated:
            break

    largest_files.sort(reverse=True)
    return {
        "source_files_scanned": min(scanned, max_files),
        "scan_truncated": truncated,
        "entry_points": sorted(set(entry_points)),
        "cli_commands": sorted(cli_commands, key=lambda x: (x["command"], x["file"]))[:40],
        "http_routes": sorted(http_routes, key=lambda x: (x["path"], x["method"], x["file"]))[:40],
        "native_exports": sorted(native_exports, key=lambda x: (x["kind"], x["symbol"]))[:40],
        "env_vars": [
            {"name": name, "references": count} for name, count in env_vars.most_common(25)
        ],
        "external_hosts": [
            {"host": host, "references": count} for host, count in external_hosts.most_common(20)
        ],
        "process_hotspots": sorted(set(process_hotspots))[:25],
        "largest_source_files": [{"file": rel, "bytes": size} for size, rel in largest_files[:10]],
    }


def _summarize_graph_architecture(graph: dict[str, Any]) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = graph.get("nodes", {})
    edges: list[dict[str, Any]] = graph.get("edges", [])

    fan_in: Counter[str] = Counter()
    fan_out: Counter[str] = Counter()
    covered_by_tests: set[str] = set()

    for edge in edges:
        kind = edge.get("kind")
        src = str(edge.get("source") or "")
        dst = str(edge.get("target") or "")
        if kind == "imports":
            fan_out[src] += 1
            fan_in[dst] += 1
        elif kind == "test_covers":
            covered_by_tests.add(dst)

    core_hubs = [
        {
            "file": path,
            "imported_by": count,
            "imports": fan_out.get(path, 0),
            "test_covered": path in covered_by_tests,
        }
        for path, count in fan_in.most_common(10)
        if path in nodes and not nodes[path].get("is_test")
    ]
    orchestrators = [
        {
            "file": path,
            "imports": count,
            "imported_by": fan_in.get(path, 0),
        }
        for path, count in fan_out.most_common(10)
        if path in nodes and not nodes[path].get("is_test")
    ]
    untested_hubs = [hub["file"] for hub in core_hubs if not hub["test_covered"]]

    return {
        "graph_summary": graph.get("summary", {}),
        "core_hubs": core_hubs,
        "top_orchestrators": orchestrators,
        "untested_core_hubs": untested_hubs,
    }


def build_sparse_clone_plan(
    repo_url: str,
    focus_paths: list[str] | tuple[str, ...],
    *,
    task_slug: str = "targeted-fix",
    dest_dir: str = "./sparse-workspace",
) -> dict[str, Any]:
    """Build a storage-saving Git blobless partial-clone + sparse-checkout plan.

    Downloads tree metadata only first (``--filter=blob:none --no-checkout``),
    then checks out only the minimal broken/required directories so gigabyte-scale
    repos can be repaired without storing the full repository locally.
    """
    import shlex

    raw_url = str(repo_url or "").strip()
    if (
        not raw_url
        or raw_url.startswith("-")
        or any(ch.isspace() or ord(ch) < 32 for ch in raw_url)
    ):
        raise ValueError("repo_url must be a valid https:// repository URL without whitespace")
    parsed = urlparse(raw_url)
    if parsed.scheme != "https" or not parsed.netloc or not parsed.path.strip("/"):
        raise ValueError("repo_url must be a valid https:// repository URL")
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        raise ValueError("repo_url must not contain embedded credentials")

    clean_dest = str(dest_dir or "").strip()
    if (
        not clean_dest
        or clean_dest.startswith("-")
        or any(ch.isspace() or ord(ch) < 32 for ch in clean_dest)
    ):
        raise ValueError("dest_dir must be a non-empty path without leading '-' or whitespace")

    clean_slug = task_slug.strip().lower()
    if not _TASK_SLUG_RE.match(clean_slug):
        raise ValueError("task_slug must be 1-48 lowercase alphanumeric/._- characters")

    clean_paths: list[str] = []
    for raw in focus_paths:
        if not isinstance(raw, str):
            raise ValueError(f"unsafe focus path: {raw!r}")
        stripped = raw.strip()
        if (
            not stripped
            or stripped.startswith("-")
            or any(ch.isspace() or ord(ch) < 32 for ch in stripped)
        ):
            raise ValueError(f"unsafe focus path: {raw!r}")
        p = stripped.replace("\\", "/").strip("/")
        if not p or p in {".", ".."} or ".." in p.split("/") or p.startswith("-"):
            raise ValueError(f"unsafe focus path: {raw!r}")
        # Sparse-checkout cone mode operates on directories; normalize file paths to parents.
        parent = str(Path(p).parent).replace("\\", "/")
        cone_dir = p if "." not in Path(p).name else (parent if parent != "." else p)
        if cone_dir.startswith("-"):
            raise ValueError(f"unsafe focus path: {raw!r}")
        if cone_dir not in clean_paths:
            clean_paths.append(cone_dir)
    if not clean_paths:
        raise ValueError("focus_paths must contain at least one relative path or directory")

    repair_branch = f"repoforge/repair/{clean_slug}"
    q_url = shlex.quote(raw_url)
    q_dest = shlex.quote(clean_dest)
    q_paths = " ".join(shlex.quote(p) for p in clean_paths)
    q_branch = shlex.quote(repair_branch)
    commands = [
        f"git clone --filter=blob:none --no-checkout --depth 1 {q_url} {q_dest}",
        f"git -C {q_dest} sparse-checkout init --cone",
        f"git -C {q_dest} sparse-checkout set {q_paths}",
        f"git -C {q_dest} checkout -b {q_branch}",
    ]
    return {
        "mode": "plan_only",
        "repo_url": raw_url,
        "dest_dir": clean_dest,
        "repair_branch": repair_branch,
        "sparse_paths": clean_paths,
        "commands": commands,
        "storage_note": (
            "Uses Git blobless partial clone (--filter=blob:none --depth 1) + cone "
            "sparse-checkout so only blobs under sparse_paths are downloaded to disk."
        ),
        "safety_note": (
            "Always creates a dedicated repoforge/repair/* branch and never pushes "
            "directly to the target repository's default branch."
        ),
    }


def reverse_engineer_repo(
    repo_path: str | Path,
    *,
    max_files: int = DEFAULT_MAX_SCAN_FILES,
    sparse_url: str | None = None,
    focus_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Run defensive, read-only reverse-engineering analysis on a local repository."""
    root = Path(repo_path).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Repository directory not found: {root}")

    profile = Blacksmith(root).inspect()
    graph = RepoKnowledgeGraph(root).build()
    surfaces = _scan_static_surfaces(root, max_files=max_files)
    arch = _summarize_graph_architecture(graph)
    repo_class = infer_repo_class(profile, surfaces["entry_points"])

    recommended_focus = (
        focus_paths
        or [hub["file"] for hub in arch["core_hubs"][:3]]
        or surfaces["entry_points"][:3]
    )

    report: dict[str, Any] = {
        "schema_version": REA_SCHEMA_VERSION,
        "mode": "read_only_defensive_re",
        "repository": root.name,
        "repo_path": str(root),
        "repo_class": repo_class,
        "languages": profile.get("languages", {}),
        "manifests": profile.get("manifests", []),
        "rank": profile.get("rank", {}),
        "architecture": arch,
        "surfaces": surfaces,
        "minimal_understanding_set": recommended_focus,
    }
    if sparse_url:
        report["sparse_clone_plan"] = build_sparse_clone_plan(
            sparse_url,
            recommended_focus or ["src"],
            task_slug=re.sub(r"[^a-z0-9._-]+", "-", root.name.lower()).strip("-") or "fix",
        )
    return report
