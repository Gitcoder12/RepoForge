"""RepoFeed — Categorized GitHub repository discovery and Markdown catalogue.

Mirrors ARK's research-feed design for software repositories:
- Collects complete repository lists for configured GitHub owners (every repo,
  from tiny single-file experiments to large multi-language codebases).
- Optionally collects bounded public GitHub search slices across domain
  categories, explicitly marked ``partial`` because GitHub hosts hundreds of
  millions of repositories and caps search results per query.
- Categorizes every repository deterministically and writes both structured
  JSON (``data/repo_feed.json``) and a human-scannable categorized Markdown
  catalogue (``docs/repo-feed.md``) with clickable HTTPS links.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from repoforge.repo_inventory import (
    RepositoryDiscoveryError,
    discover_github_repositories,
    discover_owner_repositories,
)

REPO_FEED_SCHEMA_VERSION = 1

CATEGORY_ORDER: tuple[str, ...] = (
    "AI, Agents & ML",
    "Databases & Data Engineering",
    "Developer Tools & Infrastructure",
    "Education & Learning",
    "Games & Entertainment",
    "Graphics, Design & Media",
    "Mobile & Desktop Apps",
    "Operating Systems & Networking",
    "Programming Languages & Compilers",
    "Robotics & Hardware",
    "Science & Research",
    "Security & Privacy",
    "Web Development",
    "Emulators & Retro Systems",
    "General & Other",
)

# Deterministic keyword rules evaluated in priority order on lowercased
# name + description + topics + language.
_CATEGORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Emulators & Retro Systems",
        (
            "emulator",
            "emulation",
            "chip8",
            "chip-8",
            "emu-ops",
            "libretro",
            "retroarch",
            "pokemon",
            "poke-switch",
            "gameboy",
            "snes",
            "ps2",
            "ps3",
            "dreamcast",
            "dolphin",
        ),
    ),
    (
        "Security & Privacy",
        (
            "security",
            "cyber",
            "attack",
            "intrusion",
            "threat",
            "malware",
            "vuln",
            "pentest",
            "firewall",
            "civicshield",
            "safe-break",
            "scan-slash",
            "flare-hunt",
            "cryspike",
            "defensive",
            "siem",
            "soc",
        ),
    ),
    (
        "Robotics & Hardware",
        (
            "robot",
            "pcb",
            "hardware",
            "firmware",
            "embedded",
            "3d print",
            "drone",
            "fpga",
            "data-center",
            "space-frame",
            "neura-mapper",
            "hydro",
            "thermal",
            "cooling",
            "chaos-control",
            "overdrive",
        ),
    ),
    (
        "Education & Learning",
        (
            "-mastery",
            "mastery",
            "neetcode",
            "leetcode",
            "colab",
            "practice",
            "tutorial",
            "notes",
            "course",
            "cheatsheet",
            "archive",
            "roadmap",
            "interview",
        ),
    ),
    (
        "AI, Agents & ML",
        (
            "llm",
            "ai",
            "agent",
            "alignment",
            "prompt",
            "vllm",
            "ollama",
            "dspy",
            "ml",
            "machine learning",
            "deep learning",
            "neural",
            "transformer",
            "rag",
            "token",
            "asimov",
            "eval",
            "benchmark",
            "inference",
            "langfix",
            "truthstream",
            "onto-sieve",
            "progenerator",
        ),
    ),
    (
        "Developer Tools & Infrastructure",
        (
            "repoforge",
            "cli",
            "devops",
            "ci/cd",
            "docker",
            "kubernetes",
            "terraform",
            "git",
            "linter",
            "formatter",
            "compiler",
            "sdk",
            "framework",
            "pipeline",
            "automation",
            "commander",
            "pipe-web",
            "version-archive",
            "manual-power",
        ),
    ),
    (
        "Web Development",
        (
            "web",
            "react",
            "nextjs",
            "frontend",
            "dashboard",
            "map",
            "shortener",
            "game",
            "html",
            "css",
            "app",
            "tracker",
            "analyzer",
            "pulse",
            "brightscope",
            "rapidaid",
            "ember",
            "deepmap",
            "lorezone",
            "resonance",
            "websword",
            "moledrop",
            "projectxp",
        ),
    ),
)

# Bounded public GitHub search queries spanning small, medium, and large repos.
DEFAULT_PUBLIC_QUERIES: tuple[tuple[str, str], ...] = (
    ("AI, Agents & ML", "is:public archived:false topic:artificial-intelligence"),
    ("Databases & Data Engineering", "is:public archived:false topic:database"),
    ("Developer Tools & Infrastructure", "is:public archived:false topic:developer-tools"),
    ("Education & Learning", "is:public archived:false topic:education"),
    ("Games & Entertainment", "is:public archived:false topic:game"),
    ("Graphics, Design & Media", "is:public archived:false topic:graphics"),
    ("Mobile & Desktop Apps", "is:public archived:false topic:mobile"),
    ("Operating Systems & Networking", "is:public archived:false topic:operating-system"),
    ("Programming Languages & Compilers", "is:public archived:false topic:programming-language"),
    ("Robotics & Hardware", "is:public archived:false topic:robotics"),
    ("Science & Research", "is:public archived:false topic:science"),
    ("Security & Privacy", "is:public archived:false topic:security"),
    ("Web Development", "is:public archived:false topic:web"),
    ("Emulators & Retro Systems", "is:public archived:false topic:emulator"),
)


def classify_size_tier(size_kb: int | None) -> str:
    """Classify a repository's reported GitHub size (KB) into a readable tier."""
    if size_kb is None or isinstance(size_kb, bool) or size_kb < 0:
        return "unknown"
    if size_kb < 100:
        return "tiny"
    if size_kb < 1_024:
        return "small"
    if size_kb < 10_240:
        return "medium"
    return "large"


