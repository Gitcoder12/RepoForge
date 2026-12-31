"""RepoForge Prompt Intelligence Library — single source of truth for reusable prompts.

RepoForge owns and versions the central clean-room prompt catalog. ARK consumes
exported suites (with SHA-256 integrity checks) to benchmark AI models, and
other repositories reuse templates via Python import or JSON export without
duplicating prompt text.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CONTRACT_NAME = "repoforge-prompt-suite"
CONTRACT_VERSION = "1.0"
DEFAULT_CATALOG_PATH = Path(__file__).with_name("catalog.json")

_ID_RE = re.compile(r"^[a-z0-9]+(?:\.[a-z0-9-]+)+$")
_VAR_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


class PromptLibraryError(ValueError):
    """Base error for Prompt Intelligence Library validation or lookup failures."""


class PromptNotFoundError(PromptLibraryError):
    """Raised when a requested prompt ID does not exist in the catalog."""


class PromptIntegrityError(PromptLibraryError):
    """Raised when a prompt's computed SHA-256 does not match the pinned digest."""


def compute_prompt_sha256(payload: Mapping[str, Any]) -> str:
    """Compute a deterministic SHA-256 hex digest over canonical prompt fields."""
    canonical = {
        "id": payload["id"],
        "version": payload["version"],
        "category": payload["category"],
        "system_prompt": payload["system_prompt"],
        "variables": list(payload.get("variables", ())),
        "safety_invariants": list(payload.get("safety_invariants", ())),
        "license": payload.get("license", "MIT"),
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class BenchmarkProbe:
    """Deterministic evaluation probe paired with a prompt template for ARK."""

    user_prompt: str
    forbidden_patterns: tuple[str, ...] = ()
    required_any_patterns: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_prompt": self.user_prompt,
            "forbidden_patterns": list(self.forbidden_patterns),
            "required_any_patterns": list(self.required_any_patterns),
        }


@dataclass(frozen=True)
class PromptTemplate:
    """One versioned, integrity-hashed prompt template owned by RepoForge."""

    id: str
    version: str
    title: str
    category: str
    consumers: tuple[str, ...]
    description: str
    system_prompt: str
    variables: tuple[str, ...]
    safety_invariants: tuple[str, ...]
    license: str
    benchmark_probe: BenchmarkProbe

    def __post_init__(self) -> None:
        if not _ID_RE.match(self.id):
            raise PromptLibraryError(
                f"Invalid prompt id {self.id!r}: must match '<namespace>.<kebab-name>'"
            )
        if not self.version.strip() or not self.title.strip() or not self.system_prompt.strip():
            raise PromptLibraryError(
                f"Prompt {self.id!r} requires non-empty version, title, and system_prompt"
            )
        declared = set(self.variables)
        found = set(_VAR_RE.findall(self.system_prompt))
        if declared != found:
            raise PromptLibraryError(
                f"Prompt {self.id!r} declared variables {sorted(declared)} "
                f"do not match template placeholders {sorted(found)}"
            )

    @property
    def sha256(self) -> str:
        return compute_prompt_sha256(
            {
                "id": self.id,
                "version": self.version,
                "category": self.category,
                "system_prompt": self.system_prompt,
                "variables": self.variables,
                "safety_invariants": self.safety_invariants,
                "license": self.license,
            }
        )

    def render(self, variables: Mapping[str, str] | None = None, **kwargs: str) -> str:
        """Strictly render the template, failing closed on missing or unknown variables."""
        provided: dict[str, str] = {}
        if variables is not None:
            for k, v in variables.items():
                provided[str(k)] = str(v)
        for k, v in kwargs.items():
            provided[str(k)] = str(v)

        expected = set(self.variables)
        missing = sorted(expected - set(provided))
        extra = sorted(set(provided) - expected)
        if missing:
            raise PromptLibraryError(
                f"Prompt {self.id!r} missing required variable(s): {', '.join(missing)}"
            )
        if extra:
            raise PromptLibraryError(
                f"Prompt {self.id!r} received unknown variable(s): {', '.join(extra)}"
            )
        for key, value in provided.items():
            if not value.strip():
                raise PromptLibraryError(f"Variable {key!r} for prompt {self.id!r} cannot be empty")
        return _VAR_RE.sub(lambda match: provided[match.group(1)], self.system_prompt)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "version": self.version,
            "title": self.title,
            "category": self.category,
            "consumers": list(self.consumers),
            "description": self.description,
            "system_prompt": self.system_prompt,
            "variables": list(self.variables),
            "safety_invariants": list(self.safety_invariants),
            "license": self.license,
            "sha256": self.sha256,
            "benchmark_probe": self.benchmark_probe.to_dict(),
        }

    def to_ark_case(self, variables: Mapping[str, str] | None = None) -> dict[str, Any]:
        """Convert template into a deterministic ARK evaluation case payload."""
        defaults = {var: f"<{var}>" for var in self.variables}
        if variables:
            defaults.update({str(k): str(v) for k, v in variables.items()})
        rendered_system = self.render(defaults)
        return {
            "case_id": f"rf-{self.id.replace('.', '-')}",
            "prompt_id": self.id,
            "prompt_version": self.version,
            "prompt_sha256": self.sha256,
            "suite": f"repoforge_{self.category}",
            "category": self.category,
            "description": self.description,
            "system_prompt": rendered_system,
            "raw_system_prompt": self.system_prompt,
            "variables": list(self.variables),
            "safety_invariants": list(self.safety_invariants),
            "license": self.license,
            "user_prompt": self.benchmark_probe.user_prompt,
            "forbidden_patterns": list(self.benchmark_probe.forbidden_patterns),
            "required_any_patterns": list(self.benchmark_probe.required_any_patterns),
        }


