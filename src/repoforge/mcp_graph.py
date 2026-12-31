"""RF-03.2: read-only MCP interface for RepoForge's existing knowledge graph.

Install the optional MCP dependency group before starting this server:
    pip install 'fastmcp>=2.0'
    repoforge-graph-mcp /path/to/repository

The server exposes bounded graph inspection only; it never edits repository files.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import threading
from collections import Counter
from pathlib import Path
from typing import Any

from repoforge.blacksmith import SKIP_DIRS
from repoforge.graph import _LANGUAGE_BY_EXT, RepoKnowledgeGraph

_CACHE_LOCK = threading.Lock()
_GRAPH_CACHE: dict[tuple[str, int], tuple[tuple[tuple[str, int, int], ...], dict[str, Any]]] = {}


def clear_graph_cache() -> None:
    """Clear the in-memory RepoKnowledgeGraph snapshot cache."""
    with _CACHE_LOCK:
        _GRAPH_CACHE.clear()


def _repo_stat_fingerprint(root: Path, max_files: int) -> tuple[tuple[str, int, int], ...]:
    """Compute a fast, deterministic (rel_path, mtime_ns, size) fingerprint of source files."""
    entries: list[tuple[str, int, int]] = []
    for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        dirs[:] = sorted(
            d for d in dirs if d not in SKIP_DIRS and not (current_path / d).is_symlink()
        )
        for name in sorted(files):
            path = current_path / name
            if path.is_symlink() or not path.is_file():
                continue
            if path.suffix.casefold() not in _LANGUAGE_BY_EXT:
                continue
            try:
                st = path.stat()
            except OSError:
                continue
            rel = path.relative_to(root).as_posix()
            entries.append((rel, st.st_mtime_ns, st.st_size))
            if len(entries) >= max_files:
                return tuple(entries)
    return tuple(entries)


def _get_cached_graph(
    repo_path: str | Path, *, max_files: int = 20_000
) -> tuple[RepoKnowledgeGraph, dict[str, Any], bool]:
    """Return (engine, graph_snapshot, cache_hit), rebuilding only when source files change."""
    root = Path(repo_path).expanduser().resolve()
    engine = RepoKnowledgeGraph(root, max_files=max_files)
    cache_key = (str(root), max_files)
    fingerprint = _repo_stat_fingerprint(root, max_files)
    with _CACHE_LOCK:
        cached = _GRAPH_CACHE.get(cache_key)
        if cached is not None and cached[0] == fingerprint:
            return engine, cached[1], True
    snapshot = engine.build()
    with _CACHE_LOCK:
        _GRAPH_CACHE[cache_key] = (fingerprint, snapshot)
    return engine, snapshot, False


def graph_summary(repo_path: str | Path, *, max_files: int = 20_000) -> dict[str, Any]:
    """Return graph summary and schema metadata for a local repository."""
    _engine, graph, _hit = _get_cached_graph(repo_path, max_files=max_files)
    return {
        "schema_version": graph["schema_version"],
        "summary": graph["summary"],
        "nodes": len(graph["nodes"]),
        "edges": len(graph["edges"]),
    }


def graph_search(
    repo_path: str | Path,
    query: str,
    *,
    max_results: int = 50,
    max_files: int = 20_000,
) -> dict[str, Any]:
    """Search indexed file paths and symbols without exposing source contents."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if (
        isinstance(max_results, bool)
        or not isinstance(max_results, int)
        or not 1 <= max_results <= 200
    ):
        raise ValueError("max_results must be an integer from 1 to 200")
    _engine, graph, _hit = _get_cached_graph(repo_path, max_files=max_files)
    needle = query.casefold()
    matches: list[dict[str, Any]] = []
    truncated = False
    for path, node in sorted(graph["nodes"].items()):
        symbols = [s for s in node.get("symbols", []) if needle in s.casefold()]
        if needle in path.casefold() or symbols:
            if len(matches) >= max_results:
                truncated = True
                break
            matches.append({"path": path, "language": node["language"], "symbols": symbols})
    return {"query": query, "matches": matches, "truncated": truncated}


def graph_impact(
    repo_path: str | Path,
    changed_file: str,
    *,
    max_files: int = 20_000,
) -> dict[str, Any]:
    """Return deterministic reverse-dependency and impacted-test analysis."""
    engine, snapshot, _hit = _get_cached_graph(repo_path, max_files=max_files)
    return engine.analyze_impact(changed_file, graph=snapshot)