def _format_size(size_kb: int | None) -> str:
    if size_kb is None or isinstance(size_kb, bool) or size_kb < 0:
        return "n/a"
    if size_kb < 1_024:
        return f"{size_kb} KB"
    return f"{size_kb / 1024:.1f} MB"


def classify_repository(record: dict[str, Any], *, category_hint: str | None = None) -> str:
    """Assign a deterministic RepoFeed category from repo metadata."""
    name = str(record.get("name") or "").lower()
    desc = str(record.get("description") or "").lower()
    topics = " ".join(str(t).lower() for t in (record.get("topics") or []))
    haystack = f" {name} {desc} {topics} "

    for category, keywords in _CATEGORY_RULES:
        for kw in keywords:
            if len(kw) <= 3 and kw.isalpha():
                if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", haystack):
                    return category
            elif kw in haystack:
                return category

    if category_hint in CATEGORY_ORDER:
        return category_hint
    return "General & Other"


_UNSAFE_MD_URL_RE = re.compile(r"[\s()<>\"'`\x00-\x1f]")
_SAFE_FULL_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")


def _safe_md_cell(text: str, *, limit: int = 120) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").replace("|", "/")).strip()
    if len(cleaned) > limit:
        return cleaned[: limit - 1].rstrip() + "…"
    return cleaned


def _safe_md_link_label(text: str, *, limit: int = 80) -> str:
    cleaned = _safe_md_cell(text, limit=limit)
    return cleaned.replace("[", "\\[").replace("]", "\\]")


def _normalize_https_url(record: dict[str, Any]) -> str:
    from urllib.parse import urlparse

    url = str(record.get("html_url") or "").strip()
    if url and not _UNSAFE_MD_URL_RE.search(url):
        parsed = urlparse(url)
        if parsed.scheme == "https" and parsed.netloc:
            return url
    full_name = str(record.get("full_name") or record.get("key") or "").strip()
    if full_name and _SAFE_FULL_NAME_RE.match(full_name):
        return f"https://github.com/{full_name}"
    return ""


