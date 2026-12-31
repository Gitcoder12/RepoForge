"""RepoNet (RF-03.1) — Similar-Repository Clustering & Safe Strengthening Planner.

Unlike Megazords (which pairs *different, complementary* repositories into a
multi-capability system), RepoNet collects *similar, overlapping* repositories
within the same domain or class, ranks their engineering strength, enforces a
fail-closed license-compatibility gate, and generates a bounded dry-run
strengthening plan so one canonical repository can safely adopt missing tests,
guards, or modules from sibling donors without blindly merging git histories.
"""

from __future__ import annotations

import os
import re
from collections import deque
from itertools import combinations
from pathlib import Path
from typing import Any, Iterable

from repoforge.blacksmith import SKIP_DIRS, Blacksmith
from repoforge.rea import _ENTRY_BASENAMES, _SOURCE_EXTS, infer_repo_class
from repoforge.repoband import infer_actual_tier, policy_for_repo_class

REPONET_SCHEMA_VERSION = "1.0"
DEFAULT_MIN_SIMILARITY = 0.55
MAX_REPONET_REPOS = 80

_PERMISSIVE_LICENSES = frozenset({"MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause", "ISC"})
_COPYLEFT_LICENSES = frozenset(
    {
        "GPL",
        "GPL-2.0-only",
        "GPL-2.0-or-later",
        "GPL-3.0-only",
        "GPL-3.0-or-later",
        "AGPL",
        "AGPL-3.0-only",
        "AGPL-3.0-or-later",
        "LGPL",
        "LGPL-2.1-only",
        "LGPL-2.1-or-later",
        "LGPL-3.0-only",
        "LGPL-3.0-or-later",
        "MPL-2.0",
    }
)
_GPL_LICENSES = frozenset(
    {"GPL", "GPL-2.0-only", "GPL-2.0-or-later", "GPL-3.0-only", "GPL-3.0-or-later"}
)

_TOKEN_RE = re.compile(r"[a-z][a-z0-9]{2,24}")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "are",
        "was",
        "were",
        "have",
        "has",
        "not",
        "but",
        "can",
        "will",
        "all",
        "any",
        "use",
        "using",
        "used",
        "into",
        "over",
        "your",
        "you",
        "our",
        "more",
        "only",
        "also",
        "such",
        "each",
        "when",
        "what",
        "how",
        "why",
        "one",
        "two",
        "run",
        "runs",
        "running",
        "install",
        "python",
        "pip",
        "git",
        "github",
        "repo",
        "repository",
        "project",
        "code",
        "file",
        "files",
        "test",
        "tests",
        "testing",
        "main",
        "src",
        "docs",
        "readme",
        "license",
        "mit",
        "apache",
        "version",
        "build",
        "local",
        "default",
        "output",
        "input",
        "data",
        "json",
        "yaml",
        "true",
        "false",
        "none",
        "init",
        "utils",
        "helper",
        "helpers",
        "core",
        "base",
        "config",
        "common",
        "index",
        "app",
        "cli",
    }
)


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left and not right:
        return 0.0
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)


def _classify_license_text(text: str) -> str:
    lower = text.casefold()
    if "gnu affero general public license" in lower or "agpl" in lower:
        return "AGPL"
    if "gnu lesser general public license" in lower or "lgpl" in lower:
        return "LGPL"
    if "gpl-2.0-only" in lower:
        return "GPL-2.0-only"
    if "gpl-2.0-or-later" in lower:
        return "GPL-2.0-or-later"
    if "gpl-3.0-only" in lower:
        return "GPL-3.0-only"
    if "gpl-3.0-or-later" in lower:
        return "GPL-3.0-or-later"
    if "gnu general public license" in lower or "gpl-3" in lower or "gpl-2" in lower:
        return "GPL"
    if "mozilla public license" in lower or "mpl-2" in lower:
        return "MPL-2.0"
    if "apache license" in lower or "apache-2.0" in lower:
        return "Apache-2.0"
    if "mit license" in lower or "permission is hereby granted, free of charge" in lower:
        return "MIT"
    if "redistribution and use in source and binary forms" in lower:
        if "neither the name of" in lower:
            return "BSD-3-Clause"
        return "BSD-2-Clause"
    if "isc license" in lower:
        return "ISC"
    if "bsd-3" in lower:
        return "BSD-3-Clause"
    if "bsd-2" in lower:
        return "BSD-2-Clause"
    if re.search(r"""license\s*=\s*(?:\{\s*text\s*=\s*)?["']mit["']""", lower):
        return "MIT"
    return "CUSTOM" if text.strip() else "NONE"