def graph_hubs(
    repo_path: str | Path,
    *,
    top_k: int = 10,
    max_files: int = 20_000,
) -> dict[str, Any]:
    """Return the most-imported core modules and top orchestrators (read-only)."""
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 100:
        raise ValueError("top_k must be an integer from 1 to 100")
    _engine, graph, _hit = _get_cached_graph(repo_path, max_files=max_files)
    nodes: dict[str, dict[str, Any]] = graph.get("nodes", {})
    edges: list[dict[str, Any]] = graph.get("edges", [])

    fan_in: Counter[str] = Counter()
    fan_out: Counter[str] = Counter()
    covered: set[str] = set()
    for edge in edges:
        kind = edge.get("kind")
        src = str(edge.get("source") or "")
        dst = str(edge.get("target") or "")
        if kind == "imports":
            fan_out[src] += 1
            fan_in[dst] += 1
        elif kind == "test_covers":
            covered.add(dst)

    non_test_paths = [p for p, node in nodes.items() if not node.get("is_test")]
    hubs = sorted(
        (
            {
                "file": p,
                "language": nodes[p].get("language"),
                "imported_by": fan_in.get(p, 0),
                "imports": fan_out.get(p, 0),
                "test_covered": p in covered,
                "symbol_count": len(nodes[p].get("symbols", [])),
            }
            for p in non_test_paths
            if fan_in.get(p, 0) > 0 or fan_out.get(p, 0) > 0
        ),
        key=lambda item: (-int(item["imported_by"]), -int(item["imports"]), str(item["file"])),
    )[:top_k]

    return {
        "schema_version": graph["schema_version"],
        "top_k": top_k,
        "hubs": hubs,
        "total_nodes": len(nodes),
    }


def graph_neighbors(
    repo_path: str | Path,
    file_path: str,
    *,
    max_files: int = 20_000,
) -> dict[str, Any]:
    """Return direct incoming and outgoing graph neighbors for a repository-relative file."""
    if not isinstance(file_path, str) or not file_path.strip():
        raise ValueError("file_path must be a non-empty repository-relative path")
    normalized = file_path.strip().replace("\\", "/").lstrip("./")
    if normalized.startswith("/") or ".." in Path(normalized).parts:
        raise ValueError(f"file_path must be a safe repository-relative path: {file_path!r}")

    _engine, graph, _hit = _get_cached_graph(repo_path, max_files=max_files)
    nodes: dict[str, dict[str, Any]] = graph.get("nodes", {})
    if normalized not in nodes:
        raise FileNotFoundError(f"File not found in knowledge graph: {normalized!r}")

    imports: set[str] = set()
    imported_by: set[str] = set()
    tests_covering: set[str] = set()
    covers_targets: set[str] = set()

    for edge in graph.get("edges", []):
        kind = edge.get("kind")
        src = str(edge.get("source") or "")
        dst = str(edge.get("target") or "")
        if kind == "imports":
            if src == normalized:
                imports.add(dst)
            if dst == normalized:
                imported_by.add(src)
        elif kind == "test_covers":
            if dst == normalized:
                tests_covering.add(src)
            if src == normalized:
                covers_targets.add(dst)

    node = nodes[normalized]
    return {
        "file": normalized,
        "language": node.get("language"),
        "is_test": bool(node.get("is_test")),
        "symbols": list(node.get("symbols", [])),
        "imports": sorted(imports),
        "imported_by": sorted(imported_by),
        "tests_covering": sorted(tests_covering),
        "covers_targets": sorted(covers_targets),
    }


