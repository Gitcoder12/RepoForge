from repoforge.intelligence.geb import GEBLens, analyze_dependency_graph


def test_empty_graph_is_explicitly_limited():
    report = analyze_dependency_graph({})
    assert report.node_count == 0
    assert any(
        item.code == "empty_graph" and item.lens == GEBLens.GODEL
        for item in report.findings
    )


def test_dependency_cycle_is_detected():
    report = analyze_dependency_graph({"a": ["b"], "b": ["a"]})
    assert report.has_cycles
    assert any(item.code == "dependency_cycle" for item in report.findings)


def test_acyclic_shared_dependency_is_not_a_cycle():
    report = analyze_dependency_graph(
        {
            "root": ["left", "right"],
            "left": ["base"],
            "right": ["base"],
            "base": [],
        }
    )
    assert not report.has_cycles


def test_high_fan_in_is_a_review_signal():
    report = analyze_dependency_graph(
        {
            "a": ["core"],
            "b": ["core"],
            "c": ["core"],
            "d": ["core"],
            "e": ["core"],
        }
    )
    finding = next(item for item in report.findings if item.code == "high_fan_in")
    assert finding.nodes == ("core",)