def detect_repo_license(repo_root: Path) -> dict[str, Any]:
    """Detect license family from root LICENSE* files or package manifests."""
    for candidate in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING", "COPYING.txt"):
        path = repo_root / candidate
        if path.is_file() and not path.is_symlink():
            try:
                head = path.read_text(encoding="utf-8", errors="ignore")[:8192]
            except OSError:
                continue
            spdx = _classify_license_text(head)
            return {"spdx": spdx, "source": candidate}

    for manifest in ("pyproject.toml", "Cargo.toml", "package.json"):
        path = repo_root / manifest
        if path.is_file() and not path.is_symlink():
            try:
                head = path.read_text(encoding="utf-8", errors="ignore")[:8192]
            except OSError:
                continue
            if "license" in head.casefold():
                spdx = _classify_license_text(head)
                if spdx != "NONE":
                    return {"spdx": spdx, "source": manifest}

    return {"spdx": "NONE", "source": None}


def check_license_compatibility(base_spdx: str, donor_spdx: str) -> dict[str, Any]:
    """Fail-closed license compatibility check for adopting donor code into base."""
    base = base_spdx.strip()
    donor = donor_spdx.strip()
    if base in {"NONE", "CUSTOM", ""} or donor in {"NONE", "CUSTOM", ""}:
        return {
            "compatible": False,
            "status": "blocked_unknown_license",
            "attribution_required": True,
            "reason": (
                f"Fail-closed: base ({base_spdx}) or donor ({donor_spdx}) lacks a recognized "
                "standard license; manual legal review is required before adopting code."
            ),
        }

    if base in _PERMISSIVE_LICENSES and donor in _PERMISSIVE_LICENSES:
        return {
            "compatible": True,
            "status": "compatible_permissive",
            "attribution_required": True,
            "reason": (
                f"Both {base} and {donor} are permissive licenses; preserve donor "
                "copyright and license notices on any adopted code."
            ),
        }

    if donor in _COPYLEFT_LICENSES and base in _PERMISSIVE_LICENSES:
        return {
            "compatible": False,
            "status": "blocked_copyleft_into_permissive",
            "attribution_required": True,
            "reason": (
                f"Fail-closed: cannot silently adopt copyleft {donor} code into a "
                f"permissive {base} repository."
            ),
        }

    if base in _COPYLEFT_LICENSES and donor in _PERMISSIVE_LICENSES:
        return {
            "compatible": True,
            "status": "compatible_permissive_into_copyleft",
            "attribution_required": True,
            "reason": (
                f"Permissive {donor} code can generally be incorporated into {base} "
                "while preserving original donor notices; verify version clauses."
            ),
        }

    if base == donor and base in _COPYLEFT_LICENSES:
        return {
            "compatible": True,
            "status": "compatible_same_copyleft",
            "attribution_required": True,
            "reason": f"Both repositories share {base}; verify license version compatibility.",
        }

    if base in _GPL_LICENSES and donor in _GPL_LICENSES:
        # GPL-2.0-or-later donor code can be combined into GPL-3.0-* or GPL-2.0-only bases.
        if donor == "GPL-2.0-or-later" and base in {
            "GPL-2.0-only",
            "GPL-3.0-only",
            "GPL-3.0-or-later",
        }:
            return {
                "compatible": True,
                "status": "compatible_gpl_upgrade",
                "attribution_required": True,
                "reason": (
                    f"Donor under {donor} permits combining into {base}; "
                    "preserve original copyright and license headers."
                ),
            }
        return {
            "compatible": False,
            "status": "blocked_gpl_version_mismatch",
            "attribution_required": True,
            "reason": (
                f"Fail-closed: incompatible GPL license versions ({base} vs. {donor}); "
                "GPL-2.0-only and GPL-3.0-only cannot be combined."
            ),
        }

    return {
        "compatible": False,
        "status": "blocked_license_mismatch",
        "attribution_required": True,
        "reason": f"Fail-closed: incompatible license combination ({base} vs. {donor}).",
    }


