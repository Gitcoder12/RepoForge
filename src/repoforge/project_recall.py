"""Offline project-name and purpose recall for the Gitcoder12 project family."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

SCHEMA_VERSION = 1

PROJECTS: tuple[dict[str, Any], ...] = (
    {
        "project_id": "ark-alpha",
        "display_name": "ARK Alpha",
        "repository_name": "ARK",
        "repository_url": "https://github.com/Gitcoder12/ARK",
        "summary": (
            "Research framework for evaluating autonomous AI agent alignment, reliability, "
            "goal adherence, reward hacking and safety under controlled GridWorld perturbations."
        ),
        "aliases": (
            "ARK",
            "ARK Alpha",
            "Alignment and Reliability Kit",
            "Autonomous AI Reliability Research",
            "AI Agent Safety Evaluator",
            "Agent Alignment Testbed",
            "AI Alignment Research Sandbox",
            "Goal Drift and Reward Hacking Testbed",
            "AI Safety Monitor and Evaluation Suite",
        ),
        "search_terms": (
            "autonomous agents",
            "agent behaviour evaluation",
            "goal adherence",
            "goal drift",
            "reward conflict",
            "reward hacking",
            "false goals",
            "observation noise",
            "action delay",
            "adversarial perturbations",
            "safety monitoring",
            "alignment robustness",
            "robotics simulation",
            "AI safety research",
            "model latency instrumentation",
        ),
        "remember_as": "the autonomous-agent alignment and safety-testing repository",
        "distinguish_from": (
            "not primarily software repository repair",
            "not primarily geographic route or transport mapping",
        ),
    },
    {
        "project_id": "repoforge-omega",
        "display_name": "RepoForge Omega",
        "repository_name": "RepoForge",
        "repository_url": "https://github.com/Gitcoder12/RepoForge",
        "summary": (
            "Repository engineering toolkit for codebase indexing, repository audits, test "
            "discovery, validation, model-assisted repair proposals and controlled "
            "software changes."
        ),
        "aliases": (
            "RepoForge",
            "Repo Forge",
            "RepoForge Omega",
            "Repository Engineering Forge",
            "AI Codebase Auditor",
            "AI Codebase Analysis and Repair",
            "Autonomous Repository Engineering Toolkit",
            "Repository Scanner and Test Planner",
            "AI-Powered Code Repair Platform",
            "Codebase Intelligence and Repair Toolkit",
            "Multi-Repository Engineering Toolkit",
        ),
        "search_terms": (
            "software repository",
            "codebase indexing",
            "source code structure",
            "static validation",
            "test command discovery",
            "dependency mapping",
            "safe repair proposals",
            "approved code changes",
            "branch isolated repairs",
            "repository quality audit",
            "AI software engineering agent",
            "multi repository tooling",
            "model routing",
            "AI speed routing",
            "model latency",
        ),
        "remember_as": (
            "the AI tool that inspects codebases, discovers tests and proposes "
            "controlled improvements"
        ),
        "distinguish_from": (
            "not an autonomous-agent alignment certification system",
            "not primarily a geographic infrastructure map",
        ),
    },
    {
        "project_id": "pipeweb-gamma",
        "display_name": "PipeWeb Gamma",
        "repository_name": "Pipe-Web",
        "repository_url": "https://github.com/Gitcoder12/Pipe-Web",
        "summary": (
            "Global path and movement intelligence for exploring connected networks, geographic "
            "infrastructure and transport layers, comparing candidate paths by time, distance, "
            "cost or energy, and inspecting compute and resource flows."
        ),
        "aliases": (
            "Pipe-Web",
            "Pipe Web",
            "PipeWeb",
            "PipeWeb Gamma",
            "Global Path Intelligence",
            "Global Network Flow Explorer",
            "Infrastructure Route Explorer",
            "Transport and Resource Flow Mapper",
            "Connected Network Path Explorer",
            "Global Movement Intelligence Map",
            "Compute and Infrastructure Flow Map",
        ),
        "search_terms": (
            "global network map",
            "route planning",
            "route optimization",
            "path finding",
            "geographic data",
            "road networks",
            "maritime shipping",
            "rail infrastructure",
            "pipelines",
            "digital networks",
            "transport layers",
            "network bottlenecks",
            "compute resources",
            "data flow visualization",
            "time distance cost energy comparison",
        ),
        "remember_as": "the global map and connected-network flow intelligence project",
        "distinguish_from": (
            "not an autonomous-agent alignment evaluation framework",
            "not a source-code indexing or repair tool",
        ),
    },
)

_STOP_WORDS = {"a", "an", "and", "for", "in", "of", "or", "the", "to", "with"}
_MIN_SCORE = 50


def _normalize(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def _tokens(value: str) -> set[str]:
    return {word for word in _normalize(value).split() if word not in _STOP_WORDS}


def _phrase_score(query: str, words: set[str], phrase: str, weight: int) -> int:
    normalized = _normalize(phrase)
    if not normalized:
        return 0
    if query == normalized:
        return weight
    if len(query) >= 4 and (query in normalized or normalized in query):
        return weight - 6
    phrase_words = _tokens(phrase)
    if len(words) >= 2 and words.issubset(phrase_words):
        return weight - 8
    if len(words) == 1 and len(phrase_words) == 1:
        ratio = SequenceMatcher(None, next(iter(words)), next(iter(phrase_words))).ratio()
        if ratio >= 0.84:
            return round(weight * ratio)
    return 0


def search_projects(query: str, *, limit: int = 3) -> list[dict[str, Any]]:
    """Rank projects by exact aliases first, then purpose terms and partial overlap."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10:
        raise ValueError("limit must be an integer from 1 to 10")
    normalized, words = _normalize(query), _tokens(query)
    if not normalized or not words:
        raise ValueError("query must contain at least one searchable word")

    results: list[dict[str, Any]] = []
    for project in PROJECTS:
        score = 0
        evidence: list[str] = []
        candidates = [
            ("name", project["display_name"], 100),
            *(("alias", phrase, 96) for phrase in project["aliases"]),
            *(("purpose", phrase, 86) for phrase in project["search_terms"]),
        ]
        for label, phrase, weight in candidates:
            matched = _phrase_score(normalized, words, phrase, weight)
            if matched > score:
                score, evidence = matched, [f"{label}: {phrase}"]
            elif matched and matched == score and len(evidence) < 3:
                evidence.append(f"{label}: {phrase}")

        if len(words) >= 2:
            phrase_tokens = _tokens(" ".join((*project["aliases"], *project["search_terms"])))
            coverage = len(words & phrase_tokens) / len(words)
            if coverage >= 0.60:
                partial = round(50 + 30 * coverage)
                if partial > score:
                    score, evidence = partial, ["purpose: combined keyword match"]

        if score >= _MIN_SCORE:
            results.append(
                {
                    "project_id": project["project_id"],
                    "display_name": project["display_name"],
                    "repository_name": project["repository_name"],
                    "repository_url": project["repository_url"],
                    "summary": project["summary"],
                    "remember_as": project["remember_as"],
                    "distinguish_from": list(project["distinguish_from"]),
                    "score": score,
                    "matched_on": evidence[:3],
                }
            )

    results.sort(key=lambda row: (-row["score"], row["display_name"].casefold()))
    return results[:limit]