def collect_repo_feed(
    *,
    owners: list[str] | tuple[str, ...] = (),
    public_queries: list[tuple[str, str]] | tuple[tuple[str, str], ...] = (),
    token: str | None = None,
    owner_max_pages: int = 10,
    public_max_pages: int = 1,
    per_page: int = 100,
    public_per_page: int = 25,
    timeout: float = 15.0,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Collect, deduplicate, and categorize repositories from GitHub APIs.

    Never clones repositories, never executes repository code, and never stores
    tokens in the returned payload.
    """
    timestamp = (
        (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
    )
    repos_by_key: dict[str, dict[str, Any]] = {}
    sources: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for raw_owner in owners:
        owner = raw_owner.strip()
        if not owner:
            continue
        try:
            result = discover_owner_repositories(
                owner,
                token=token,
                timeout=timeout,
                max_pages=owner_max_pages,
                per_page=per_page,
                now=now,
            )
        except (RepositoryDiscoveryError, ValueError) as exc:
            errors.append({"source": f"owner:{owner}", "error": str(exc)})
            continue

        sources.append(
            {
                "kind": "owner",
                "target": owner,
                "returned_count": result["returned_count"],
                "pages_fetched": result["pages_fetched"],
                "partial": result["partial"],
            }
        )
        for row in result["repositories"]:
            if row.get("private") is True or row.get("archived") is True:
                continue
            if str(row.get("visibility") or "public").casefold() != "public":
                continue
            enriched = _enrich_feed_record(row, feed_scope="owner", category_hint=None)
            repos_by_key[enriched["key"]] = enriched

    for category_hint, query in public_queries:
        try:
            result = discover_github_repositories(
                query,
                token=token,
                timeout=timeout,
                max_pages=public_max_pages,
                per_page=public_per_page,
                now=now,
            )
        except (RepositoryDiscoveryError, ValueError) as exc:
            errors.append({"source": f"search:{category_hint}", "error": str(exc)})
            continue

        sources.append(
            {
                "kind": "public-search",
                "category": category_hint,
                "query": query,
                "returned_count": result["returned_count"],
                "total_count_reported": result["total_count_reported"],
                "pages_fetched": result["pages_fetched"],
                "partial": result["partial"],
            }
        )
        for row in result["repositories"]:
            if row.get("private") is True or row.get("archived") is True:
                continue
            if str(row.get("visibility") or "public").casefold() != "public":
                continue
            key = row["key"]
            if key in repos_by_key:
                # Keep owner scope priority when a user's own repo also appears in search.
                existing = repos_by_key[key]
                seen_sources = sorted(set(existing.get("feed_sources", [])) | {row["source"]})
                existing["feed_sources"] = seen_sources
                continue
            enriched = _enrich_feed_record(row, feed_scope="public", category_hint=category_hint)
            repos_by_key[key] = enriched

    repositories = sorted(
        repos_by_key.values(),
        key=lambda r: (
            CATEGORY_ORDER.index(r["category"])
            if r["category"] in CATEGORY_ORDER
            else len(CATEGORY_ORDER),
            r["full_name"].casefold(),
        ),
    )

    category_counts: dict[str, int] = {cat: 0 for cat in CATEGORY_ORDER}
    size_tier_counts: dict[str, int] = {
        "tiny": 0,
        "small": 0,
        "medium": 0,
        "large": 0,
        "unknown": 0,
    }
    for row in repositories:
        category_counts[row["category"]] = category_counts.get(row["category"], 0) + 1
        tier = row["size_tier"]
        size_tier_counts[tier] = size_tier_counts.get(tier, 0) + 1

    owner_count = sum(1 for r in repositories if r["feed_scope"] == "owner")
    public_count = sum(1 for r in repositories if r["feed_scope"] == "public")
    any_partial = any(s.get("partial") is True for s in sources)

    return {
        "schema_version": REPO_FEED_SCHEMA_VERSION,
        "generated_at": timestamp,
        "owners": [o.strip() for o in owners if o.strip()],
        "total_repositories": len(repositories),
        "owner_repositories": owner_count,
        "public_repositories": public_count,
        "partial": any_partial,
        "category_counts": {k: v for k, v in category_counts.items() if v > 0},
        "size_tier_counts": size_tier_counts,
        "sources": sources,
        "errors": errors,
        "repositories": repositories,
    }


def _enrich_feed_record(
    row: dict[str, Any], *, feed_scope: str, category_hint: str | None
) -> dict[str, Any]:
    size_kb = row.get("size_kb")
    return {
        **row,
        "html_url": _normalize_https_url(row),
        "category": classify_repository(row, category_hint=category_hint),
        "size_tier": classify_size_tier(size_kb if isinstance(size_kb, int) else None),
        "feed_scope": feed_scope,
        "feed_sources": [row.get("source", "github")],
    }


def render_repo_feed_markdown(payload: dict[str, Any]) -> str:
    """Render a categorized Markdown catalogue with clickable GitHub links."""
    repos = payload.get("repositories", [])
    generated_at = payload.get("generated_at", "unknown")
    owners = payload.get("owners", [])
    owner_count = payload.get("owner_repositories", 0)
    public_count = payload.get("public_repositories", 0)
    partial = payload.get("partial", False)
    size_counts = payload.get("size_tier_counts", {})

    lines: list[str] = [
        "# RepoForge Global GitHub RepoFeed",
        "",
        f"_Generated at `{generated_at}` | Total unique repositories: **{len(repos)}** "
        f"(Public repositories: **{public_count}**, "
        f"optional public-owner additions: **{owner_count}**)_",
        "",
        "## Coverage & Provenance Note",
        "",
    ]
    if owners:
        owner_list = ", ".join(f"`{o}`" for o in owners)
        lines.append(
            f"- **Owner inventories ({owner_list}):** Complete paginated listing via GitHub's "
            "`/users/{owner}/repos` API (includes tiny, small, medium, and large repos)."
        )
    if public_count > 0 or partial:
        lines.append(
            "- **Global public discovery:** Read-only GitHub Search API slices across technology "
            "categories. Private and archived repositories are excluded. This is a broad discovery "
            "sample, not a complete mirror of GitHub; Search API result and rate limits apply. "
            'Use `repoforge repos "QUERY"` for focused searches.'
        )
    lines.extend(
        [
            "- **Size tiers indexed:** "
            f"tiny (<100 KB): `{size_counts.get('tiny', 0)}`, "
            f"small (100 KB–1 MB): `{size_counts.get('small', 0)}`, "
            f"medium (1–10 MB): `{size_counts.get('medium', 0)}`, "
            f"large (>=10 MB): `{size_counts.get('large', 0)}`.",
            "- **Safety:** Discovery is strictly read-only. No listed repository is cloned, "
            "executed, or mutated automatically.",
            "",
            "## How to Work on Any Repo From This Feed",
            "",
            "```bash",
            "git clone <repo-url> /tmp/target-repo",
            "repoforge box import /tmp/target-repo --id <repo-id>",
            "repoforge blacksmith box:<repo-id>",
            "```",
            "",
            "## Category Summary",
            "",
            "| Category | Repositories |",
            "| --- | ---: |",
        ]
    )

    by_category: dict[str, list[dict[str, Any]]] = {}
    for row in repos:
        by_category.setdefault(row.get("category", "General & Other"), []).append(row)

    ordered_cats = [c for c in CATEGORY_ORDER if c in by_category] + sorted(
        c for c in by_category if c not in CATEGORY_ORDER
    )
    for cat in ordered_cats:
        anchor = re.sub(r"[^a-z0-9 -]", "", cat.lower()).replace(" ", "-")
        lines.append(f"| [{cat}](#{anchor}) | {len(by_category[cat])} |")

    for cat in ordered_cats:
        cat_repos = sorted(
            by_category[cat],
            key=lambda row: str(row.get("full_name") or row.get("key") or "").casefold(),
        )
        lines.extend(
            [
                "",
                f"## {cat}",
                "",
                "| Repository | Scope | Language | Size (Tier) | Stars | Flags | Description |",
                "| --- | --- | --- | --- | ---: | --- | --- |",
            ]
        )
        for row in cat_repos:
            full_name = _safe_md_link_label(
                str(row.get("full_name") or row.get("key") or ""), limit=80
            )
            url = _normalize_https_url(row)
            repo_link = f"[{full_name}]({url})" if url else full_name
            scope = "public"
            lang = _safe_md_cell(str(row.get("language") or "—"), limit=30)
            size_str = f"{_format_size(row.get('size_kb'))} ({row.get('size_tier', 'unknown')})"
            stars = row.get("stars")
            stars_str = str(stars) if isinstance(stars, int) else "—"
            flags: list[str] = []
            if row.get("fork") is True:
                flags.append("fork")
            if row.get("archived") is True:
                flags.append("archived")
            flag_str = ", ".join(flags) if flags else "—"
            desc = _safe_md_cell(str(row.get("description") or "—"), limit=110)
            row_md = (
                f"| {repo_link} | {scope} | {lang} | {size_str} "
                f"| {stars_str} | {flag_str} | {desc} |"
            )
            lines.append(row_md)

    lines.append("")
    return "\n".join(lines)


def load_repo_feed(path: str | Path) -> dict[str, Any]:
    """Load an existing RepoFeed JSON snapshot or return an empty structure."""
    target = Path(path).expanduser()
    if not target.exists():
        return {
            "schema_version": REPO_FEED_SCHEMA_VERSION,
            "generated_at": None,
            "owners": [],
            "total_repositories": 0,
            "owner_repositories": 0,
            "public_repositories": 0,
            "partial": False,
            "category_counts": {},
            "size_tier_counts": {},
            "sources": [],
            "errors": [],
            "repositories": [],
        }
    payload = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema_version") != REPO_FEED_SCHEMA_VERSION:
        raise ValueError(f"unsupported repo feed format: {target}")
    repos = payload.get("repositories")
    if not isinstance(repos, list) or not all(isinstance(r, dict) for r in repos):
        raise ValueError(f"invalid repo feed records: {target}")
    return payload


def save_repo_feed(
    json_path: str | Path, md_path: str | Path | None, payload: dict[str, Any]
) -> tuple[Path, Path | None]:
    """Atomically write RepoFeed JSON and optional categorized Markdown catalogue."""
    json_target = Path(json_path).expanduser()
    json_target.parent.mkdir(parents=True, exist_ok=True)
    tmp_json = json_target.with_name(json_target.name + ".tmp")
    tmp_json.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp_json, json_target)

    md_target: Path | None = None
    if md_path is not None:
        md_target = Path(md_path).expanduser()
        md_target.parent.mkdir(parents=True, exist_ok=True)
        tmp_md = md_target.with_name(md_target.name + ".tmp")
        tmp_md.write_text(render_repo_feed_markdown(payload), encoding="utf-8")
        os.replace(tmp_md, md_target)

    return json_target, md_target