def _extract_tokens(text: str) -> set[str]:
    return {tok for tok in _TOKEN_RE.findall(text.casefold()) if tok not in _STOPWORDS}


def _inspect_repo_node(repo_path: Path) -> dict[str, Any]:
    root = repo_path.expanduser().resolve()
    profile = Blacksmith(root).inspect()

    entry_points: list[str] = []
    module_stems: set[str] = set()
    test_files = 0
    source_files = 0
    ci_workflows = 0
    has_readme = False
    readme_tokens: set[str] = set()

    for readme_name in ("README.md", "README.rst", "README.txt", "README"):
        readme_path = root / readme_name
        if readme_path.is_file() and not readme_path.is_symlink():
            has_readme = True
            try:
                readme_tokens = _extract_tokens(
                    readme_path.read_text(encoding="utf-8", errors="ignore")[:6000]
                )
            except OSError:
                readme_tokens = set()
            break

    workflows_dir = root / ".github" / "workflows"
    if workflows_dir.is_dir() and not workflows_dir.is_symlink():
        for wf in workflows_dir.iterdir():
            if wf.is_file() and not wf.is_symlink() and wf.suffix.casefold() in {".yml", ".yaml"}:
                ci_workflows += 1

    for current_root, dirs, files in os.walk(root, followlinks=False):
        current_path = Path(current_root)
        dirs[:] = sorted(
            d for d in dirs if d not in SKIP_DIRS and not (current_path / d).is_symlink()
        )
        for filename in sorted(files):
            file_path = current_path / filename
            if file_path.is_symlink():
                continue
            rel = file_path.relative_to(root).as_posix()
            ext = file_path.suffix.casefold()
            if filename in _ENTRY_BASENAMES:
                entry_points.append(rel)
            if ext not in _SOURCE_EXTS:
                continue
            source_files += 1
            parts_lower = {part.casefold() for part in Path(rel).parts}
            stem_lower = file_path.stem.casefold()
            is_test = (
                "tests" in parts_lower
                or "test" in parts_lower
                or stem_lower.startswith("test_")
                or stem_lower.endswith("_test")
            )
            if is_test:
                test_files += 1
            elif stem_lower not in _STOPWORDS and len(stem_lower) >= 3:
                module_stems.add(stem_lower)

    repo_class = infer_repo_class(profile, sorted(set(entry_points)))
    license_info = detect_repo_license(root)
    name_tokens = _extract_tokens(root.name.replace("-", " ").replace("_", " "))
    domain_tokens = (name_tokens | readme_tokens | module_stems) - _STOPWORDS

    rank_score = int(profile.get("rank", {}).get("score") or 0)
    rank_pts = round(min(40.0, rank_score * 0.4), 1)
    test_pts = float(min(25, test_files * 3))
    ci_pts = float(min(15, ci_workflows * 5))
    docs_manifest_pts = float((5 if has_readme else 0) + (5 if profile.get("manifests") else 0))
    license_pts = 10.0 if license_info["spdx"] not in {"NONE", "CUSTOM"} else 0.0
    strength_score = round(rank_pts + test_pts + ci_pts + docs_manifest_pts + license_pts, 1)

    return {
        "name": root.name,
        "path": str(root),
        "repo_class": repo_class,
        "languages": sorted((profile.get("languages") or {}).keys()),
        "capabilities": sorted(profile.get("capabilities") or []),
        "manifests": sorted(profile.get("manifests") or []),
        "license": license_info,
        "source_files": source_files,
        "test_files": test_files,
        "ci_workflows": ci_workflows,
        "has_readme": has_readme,
        "blacksmith_rank": rank_score,
        "strength_score": strength_score,
        "strength_breakdown": {
            "blacksmith_rank_pts": rank_pts,
            "tests_pts": test_pts,
            "ci_pts": ci_pts,
            "docs_manifest_pts": docs_manifest_pts,
            "license_pts": license_pts,
        },
        "_module_stems": module_stems,
        "_domain_tokens": domain_tokens,
    }


