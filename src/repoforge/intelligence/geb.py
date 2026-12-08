"""GEB-inspired structural analysis for repository dependency graphs.

Deterministic and read-only. Accepts an already extracted module dependency
graph; it does not scan files, import target code, or modify a repository.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum


class GEBLens(StrEnum):
    GODEL = "formal_limits"
    ESCHER = "recursion_and_cycles"
    BACH = "repeated_structure_and_emergence"


@dataclass(frozen=True)
class StructureFinding:
    code: str
    lens: GEBLens
    nodes: tuple[str, ...]
    message: str
    severity: str = "review"


@dataclass(frozen=True)
class StructureReport:
    node_count: int
    edge_count: int
    findings: tuple[StructureFinding, ...]

    @property
    def has_cycles(self) -> bool:
        return any(item.code == "dependency_cycle" for item in self.findings)


def analyze_dependency_graph(
    graph: Mapping[str, Iterable[str]],
) -> StructureReport:
    """Analyze a directed dependency graph without executing repository code."""
    normalized = {
        str(node): tuple(dict.fromkeys(map(str, edges)))
        for node, edges in graph.items()
    }
    all_nodes = set(normalized)
    for edges in normalized.values():
        all_nodes.update(edges)
    for node in all_nodes:
        normalized.setdefault(node, ())

    findings: list[StructureFinding] = []
    edge_count = sum(len(edges) for edges in normalized.values())
    state: dict[str, int] = {}
    stack: list[str] = []
    reported_cycles: set[tuple[str, ...]] = set()

    def visit(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for child in normalized[node]:
            if state.get(child, 0) == 0:
                visit(child)
            elif state.get(child) == 1:
                start = stack.index(child)
                cycle = tuple(stack[start:] + [child])
                core = cycle[:-1]
                rotations = [core[i:] + core[:i] for i in range(len(core))]
                canonical = min(rotations)
                if canonical not in reported_cycles:
                    reported_cycles.add(canonical)
                    findings.append(
                        StructureFinding(
                            "dependency_cycle",
                            GEBLens.ESCHER,
                            cycle,
                            "Dependency cycle found; inspect whether it is intentional "
                            "and safely bounded.",
                        )
                    )
        stack.pop()
        state[node] = 2

    for node in sorted(normalized):
        if state.get(node, 0) == 0:
            visit(node)

    incoming = {node: 0 for node in normalized}
    for edges in normalized.values():
        for child in edges:
            incoming[child] += 1
    for node, count in sorted(incoming.items()):
        if count >= 5:
            findings.append(
                StructureFinding(
                    "high_fan_in",
                    GEBLens.BACH,
                    (node,),
                    f"Node has {count} incoming dependencies; review coupling and change impact.",
                )
            )

    if not graph:
        findings.append(
            StructureFinding(
                "empty_graph",
                GEBLens.GODEL,
                (),
                "No dependency graph was supplied; no structural conclusion can be drawn.",
            )
        )

    return StructureReport(len(normalized), edge_count, tuple(findings))