def resolve_project(
    query: str, *, minimum_score: int = 88, margin: int = 8
) -> dict[str, Any] | None:
    """Return one confident unique match; return None when the query is ambiguous."""
    if (
        isinstance(minimum_score, bool)
        or not isinstance(minimum_score, int)
        or not 1 <= minimum_score <= 100
    ):
        raise ValueError("minimum_score must be an integer from 1 to 100")
    if isinstance(margin, bool) or not isinstance(margin, int) or margin < 0:
        raise ValueError("margin must be a non-negative integer")
    matches = search_projects(query, limit=3)
    if not matches or matches[0]["score"] < minimum_score:
        return None
    if len(matches) > 1 and matches[0]["score"] - matches[1]["score"] < margin:
        return None
    return matches[0]


def format_project_results(query: str, results: list[dict[str, Any]]) -> str:
    """Format ranked recall results for terminals and logs."""
    if not results:
        return f"No project matched {query!r}. Try a project name, capability or remembered phrase."
    lines = [f"Project recall: {query}"]
    for number, result in enumerate(results, start=1):
        label = f"{number}. {result['display_name']} ({result['repository_name']})"
        lines.extend(
            (
                f"{label} — score {result['score']}/100",
                f"   {result['repository_url']}",
                f"   Remember it as: {result['remember_as']}",
                f"   Matched: {', '.join(result['matched_on']) or 'related keywords'}",
            )
        )
    return "\n".join(lines)
