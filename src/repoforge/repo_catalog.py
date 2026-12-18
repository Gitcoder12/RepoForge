"""Category/name-only repository catalogue; never indexes repository files."""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable

TOPIC_CATEGORIES = {
    "machine-learning": "AI / Machine Learning",
    "deep-learning": "AI / Machine Learning",
    "artificial-intelligence": "AI / Machine Learning",
    "llm": "AI / Machine Learning",
    "nlp": "AI / Machine Learning",
    "computer-vision": "AI / Machine Learning",
    "data-science": "Data Engineering & Science",
    "data-engineering": "Data Engineering & Science",
    "analytics": "Data Engineering & Science",
    "database": "Databases & Storage",
    "sql": "Databases & Storage",
    "nosql": "Databases & Storage",
    "security": "Security",
    "cybersecurity": "Security",
    "devsecops": "Security",
    "developer-tools": "Developer Tools",
    "devtools": "Developer Tools",
    "cli": "Developer Tools",
    "api": "APIs & Integrations",
    "rest-api": "APIs & Integrations",
    "graphql": "APIs & Integrations",
    "web": "Web Applications",
    "frontend": "Web Applications",
    "react": "Web Applications",
    "backend": "Backend Services",
    "microservices": "Backend Services",
    "server": "Backend Services",
    "mobile": "Mobile Applications",
    "android": "Mobile Applications",
    "ios": "Mobile Applications",
    "cloud": "Cloud & DevOps",
    "devops": "Cloud & DevOps",
    "kubernetes": "Cloud & DevOps",
    "docker": "Cloud & DevOps",
    "automation": "Automation & Agents",
    "agents": "Automation & Agents",
    "robotics": "Robotics & Embedded",
    "embedded": "Robotics & Embedded",
    "iot": "Robotics & Embedded",
    "game-development": "Games & Simulation",
    "games": "Games & Simulation",
    "simulation": "Games & Simulation",
    "graphics": "Graphics & Creative Tools",
    "animation": "Graphics & Creative Tools",
    "education": "Education & Learning",
    "tutorial": "Education & Learning",
    "research": "Research",
    "geospatial": "Maps & Geospatial",
    "gis": "Maps & Geospatial",
    "mapping": "Maps & Geospatial",
    "finance": "Finance & Economics",
    "blockchain": "Finance & Economics",
    "documentation": "Documentation & Knowledge",
    "wiki": "Documentation & Knowledge",
    "testing": "Testing & Quality",
    "qa": "Testing & Quality",
    "compiler": "Languages & Compilers",
    "programming-language": "Languages & Compilers",
}


def repository_categories(record: dict[str, Any]) -> list[str]:
    """Infer broad repository types from GitHub topics and primary language."""
    raw_topics = record.get("topics", [])
    topics = {value.casefold() for value in raw_topics if isinstance(value, str)}
    language = str(record.get("language") or "").casefold()
    categories = {TOPIC_CATEGORIES[topic] for topic in topics if topic in TOPIC_CATEGORIES}
    language_categories = {
        "python": "Python Projects",
        "jupyter notebook": "Data Engineering & Science",
        "javascript": "Web Applications",
        "typescript": "Web Applications",
        "html": "Web Applications",
        "css": "Web Applications",
        "rust": "Systems & Infrastructure",
        "go": "Systems & Infrastructure",
        "c": "Systems & Infrastructure",
        "c++": "Systems & Infrastructure",
        "java": "Enterprise & JVM",
        "kotlin": "Enterprise & JVM",
        "c#": "Enterprise & .NET",
        "f#": "Enterprise & .NET",
        "swift": "Mobile Applications",
        "objective-c": "Mobile Applications",
        "dart": "Mobile Applications",
        "ruby": "Web Applications",
        "php": "Web Applications",
        "shell": "Automation & Agents",
        "powershell": "Automation & Agents",
        "sql": "Databases & Storage",
    }
    if language in language_categories:
        categories.add(language_categories[language])
    return sorted(categories or {"Other"})


def build_name_catalog(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Return category -> unique repository display names only."""
    grouped: dict[str, set[str]] = defaultdict(set)
    for row in records:
        if not isinstance(row, dict):
            continue
        name = row.get("name")
        if isinstance(name, str) and name.strip():
            for category in repository_categories(row):
                grouped[category].add(name.strip())
    categories = [
        {"category": category, "repositories": sorted(names, key=str.casefold)}
        for category, names in sorted(grouped.items(), key=lambda item: item[0].casefold())
    ]
    return {
        "categories": categories,
        "repository_count": len({name for names in grouped.values() for name in names}),
        "category_count": len(categories),
        "content_scope": "repository names and category labels only; no source files, paths, or file contents",
    }


def discover_name_catalog(
    query: str,
    discover: Callable[..., dict[str, Any]],
    *,
    exclude_owners: tuple[str, ...] = ("Gitcoder12",),
    **limits: Any,
) -> dict[str, Any]:
    """Build a global public-repository catalogue, excluding private, archived and owner repos."""
    result = discover(query, **limits)
    raw_records = result.get("repositories", [])
    records = []
    excluded_owners = {owner.casefold() for owner in exclude_owners}
    if isinstance(raw_records, list):
        for row in raw_records:
            if not isinstance(row, dict):
                continue
            owner = str(row.get("owner") or "").casefold()
            if owner in excluded_owners:
                continue
            if row.get("private") is True or str(row.get("visibility") or "").casefold() == "private":
                continue
            if row.get("archived") is True:
                continue
            # The default global query is public-only. If visibility is unknown,
            # retain only rows whose source explicitly marked them public.
            if row.get("private") is None and str(row.get("visibility") or "").casefold() != "public":
                continue
            records.append(row)
    catalog = build_name_catalog(records)
    catalog.update(
        {
            "query": query,
            "scope": "global_public_github_repositories",
            "excluded_owners": sorted(excluded_owners),
            "excluded_private": True,
            "excluded_archived": True,
            "partial": bool(result.get("partial", True)),
            "source": result.get("source", "GitHub repository search"),
            "source_total": result.get("total_count_reported", result.get("total_count")),
            "returned_count": result.get("returned_count", len(records) if isinstance(records, list) else 0),
            "pages_fetched": result.get("pages_fetched"),
        }
    )
    return catalog