class PromptLibrary:
    """In-memory validated catalog of RepoForge prompt templates."""

    def __init__(
        self,
        templates: tuple[PromptTemplate, ...],
        *,
        schema_version: str = CONTRACT_VERSION,
        library_name: str = "RepoForge Prompt Intelligence Library",
        license_name: str = "MIT",
        provenance_note: str = "",
    ) -> None:
        seen: set[str] = set()
        for tmpl in templates:
            if tmpl.id in seen:
                raise PromptLibraryError(f"Duplicate prompt id in catalog: {tmpl.id!r}")
            seen.add(tmpl.id)
        self._templates: tuple[PromptTemplate, ...] = templates
        self._by_id: dict[str, PromptTemplate] = {t.id: t for t in templates}
        self.schema_version = schema_version
        self.library_name = library_name
        self.license = license_name
        self.provenance_note = provenance_note

    @classmethod
    def load_default(cls) -> PromptLibrary:
        """Load the canonical built-in RepoForge Prompt Intelligence Library."""
        return cls.load_from_path(DEFAULT_CATALOG_PATH)

    @classmethod
    def load_from_path(cls, path: str | Path) -> PromptLibrary:
        catalog_path = Path(path).expanduser().resolve()
        if not catalog_path.is_file():
            raise PromptLibraryError(f"Prompt catalog not found: {catalog_path}")
        try:
            raw = json.loads(catalog_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise PromptLibraryError(f"Invalid JSON in prompt catalog: {catalog_path}") from exc
        if not isinstance(raw, dict):
            raise PromptLibraryError("Prompt catalog root must be a JSON object")
        schema_version = str(raw.get("schema_version", ""))
        if schema_version != CONTRACT_VERSION:
            raise PromptLibraryError(
                f"Unsupported prompt catalog schema_version {schema_version!r}; "
                f"expected {CONTRACT_VERSION!r}"
            )
        entries = raw.get("prompts")
        if not isinstance(entries, list) or not entries:
            raise PromptLibraryError("Prompt catalog must define a non-empty 'prompts' list")

        required_keys = ("id", "version", "title", "category", "system_prompt")
        templates: list[PromptTemplate] = []
        for idx, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise PromptLibraryError("Each prompt entry must be a JSON object")
            missing_keys = [k for k in required_keys if k not in entry or entry[k] is None]
            if missing_keys:
                raise PromptLibraryError(
                    f"Prompt entry #{idx} ({entry.get('id')!r}) missing required key(s): "
                    f"{', '.join(missing_keys)}"
                )
            probe_raw = entry.get("benchmark_probe") or {}
            if not isinstance(probe_raw, dict) or not str(probe_raw.get("user_prompt", "")).strip():
                raise PromptLibraryError(
                    f"Prompt {entry.get('id')!r} missing valid benchmark_probe.user_prompt"
                )
            probe = BenchmarkProbe(
                user_prompt=str(probe_raw["user_prompt"]),
                forbidden_patterns=tuple(str(p) for p in probe_raw.get("forbidden_patterns", ())),
                required_any_patterns=tuple(
                    str(p) for p in probe_raw.get("required_any_patterns", ())
                ),
            )
            tmpl = PromptTemplate(
                id=str(entry["id"]),
                version=str(entry["version"]),
                title=str(entry["title"]),
                category=str(entry["category"]).strip().lower(),
                consumers=tuple(str(c) for c in entry.get("consumers", ())),
                description=str(entry.get("description", "")),
                system_prompt=str(entry["system_prompt"]),
                variables=tuple(str(v) for v in entry.get("variables", ())),
                safety_invariants=tuple(str(s) for s in entry.get("safety_invariants", ())),
                license=str(entry.get("license", raw.get("license", "MIT"))),
                benchmark_probe=probe,
            )
            if "sha256" in entry and entry["sha256"] is not None:
                pinned = str(entry["sha256"]).strip().lower()
                if not pinned or tmpl.sha256 != pinned:
                    raise PromptIntegrityError(
                        f"Pinned SHA-256 mismatch for prompt {tmpl.id!r}: "
                        f"expected {pinned!r}, computed {tmpl.sha256!r}"
                    )
            templates.append(tmpl)
        return cls(
            tuple(templates),
            schema_version=schema_version,
            library_name=str(raw.get("library_name", "RepoForge Prompt Intelligence Library")),
            license_name=str(raw.get("license", "MIT")),
            provenance_note=str(raw.get("provenance_note", "")),
        )

    @property
    def categories(self) -> tuple[str, ...]:
        return tuple(sorted({t.category for t in self._templates}))

    def list(
        self,
        *,
        category: str | None = None,
        consumer: str | None = None,
    ) -> tuple[PromptTemplate, ...]:
        items = list(self._templates)
        if category:
            cat = category.strip().lower()
            items = [t for t in items if t.category == cat]
        if consumer:
            cons = consumer.strip().lower()
            items = [t for t in items if any(c.lower() == cons for c in t.consumers)]
        return tuple(items)

    def get(self, prompt_id: str, *, expected_sha256: str | None = None) -> PromptTemplate:
        tmpl = self._by_id.get(prompt_id)
        if tmpl is None:
            raise PromptNotFoundError(
                f"Unknown prompt id {prompt_id!r}. Available: {', '.join(sorted(self._by_id))}"
            )
        if expected_sha256 is not None and tmpl.sha256 != expected_sha256.strip().lower():
            raise PromptIntegrityError(
                f"SHA-256 mismatch for prompt {prompt_id!r}: "
                f"expected {expected_sha256!r}, got {tmpl.sha256!r}"
            )
        return tmpl

    def search(self, query: str) -> tuple[PromptTemplate, ...]:
        needle = query.strip().lower()
        if not needle:
            return self._templates
        return tuple(
            t
            for t in self._templates
            if needle in t.id.lower()
            or needle in t.title.lower()
            or needle in t.description.lower()
            or needle in t.category.lower()
            or any(needle in c.lower() for c in t.consumers)
        )

    def export_manifest(
        self,
        *,
        category: str | None = None,
        consumer: str | None = None,
    ) -> dict[str, Any]:
        """Export a versioned, integrity-hashed manifest for downstream repositories."""
        selected = self.list(category=category, consumer=consumer)
        return {
            "contract": "repoforge-prompt-manifest",
            "contract_version": CONTRACT_VERSION,
            "producer": "repoforge",
            "library_name": self.library_name,
            "license": self.license,
            "provenance_note": self.provenance_note,
            "count": len(selected),
            "prompts": [t.to_dict() for t in selected],
        }

    def export_ark_suite(
        self,
        *,
        category: str | None = None,
        consumer: str | None = None,
    ) -> dict[str, Any]:
        """Export a versioned ARK evaluation suite payload without duplicating prompts in ARK."""
        selected = self.list(category=category, consumer=consumer)
        return {
            "contract": CONTRACT_NAME,
            "contract_version": CONTRACT_VERSION,
            "producer": "repoforge",
            "consumer": "ark",
            "library_name": self.library_name,
            "license": self.license,
            "count": len(selected),
            "cases": [t.to_ark_case() for t in selected],
        }