def _compute_similarity(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    class_match = 1.0 if left["repo_class"] == right["repo_class"] else 0.0
    lang_jaccard = _jaccard(set(left["languages"]), set(right["languages"]))
    cap_jaccard = _jaccard(set(left["capabilities"]), set(right["capabilities"]))
    token_jaccard = _jaccard(left["_domain_tokens"], right["_domain_tokens"])
    score = round(
        0.20 * class_match + 0.25 * lang_jaccard + 0.30 * cap_jaccard + 0.25 * token_jaccard,
        4,
    )
    return {
        "similarity": score,
        "shared_class": left["repo_class"] == right["repo_class"],
        "shared_languages": sorted(set(left["languages"]) & set(right["languages"])),
        "shared_capabilities": sorted(set(left["capabilities"]) & set(right["capabilities"])),
        "shared_domain_tokens": sorted(left["_domain_tokens"] & right["_domain_tokens"])[:12],
        "components": {
            "class_match": class_match,
            "language_jaccard": round(lang_jaccard, 4),
            "capability_jaccard": round(cap_jaccard, 4),
            "domain_token_jaccard": round(token_jaccard, 4),
        },
    }


def _build_donor_plan(
    base: dict[str, Any],
    donor: dict[str, Any],
    pair_sim: dict[str, Any],
) -> dict[str, Any]:
    license_gate = check_license_compatibility(
        base["license"]["spdx"],
        donor["license"]["spdx"],
    )
    missing_caps = sorted(set(donor["capabilities"]) - set(base["capabilities"]))
    missing_modules = sorted(donor["_module_stems"] - base["_module_stems"])[:10]
    actions: list[str] = []
    estimated_files = 0
    estimated_lines = 0

    if missing_caps:
        actions.append(
            f"Evaluate adopting missing capabilities from {donor['name']}: "
            f"{', '.join(missing_caps)}."
        )
        estimated_files += min(3, len(missing_caps))
        estimated_lines += 40 * min(3, len(missing_caps))
    if missing_modules:
        actions.append(
            f"Review donor-only modules for selective reuse (not blind merge): "
            f"{', '.join(missing_modules[:6])}."
        )
        estimated_files += min(3, len(missing_modules))
        estimated_lines += 35 * min(3, len(missing_modules))
    if donor["test_files"] > base["test_files"]:
        actions.append(
            f"Port regression test cases from {donor['name']} ({donor['test_files']} test files "
            f"vs. {base['test_files']} in {base['name']})."
        )
        estimated_files += 1
        estimated_lines += 60
    if donor["ci_workflows"] > base["ci_workflows"]:
        actions.append(
            f"Adopt CI verification steps from {donor['name']} ({donor['ci_workflows']} workflows "
            f"vs. {base['ci_workflows']} in {base['name']})."
        )
        estimated_files += 1
        estimated_lines += 40
    if not actions:
        actions.append(
            f"{base['name']} already matches or exceeds {donor['name']}'s structural signals; "
            "consider archiving or referencing the sibling instead of merging code."
        )

    surgical_tier = infer_actual_tier(max(1, estimated_files), max(10, estimated_lines))
    base_policy = policy_for_repo_class(base["repo_class"])

    return {
        "donor": donor["name"],
        "donor_path": donor["path"],
        "donor_strength_score": donor["strength_score"],
        "similarity_to_base": pair_sim["similarity"],
        "shared_capabilities": pair_sim["shared_capabilities"],
        "shared_domain_tokens": pair_sim["shared_domain_tokens"],
        "license_gate": license_gate,
        "status": "plan_ready_for_review" if license_gate["compatible"] else "blocked_by_license",
        "recommended_repoband_tier": surgical_tier,
        "required_verification_checks": list(base_policy.verification_checks),
        "donor_only_capabilities": missing_caps,
        "donor_only_module_stems": missing_modules,
        "strengthening_actions": actions,
    }


def _public_node(node: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in node.items() if not k.startswith("_")}


class RepoNetEngine:
    """Cluster similar repositories and build dry-run strengthening plans."""

    def analyze(
        self,
        repo_paths: Iterable[str | Path],
        *,
        min_similarity: float = DEFAULT_MIN_SIMILARITY,
    ) -> dict[str, Any]:
        paths = tuple(Path(item).expanduser().resolve() for item in repo_paths)
        if len(paths) < 2:
            raise ValueError("provide at least two repository paths for RepoNet clustering")
        if len(paths) > MAX_REPONET_REPOS:
            raise ValueError(f"at most {MAX_REPONET_REPOS} repositories can be analyzed in one run")
        if len(set(paths)) != len(paths):
            raise ValueError("duplicate repository paths are not allowed")
        if not (0.0 < float(min_similarity) <= 1.0):
            raise ValueError("min_similarity must be in (0.0, 1.0]")

        import hashlib
        from collections import Counter

        nodes = [_inspect_repo_node(path) for path in paths]
        nodes.sort(key=lambda item: (item["name"].casefold(), item["path"]))

        name_counts = Counter(node["name"].casefold() for node in nodes)
        assigned: set[str] = set()
        for node in nodes:
            raw_name = node["name"]
            if name_counts[raw_name.casefold()] > 1:
                parent_name = Path(node["path"]).parent.name or "root"
                candidate = f"{parent_name}/{raw_name}"
                if candidate.casefold() in assigned:
                    short_hash = hashlib.sha256(node["path"].encode("utf-8")).hexdigest()[:6]
                    candidate = f"{parent_name}/{raw_name}#{short_hash}"
                node["basename"] = raw_name
                node["name"] = candidate
            assigned.add(node["name"].casefold())

        nodes.sort(key=lambda item: (item["name"].casefold(), item["path"]))
        index_by_name = {node["name"]: idx for idx, node in enumerate(nodes)}

        pair_map: dict[tuple[str, str], dict[str, Any]] = {}
        adjacency: dict[str, set[str]] = {node["name"]: set() for node in nodes}
        similarity_edges: list[dict[str, Any]] = []

        for left, right in combinations(nodes, 2):
            sim = _compute_similarity(left, right)
            key = (left["name"], right["name"])
            pair_map[key] = sim
            pair_map[(right["name"], left["name"])] = sim
            if sim["similarity"] >= min_similarity:
                adjacency[left["name"]].add(right["name"])
                adjacency[right["name"]].add(left["name"])
                similarity_edges.append(
                    {
                        "repo_a": left["name"],
                        "repo_b": right["name"],
                        "similarity": sim["similarity"],
                        "shared_class": sim["shared_class"],
                        "shared_languages": sim["shared_languages"],
                        "shared_capabilities": sim["shared_capabilities"],
                    }
                )

        similarity_edges.sort(
            key=lambda item: (
                -item["similarity"],
                item["repo_a"].casefold(),
                item["repo_b"].casefold(),
            )
        )

        visited: set[str] = set()
        clusters: list[dict[str, Any]] = []
        singletons: list[dict[str, Any]] = []

        for node in nodes:
            name = node["name"]
            if name in visited:
                continue
            component: list[str] = []
            queue: deque[str] = deque([name])
            visited.add(name)
            while queue:
                curr = queue.popleft()
                component.append(curr)
                for nxt in sorted(adjacency[curr]):
                    if nxt not in visited:
                        visited.add(nxt)
                        queue.append(nxt)

            if len(component) == 1:
                singletons.append(_public_node(nodes[index_by_name[name]]))
                continue

            members = [nodes[index_by_name[m]] for m in component]
            members.sort(key=lambda item: (-item["strength_score"], item["name"].casefold()))
            base = members[0]
            donors = members[1:]

            cluster_sims = [
                pair_map[(a["name"], b["name"])]["similarity"] for a, b in combinations(members, 2)
            ]
            avg_sim = round(sum(cluster_sims) / max(1, len(cluster_sims)), 4)

            donor_plans = [
                _build_donor_plan(base, donor, pair_map[(base["name"], donor["name"])])
                for donor in donors
            ]
            blocked_count = sum(1 for p in donor_plans if not p["license_gate"]["compatible"])

            clusters.append(
                {
                    "cluster_id": f"cluster-{len(clusters) + 1:02d}",
                    "dominant_repo_class": base["repo_class"],
                    "member_count": len(members),
                    "average_similarity": avg_sim,
                    "canonical_base": _public_node(base),
                    "donors": [_public_node(d) for d in donors],
                    "strengthening_plans": donor_plans,
                    "license_blocked_donors": blocked_count,
                }
            )

        clusters.sort(key=lambda c: (-c["member_count"], -c["average_similarity"], c["cluster_id"]))
        for idx, cluster in enumerate(clusters, start=1):
            cluster["cluster_id"] = f"cluster-{idx:02d}"

        return {
            "schema_version": REPONET_SCHEMA_VERSION,
            "mode": "dry_run_plan_only",
            "repositories_analyzed": len(nodes),
            "min_similarity": round(float(min_similarity), 4),
            "clusters_found": len(clusters),
            "clustered_repositories": sum(c["member_count"] for c in clusters),
            "singleton_repositories": len(singletons),
            "clusters": clusters,
            "singletons": singletons,
            "top_similar_pairs": similarity_edges[:20],
            "notices": [
                (
                    "RepoNet operates strictly in read-only dry-run mode; "
                    "no files or git histories were modified."
                ),
                (
                    "License compatibility fails closed whenever either repository lacks a "
                    "standard SPDX license or mixes copyleft into permissive."
                ),
                (
                    "Adopt donor features selectively on a repoforge/repair/* branch and verify "
                    "with the base repository's test suite."
                ),
            ],
        }


def render_reponet_markdown(report: dict[str, Any]) -> str:
    """Render a RepoNet clustering & strengthening report as concise Markdown."""
    clustered = report["clustered_repositories"]
    singletons = report["singleton_repositories"]
    lines = [
        "# RepoNet — Similar-Repository Clusters & Strengthening Plan",
        "",
        f"- **Repositories analyzed:** {report['repositories_analyzed']}",
        f"- **Min similarity threshold:** {report['min_similarity']}",
        f"- **Clusters found:** {report['clusters_found']} "
        f"({clustered} clustered, {singletons} singletons)",
        f"- **Mode:** `{report['mode']}` (zero mutations)",
        "",
    ]

    if not report["clusters"]:
        lines.append("_No similar repository clusters exceeded the similarity threshold._")
        return "\n".join(lines)

    for cluster in report["clusters"]:
        base = cluster["canonical_base"]
        lines.append(
            f"## {cluster['cluster_id']} — `{base['name']}` "
            f"({cluster['dominant_repo_class']}, {cluster['member_count']} repos, "
            f"avg sim={cluster['average_similarity']:.2f})"
        )
        lines.append("")
        lines.append(
            f"**Canonical Base:** `{base['name']}` "
            f"(strength `{base['strength_score']}/100`, tests `{base['test_files']}`, "
            f"CI `{base['ci_workflows']}`, license `{base['license']['spdx']}`)"
        )
        lines.append("")
        lines.append("| Donor | Sim | Strength | License Gate | RepoBand Tier | Top Action |")
        lines.append("|---|---:|---:|---|---|---|")
        for plan in cluster["strengthening_plans"]:
            gate = plan["license_gate"]["status"]
            action = plan["strengthening_actions"][0] if plan["strengthening_actions"] else "—"
            lines.append(
                f"| `{plan['donor']}` | {plan['similarity_to_base']:.2f} | "
                f"{plan['donor_strength_score']} | `{gate}` | "
                f"`{plan['recommended_repoband_tier']}` | {action} |"
            )
        lines.append("")

    if report["singletons"]:
        names = ", ".join(f"`{s['name']}`" for s in report["singletons"])
        lines.append(f"## Distinct Singletons ({len(report['singletons'])})")
        lines.append("")
        lines.append(names)
        lines.append("")

    return "\n".join(lines)
