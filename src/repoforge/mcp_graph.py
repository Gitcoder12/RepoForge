"""RF-03.2: read-only MCP interface for RepoForge's existing knowledge graph.

Install the optional MCP dependency group before starting this server:
    pip install 'fastmcp>=2.0'
    repoforge-graph-mcp /path/to/repository

The server exposes bounded graph inspection only; it never edits repository files.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from repoforge.graph import RepoKnowledgeGraph


def graph_summary(repo_path: str | Path, *, max_files: int = 20_000) -> dict[str, Any]:
    """Return graph summary and schema metadata for a local repository."""
    graph = RepoKnowledgeGraph(repo_path, max_files=max_files).build()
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
    graph = RepoKnowledgeGraph(repo_path, max_files=max_files).build()
    needle = query.casefold()
    matches = []
    for path, node in sorted(graph["nodes"].items()):
        symbols = [s for s in node.get("symbols", []) if needle in s.casefold()]
        if needle in path.casefold() or symbols:
            matches.append({"path": path, "language": node["language"], "symbols": symbols})
            if len(matches) >= max_results:
                break
    return {"query": query, "matches": matches, "truncated": len(matches) == max_results}


def graph_impact(
    repo_path: str | Path,
    changed_file: str,
    *,
    max_files: int = 20_000,
) -> dict[str, Any]:
    """Return deterministic reverse-dependency and impacted-test analysis."""
    graph = RepoKnowledgeGraph(repo_path, max_files=max_files)
    snapshot = graph.build()
    return graph.analyze_impact(changed_file, graph=snapshot)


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

    server.tool()(summarize_repository)
    server.tool()(search_symbols)
    server.tool()(analyze_file_impact)
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RepoForge's read-only graph MCP server")
    parser.add_argument("repo_path", type=Path)
    args = parser.parse_args()
    create_server(args.repo_path).run()


if __name__ == "__main__":
    main()
