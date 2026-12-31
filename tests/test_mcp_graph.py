from pathlib import Path

import pytest

from repoforge.mcp_graph import graph_search, graph_summary


def test_graph_summary_is_read_only_and_reports_existing_graph(tmp_path: Path):
    source = tmp_path / "sample.py"
    source.write_text("def important_symbol():\n    return 1\n", encoding="utf-8")
    before = source.read_bytes()

    result = graph_summary(tmp_path)

    assert result["summary"]["total_files"] == 1
    assert source.read_bytes() == before


def test_graph_search_validates_query_and_bounds(tmp_path: Path):
    (tmp_path / "sample.py").write_text("def important_symbol():\n    return 1\n", encoding="utf-8")
    assert graph_search(tmp_path, "important")["matches"][0]["symbols"] == ["important_symbol"]
    with pytest.raises(ValueError):
        graph_search(tmp_path, " ")
    with pytest.raises(ValueError):
        graph_search(tmp_path, "x", max_results=201)
