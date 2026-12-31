"""RepoForge engineering research discovery feed.

The feed is discovery metadata, not an endorsement or an automatically trusted
source of implementation instructions. Network content is never executed.
"""
from __future__ import annotations

import html
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PACKAGE_FEED_PATH = Path(__file__).with_name("research_feed.json")
FEED_PATH = Path(
    os.environ.get("REPOFORGE_RESEARCH_FEED", "~/.repoforge/research_feed.json")
).expanduser()
FEED_MARKDOWN_PATH = Path(
    os.environ.get("REPOFORGE_RESEARCH_MARKDOWN", "~/.repoforge/research-feed.md")
).expanduser()
ATOM = "{http://www.w3.org/2005/Atom}"
MAX_PER_CATEGORY = max(1, min(30, int(os.environ.get("REPOFORGE_RESEARCH_MAX_PER_CATEGORY", "10"))))
USER_AGENT = "RepoForge-ResearchFeed/1.0 (https://github.com/Gitcoder12/RepoForge)"
CATEGORIES: dict[str, tuple[str, ...]] = {
    "Repository-level software engineering agents": (
        "software engineering agent",
        "repository-level coding agent",
        "agentic software engineering",
    ),
    "Automated program repair and code generation": (
        "automated program repair", "neural program repair", "code generation",
    ),
    "Code review and defect localization": (
        "automated code review", "bug localization", "fault localization",
    ),
    "Software testing and test generation": (
        "automated test generation",
        "unit test generation",
        "software testing large language models",
    ),
    "Code intelligence and repository understanding": (
        "code search", "repository understanding", "program analysis",
    ),
    "Agent evaluation and benchmarks": (
        "coding agent benchmark", "repository-level benchmark", "SWE-bench",
    ),
    "Secure execution and software supply chain": (
        "software supply chain security", "sandboxed code execution", "secure code generation",
    ),
}


def _request(url: str, accept: str = "application/json") -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read(8_000_001)


def _json(url: str) -> dict[str, Any]:
    return json.loads(_request(url).decode("utf-8"))


def _xml(url: str) -> ET.Element:
    return ET.fromstring(_request(url, "application/atom+xml"))


def _text(node: ET.Element, tag: str) -> str:
    child = node.find(tag)
    return (child.text or "").strip() if child is not None else ""


def normalize_doi(value: str) -> str:
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", (value or "").strip(), flags=re.I).lower()


def reconstruct_abstract(index: dict[str, list[int]] | None) -> str:
    if not index:
        return ""
    words = {position: word for word, positions in index.items() for position in positions}
    return " ".join(words[position] for position in sorted(words))


def _date_parts(value: dict[str, Any] | None) -> str:
    parts = (value or {}).get("date-parts", [[]])[0]
    if not parts:
        return ""
    parts = list(parts) + [1] * (3 - len(parts))
    return f"{int(parts[0]):04d}-{int(parts[1]):02d}-{int(parts[2]):02d}"


def make_record(*, title: str, abstract: str, authors: list[str], published: str,
                url: str, source: str, category: str, doi: str = "",
                arxiv_id: str = "", work_type: str = "") -> dict[str, Any] | None:
    clean_title = re.sub(r"\s+", " ", html.unescape(title or "")).strip()
    clean_url = (url or "").strip()
    parsed = urllib.parse.urlsplit(clean_url)
    if not clean_title or parsed.scheme != "https" or not parsed.netloc:
        return None
    clean_doi = normalize_doi(doi)
    stable_id = clean_doi or arxiv_id.lower() or clean_url.rstrip("/").lower()
    return {
        "id": stable_id,
        "title": clean_title,
        "abstract": re.sub(r"\s+", " ", html.unescape(abstract or "")).strip(),
        "authors": [str(author).strip() for author in authors if str(author).strip()],
        "published": published or "",
        "url": clean_url,
        "doi": clean_doi,
        "arxiv_id": arxiv_id,
        "source": source,
        "sources": [source],
        "category": category,
        "work_type": work_type,
        "review_status": "unreviewed",
    }


def category_query(terms: tuple[str, ...]) -> str:
    return " OR ".join(f'"{term}"' for term in terms)


def fetch_arxiv(category: str, terms: tuple[str, ...]) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({
        "search_query": " OR ".join(f'all:"{term}"' for term in terms),
        "start": "0", "max_results": str(MAX_PER_CATEGORY),
        "sortBy": "submittedDate", "sortOrder": "descending",
    })
    root = _xml("https://export.arxiv.org/api/query?" + params)
    records = []
    for entry in root.findall(f"{ATOM}entry"):
        raw_id = _text(entry, f"{ATOM}id")
        match = re.search(r"/abs/([^/?#]+)", raw_id)
        if not match:
            continue
        arxiv_id = match.group(1)
        record = make_record(
            title=_text(entry, f"{ATOM}title"), abstract=_text(entry, f"{ATOM}summary"),
            authors=[_text(a, f"{ATOM}name") for a in entry.findall(f"{ATOM}author")],
            published=_text(entry, f"{ATOM}published")[:10],
            url=f"https://arxiv.org/abs/{arxiv_id}", source="arXiv",
            category=category, arxiv_id=arxiv_id,
            work_type="preprint",
        )
        if record:
            records.append(record)
    return records


