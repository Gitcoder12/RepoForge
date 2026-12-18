"""Extensible functional taxonomy for repository modules and events."""
from __future__ import annotations

import re
from dataclasses import dataclass, field


CATEGORIES = {
    "architecture": "Architecture & Design",
    "security": "Security & Trust",
    "quality": "Code Quality",
    "testing": "Testing & Verification",
    "repair": "Repair & Maintenance",
    "performance": "Performance & Reliability",
    "dependencies": "Dependencies & Supply Chain",
    "research": "Research & Experiments",
    "models": "Models & Evaluation",
    "governance": "Governance & Policy",
    "data": "Data & Knowledge",
    "geospatial": "Geospatial & Infrastructure",
    "operations": "Operations & Observability",
    "release": "Build & Release",
    "documentation": "Documentation & Learning",
    "integration": "Integrations & APIs",
    "product": "Product & User Experience",
    "collaboration": "Issues & Collaboration",
    "other": "Other / Unclassified",
}

_SLUG = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def normalize_category(value: str) -> str:
    """Normalize a category key; custom categories remain supported."""
    if not isinstance(value, str):
        raise ValueError("category must be a string")
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().casefold()).strip("-")
    if not _SLUG.fullmatch(slug):
        raise ValueError("category must normalize to a non-empty slug of at most 64 characters")
    return slug


def category_label(category: str) -> str:
    key = normalize_category(category)
    return CATEGORIES.get(key, key.replace("-", " ").title())


@dataclass(frozen=True)
class ModuleDescriptor:
    module_id: str
    name: str
    category: str
    description: str = ""
    status: str = "implemented"
    tags: tuple[str, ...] = field(default_factory=tuple)
    entrypoints: tuple[str, ...] = field(default_factory=tuple)
    evidence_refs: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if (
            not isinstance(self.module_id, str)
            or not self.module_id.strip()
            or not isinstance(self.name, str)
            or not self.name.strip()
        ):
            raise ValueError("module_id and name are required")
        object.__setattr__(self, "category", normalize_category(self.category))
        if self.status not in {
            "implemented",
            "experimental",
            "proposed",
            "deprecated",
            "unknown",
        }:
            raise ValueError("unsupported module status")