def _estimate_tokens(text: str) -> int:
    """Deterministic ~4 chars/token estimator for reproducible token-savings benchmarks."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def benchmark_mcp_graph(
    repo_path: str | Path,
    *,
    queries: list[str] | tuple[str, ...] | None = None,
    target_file: str | None = None,
    max_files: int = 20_000,
) -> dict[str, Any]:
    """Reproducibly compare MCP graph queries vs naive full-repo file exploration (ROADMAP #20)."""
    root = Path(repo_path).expanduser().resolve()
    _engine, graph, _hit = _get_cached_graph(root, max_files=max_files)
    nodes: dict[str, dict[str, Any]] = graph.get("nodes", {})

    # Naive baseline: agent lists and reads every indexed source file to locate symbols & impact.
    naive_chars = 0
    naive_files_read = 0
    for rel in sorted(nodes):
        fp = root / rel
        if fp.is_file() and not fp.is_symlink():
            try:
                naive_chars += len(fp.read_text(encoding="utf-8", errors="ignore"))
                naive_files_read += 1
            except OSError:
                continue
    naive_tokens = _estimate_tokens("x" * naive_chars)
    naive_tool_calls = naive_files_read + 1  # 1 directory listing + N file reads

    # Pick deterministic query & target file if not supplied.
    hub_report = graph_hubs(root, top_k=5, max_files=max_files)
    chosen_target = target_file
    if chosen_target is None:
        if hub_report["hubs"]:
            chosen_target = str(hub_report["hubs"][0]["file"])
        elif nodes:
            chosen_target = sorted(nodes)[0]

    chosen_queries = list(queries) if queries else []
    if not chosen_queries:
        if chosen_target and nodes.get(chosen_target, {}).get("symbols"):
            chosen_queries = [str(nodes[chosen_target]["symbols"][0])]
        elif chosen_target:
            chosen_queries = [Path(chosen_target).stem]

    mcp_payloads: list[dict[str, Any]] = [
        graph_summary(root, max_files=max_files),
        hub_report,
    ]
    for q in chosen_queries:
        mcp_payloads.append(graph_search(root, q, max_results=20, max_files=max_files))
    if chosen_target and chosen_target in nodes:
        mcp_payloads.append(graph_neighbors(root, chosen_target, max_files=max_files))
        mcp_payloads.append(graph_impact(root, chosen_target, max_files=max_files))

    mcp_chars = sum(len(json.dumps(p, sort_keys=True, ensure_ascii=False)) for p in mcp_payloads)
    mcp_tokens = _estimate_tokens("x" * mcp_chars)
    mcp_tool_calls = len(mcp_payloads)

    token_reduction_pct = (
        round((1.0 - (mcp_tokens / naive_tokens)) * 100.0, 2) if naive_tokens > 0 else 0.0
    )
    tool_call_reduction_pct = (
        round((1.0 - (mcp_tool_calls / naive_tool_calls)) * 100.0, 2)
        if naive_tool_calls > 0
        else 0.0
    )

    return {
        "schema_version": "1.0",
        "repository": root.name,
        "indexed_files": len(nodes),
        "queries": chosen_queries,
        "target_file": chosen_target,
        "naive_exploration": {
            "files_read": naive_files_read,
            "tool_calls": naive_tool_calls,
            "estimated_tokens": naive_tokens,
        },
        "mcp_graph_lookup": {
            "tool_calls": mcp_tool_calls,
            "estimated_tokens": mcp_tokens,
        },
        "comparison": {
            "token_delta": naive_tokens - mcp_tokens,
            "token_reduction_pct": token_reduction_pct,
            "tool_call_delta": naive_tool_calls - mcp_tool_calls,
            "tool_call_reduction_pct": tool_call_reduction_pct,
        },
    }


def create_server(repo_path: str | Path):
    """Create an MCP server bound to one explicitly selected local repository."""
    root = Path(repo_path).expanduser().resolve()
    if not root.is_dir():
        raise ValueError("repo_path must be an existing directory")
    try:
        from fastmcp import FastMCP
    except ImportError as exc:
        raise RuntimeError("Install RepoForge's optional 'rag' extra for FastMCP support") from exc

    server = FastMCP("RepoForge Read-Only Knowledge Graph")

    def summarize_repository() -> dict[str, Any]:
        return graph_summary(root)

    def search_symbols(query: str, max_results: int = 50) -> dict[str, Any]:
        return graph_search(root, query, max_results=max_results)

    def analyze_file_impact(changed_file: str) -> dict[str, Any]:
        return graph_impact(root, changed_file)

    def find_hubs(top_k: int = 10) -> dict[str, Any]:
        return graph_hubs(root, top_k=top_k)

    def get_file_neighbors(file_path: str) -> dict[str, Any]:
        return graph_neighbors(root, file_path)

    server.tool()(summarize_repository)
    server.tool()(search_symbols)
    server.tool()(analyze_file_impact)
    server.tool()(find_hubs)
    server.tool()(get_file_neighbors)
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RepoForge's read-only graph MCP server")
    parser.add_argument("repo_path", type=Path)
    args = parser.parse_args()
    create_server(args.repo_path).run()


if __name__ == "__main__":
    main()