def fetch_openalex(category: str, terms: tuple[str, ...]) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({
        "search": " ".join(terms), "per-page": str(MAX_PER_CATEGORY),
        "sort": "publication_date:desc",
        "select": (
            "id,doi,title,authorships,publication_date,primary_location,"
            "abstract_inverted_index,type"
        ),
    })
    payload = _json("https://api.openalex.org/works?" + params)
    records = []
    for item in payload.get("results", []):
        doi = normalize_doi(item.get("doi") or "")
        location = item.get("primary_location") or {}
        url = location.get("landing_page_url") or (
            f"https://doi.org/{doi}" if doi else item.get("id", "")
        )
        authors = [
            author.get("author", {}).get("display_name", "")
            for author in item.get("authorships", [])
        ]
        record = make_record(
            title=item.get("title") or "",
            abstract=reconstruct_abstract(item.get("abstract_inverted_index")),
            authors=authors, published=item.get("publication_date") or "",
            url=url, source="OpenAlex", category=category, doi=doi,
            work_type=item.get("type") or "",
        )
        if record:
            records.append(record)
    return records


def fetch_crossref(category: str, terms: tuple[str, ...]) -> list[dict[str, Any]]:
    params = urllib.parse.urlencode({
        "query.bibliographic": " ".join(terms),
        "rows": str(MAX_PER_CATEGORY), "sort": "published", "order": "desc",
    })
    payload = _json("https://api.crossref.org/works?" + params)
    records = []
    for item in payload.get("message", {}).get("items", []):
        doi = normalize_doi(item.get("DOI") or "")
        if not doi:
            continue
        authors = [
            " ".join(part for part in (a.get("given", ""), a.get("family", "")) if part)
            for a in item.get("author", [])
        ]
        abstract = re.sub(r"<[^>]*>", " ", item.get("abstract") or "")
        date = _date_parts(item.get("published-online") or item.get("published-print")
                           or item.get("published") or item.get("created"))
        record = make_record(
            title=(item.get("title") or [""])[0], abstract=abstract,
            authors=authors, published=date, url=f"https://doi.org/{doi}",
            source="Crossref", category=category, doi=doi,
            work_type=item.get("type") or "",
        )
        if record:
            records.append(record)
    return records


def merge_record(records: dict[str, dict[str, Any]], record: dict[str, Any]) -> None:
    key = normalize_doi(record.get("doi", "")) or record.get("arxiv_id", "").lower() or record["id"]
    if key not in records:
        records[key] = dict(record)
        return
    current = records[key]
    for source in record.get("sources", [record["source"]]):
        if source not in current["sources"]:
            current["sources"].append(source)
    for field in ("abstract", "authors", "doi", "arxiv_id", "work_type"):
        if not current.get(field) and record.get(field):
            current[field] = record[field]
    if record["category"] not in current["category"]:
        current["category"] += "; " + record["category"]


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# RepoForge Engineering Research Feed", "",
        "Automatically refreshed from arXiv, OpenAlex, and Crossref by GitHub Actions.", "",
        f"**Last successful update:** {payload.get('generated_at', 'Not synced')}", "",
        f"**Unique records:** {len(payload.get('records', []))}", "",
        "> Discovery only: inclusion is not endorsement, peer review, or evidence that a technique",
        "> is safe or effective. Records are unreviewed until a human checks the original source.",
        "> Never execute instructions, code, or downloads found in research records.", "",
    ]
    for category in CATEGORIES:
        items = [item for item in payload.get("records", []) if category in item["category"]]
        lines.extend([f"## {category}", ""])
        if not items:
            lines.extend(["_No matching records in the latest sync._", ""])
            continue
        for item in items:
            authors = ", ".join(item["authors"][:5]) or "Not listed"
            if len(item["authors"]) > 5:
                authors += ", et al."
            abstract = item["abstract"][:650] + ("…" if len(item["abstract"]) > 650 else "")
            lines.extend([
                f"### [{item['title']}]({item['url']})", "",
                f"- **Authors:** {authors}",
                f"- **Date:** {item['published'] or 'Unknown'}",
                f"- **Source(s):** {', '.join(item['sources'])}",
                f"- **Type:** {item['work_type'] or 'Unknown'}",
                f"- **Review status:** {item['review_status']}",
                f"- **Abstract:** {abstract or 'Not available.'}", "",
            ])
    return "\n".join(lines).rstrip() + "\n"


def refresh_feed(*, feed_path: Path = FEED_PATH,
                 markdown_path: Path = FEED_MARKDOWN_PATH) -> dict[str, Any]:
    collected: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    providers = (("arXiv", fetch_arxiv), ("OpenAlex", fetch_openalex), ("Crossref", fetch_crossref))
    for category, terms in CATEGORIES.items():
        for provider_name, fetcher in providers:
            try:
                for record in fetcher(category, terms):
                    merge_record(collected, record)
            except Exception as exc:  # provider failures are isolated; other sources still run
                errors.append(f"{provider_name} / {category}: {type(exc).__name__}: {exc}")
    if not collected:
        if feed_path.is_file():
            previous = json.loads(feed_path.read_text(encoding="utf-8"))
            if previous.get("records"):
                raise RuntimeError(
                    "All research providers failed or returned no records; "
                    "previous feed preserved. " + "; ".join(errors[:6])
                )
        raise RuntimeError("No research records were discovered. " + "; ".join(errors[:6]))
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": ["arXiv", "OpenAlex", "Crossref"],
        "records": sorted(
            collected.values(),
            key=lambda item: (item["published"], item["title"]),
            reverse=True,
        ),
        "provider_errors": errors,
    }
    feed_path.parent.mkdir(parents=True, exist_ok=True)
    feed_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown = render_markdown(payload)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(markdown, encoding="utf-8")
    return payload


def load_feed(path: Path | None = None) -> dict[str, Any]:
    selected = path or (FEED_PATH if FEED_PATH.is_file() else PACKAGE_FEED_PATH)
    if not selected.is_file():
        return {
            "schema_version": 1,
            "generated_at": "",
            "sources": [],
            "records": [],
            "provider_errors": [],
        }
    payload = json.loads(selected.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
        raise ValueError(f"Invalid RepoForge research feed: {selected}")
    return payload
