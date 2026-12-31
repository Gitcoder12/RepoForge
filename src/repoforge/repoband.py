"""RepoBand — Proportional Surgical Repair ("Band-Aid") & RepoClass Policy Engine.

Core philosophy: never amputate a finger for a stuck nail.
Every repository is classified into a deterministic ``RepoClass`` with
class-specific protected files and verification checklists. Every proposed
change is evaluated against proportional surgical repair tiers
(``nail`` -> ``splinter`` -> ``fracture`` -> ``amputation``) so small fixes
stay minimal, protected files are never silently rewritten, and oversized
refactors fail closed for human review on a dedicated ``repoforge/repair/*``
branch.
"""

from __future__ import annotations

import fnmatch
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from repoforge.rea import reverse_engineer_repo

REPOBAND_SCHEMA_VERSION = "1.0"

TIER_ORDER: tuple[str, ...] = ("nail", "splinter", "fracture", "amputation")


@dataclass(frozen=True, slots=True)
class RepairTierBudget:
    name: str
    max_files: int | None
    max_changed_lines: int | None
    allow_protected_files: bool
    auto_apply_allowed: bool
    description: str


REPAIR_TIER_BUDGETS: dict[str, RepairTierBudget] = {
    "nail": RepairTierBudget(
        name="nail",
        max_files=2,
        max_changed_lines=20,
        allow_protected_files=False,
        auto_apply_allowed=True,
        description="Minimal surgical band-aid: typo, lint, missing import, or single-line bug.",
    ),
    "splinter": RepairTierBudget(
        name="splinter",
        max_files=3,
        max_changed_lines=100,
        allow_protected_files=False,
        auto_apply_allowed=True,
        description="Localized single-module bug fix plus targeted regression test.",
    ),
    "fracture": RepairTierBudget(
        name="fracture",
        max_files=10,
        max_changed_lines=400,
        allow_protected_files=True,
        auto_apply_allowed=False,
        description=(
            "Cross-module fix requiring RepoBox checkpoint, repoforge/repair/* branch, "
            "full test verification, and human approval."
        ),
    ),
    "amputation": RepairTierBudget(
        name="amputation",
        max_files=None,
        max_changed_lines=None,
        allow_protected_files=True,
        auto_apply_allowed=False,
        description=(
            "Architecture rewrite, major dependency migration, or breaking schema change. "
            "Never auto-applied; human design review required."
        ),
    ),
}


@dataclass(frozen=True, slots=True)
class RepoClassPolicy:
    repo_class: str
    default_max_auto_tier: str
    protected_patterns: tuple[str, ...]
    verification_checks: tuple[str, ...]
    repair_guidance: str


_COMMON_PROTECTED: tuple[str, ...] = (
    "LICENSE",
    "LICENSE*",
    ".github/workflows/*",
    "*.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "Cargo.lock",
)

REPO_CLASS_POLICIES: dict[str, RepoClassPolicy] = {
    "tiny_script": RepoClassPolicy(
        repo_class="tiny_script",
        default_max_auto_tier="splinter",
        protected_patterns=_COMMON_PROTECTED,
        verification_checks=("syntax_check", "smoke_run"),
        repair_guidance="Keep fixes minimal in place without adding framework boilerplate.",
    ),
    "library_package": RepoClassPolicy(
        repo_class="library_package",
        default_max_auto_tier="splinter",
        protected_patterns=(*_COMMON_PROTECTED, "pyproject.toml", "setup.py", "package.json"),
        verification_checks=("lint", "unit_tests", "public_api_compat"),
        repair_guidance="Preserve exported signatures and add regression tests for bug fixes.",
    ),
    "cli_tool": RepoClassPolicy(
        repo_class="cli_tool",
        default_max_auto_tier="splinter",
        protected_patterns=(*_COMMON_PROTECTED, "pyproject.toml", "Cargo.toml"),
        verification_checks=("lint", "unit_tests", "cli_help_smoke"),
        repair_guidance="Keep CLI flags and exit codes backwards-compatible.",
    ),
    "web_app": RepoClassPolicy(
        repo_class="web_app",
        default_max_auto_tier="splinter",
        protected_patterns=(*_COMMON_PROTECTED, "package.json", "next.config.*", "vite.config.*"),
        verification_checks=("lint", "typecheck", "build_check", "unit_tests"),
        repair_guidance="Avoid broad styling/routing rewrites when fixing isolated UI/API bugs.",
    ),
    "systems_native": RepoClassPolicy(
        repo_class="systems_native",
        default_max_auto_tier="nail",
        protected_patterns=(*_COMMON_PROTECTED, "Cargo.toml", "CMakeLists.txt", "Makefile"),
        verification_checks=("compiler_warnings", "unit_tests", "bounds_and_memory_safety"),
        repair_guidance=(
            "Prefer narrow nail-tier patches; never rewrite build toolchains or kernel layouts "
            "without human review."
        ),
    ),
    "ml_research": RepoClassPolicy(
        repo_class="ml_research",
        default_max_auto_tier="splinter",
        protected_patterns=(*_COMMON_PROTECTED, "pyproject.toml", "data/*.json", "data/*.csv"),
        verification_checks=("deterministic_seed_tests", "unit_tests", "no_fabricated_metrics"),
        repair_guidance=(
            "Never alter experimental data files or fabricate benchmark claims during repairs."
        ),
    ),
    "monorepo": RepoClassPolicy(
        repo_class="monorepo",
        default_max_auto_tier="nail",
        protected_patterns=(
            *_COMMON_PROTECTED,
            "pyproject.toml",
            "Cargo.toml",
            "package.json",
            "pnpm-workspace.yaml",
        ),
        verification_checks=("sparse_checkout_scope", "affected_package_tests"),
        repair_guidance=(
            "Use sparse-checkout to touch only the affected sub-package; isolate cross-package "
            "edits to fracture tier."
        ),
    ),
    "docs_or_data": RepoClassPolicy(
        repo_class="docs_or_data",
        default_max_auto_tier="nail",
        protected_patterns=(*_COMMON_PROTECTED, "data/*"),
        verification_checks=("link_and_schema_validation",),
        repair_guidance=(
            "Limit edits to verified factual/formatting fixes; preserve data provenance."
        ),
    ),
    "general_repo": RepoClassPolicy(
        repo_class="general_repo",
        default_max_auto_tier="nail",
        protected_patterns=_COMMON_PROTECTED,
        verification_checks=("syntax_check", "existing_tests"),
        repair_guidance="Default conservatively to nail-tier surgical changes.",
    ),
}


def policy_for_repo_class(repo_class: str) -> RepoClassPolicy:
    return REPO_CLASS_POLICIES.get(repo_class, REPO_CLASS_POLICIES["general_repo"])


def _is_protected(rel_path: str, patterns: tuple[str, ...]) -> bool:
    normalized = rel_path.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = normalized.lstrip("/")
    norm_folded = normalized.casefold()
    base_folded = Path(normalized).name.casefold()
    for pat in patterns:
        pat_folded = pat.casefold()
        if fnmatch.fnmatchcase(norm_folded, pat_folded) or fnmatch.fnmatchcase(
            base_folded, pat_folded
        ):
            return True
    return False


def infer_actual_tier(total_files: int, total_changed_lines: int) -> str:
    """Classify the actual blast radius of a change set into a surgical tier."""
    if total_files <= 2 and total_changed_lines <= 20:
        return "nail"
    if total_files <= 3 and total_changed_lines <= 100:
        return "splinter"
    if total_files <= 10 and total_changed_lines <= 400:
        return "fracture"
    return "amputation"


def evaluate_bandaid(
    repo_class: str,
    intended_tier: str,
    changed_files: list[dict[str, Any]],
    *,
    task_slug: str = "bandaid-fix",
) -> dict[str, Any]:
    """Evaluate a proposed change set against RepoClass and surgical tier limits.

    Prevents "amputating for a stuck nail": blocks changes that exceed the
    intended tier budget, touch class-protected files on low tiers, or exceed
    the repo class's maximum automatic tier.
    """
    if intended_tier not in REPAIR_TIER_BUDGETS:
        raise ValueError(f"intended_tier must be one of {', '.join(TIER_ORDER)}")

    policy = policy_for_repo_class(repo_class)
    intended_budget = REPAIR_TIER_BUDGETS[intended_tier]

    normalized_changes: list[dict[str, Any]] = []
    total_added = 0
    total_removed = 0
    protected_hits: list[str] = []

    for item in changed_files:
        path = str(item.get("path") or "").strip().replace("\\", "/")
        if not path:
            continue
        added = max(0, int(item.get("lines_added") or 0))
        removed = max(0, int(item.get("lines_removed") or 0))
        is_prot = _is_protected(path, policy.protected_patterns)
        if is_prot:
            protected_hits.append(path)
        total_added += added
        total_removed += removed
        normalized_changes.append(
            {
                "path": path,
                "lines_added": added,
                "lines_removed": removed,
                "total_lines": added + removed,
                "protected": is_prot,
            }
        )

    total_files = len(normalized_changes)
    total_lines = total_added + total_removed
    actual_tier = infer_actual_tier(total_files, total_lines)

    reasons: list[str] = []
    verdict = "allowed"

    if actual_tier == "amputation" or intended_tier == "amputation":
        verdict = "blocked_overkill"
        reasons.append(
            f"Change spans {total_files} file(s) / {total_lines} line(s) (tier '{actual_tier}'); "
            "amputation-level rewrites are never auto-applied."
        )
    elif TIER_ORDER.index(actual_tier) > TIER_ORDER.index(intended_tier):
        verdict = "blocked_overkill"
        reasons.append(
            f"Blast radius ({total_files} file(s), {total_lines} line(s) -> '{actual_tier}') "
            f"exceeds intended surgical tier '{intended_tier}' "
            f"(max {intended_budget.max_files} files, {intended_budget.max_changed_lines} lines)."
        )

    if protected_hits and not intended_budget.allow_protected_files:
        if verdict == "allowed":
            verdict = "blocked_protected_file"
        reasons.append(
            f"Tier '{intended_tier}' cannot modify protected files for class "
            f"'{policy.repo_class}': {', '.join(sorted(protected_hits))}."
        )

    if verdict == "allowed" and TIER_ORDER.index(actual_tier) > TIER_ORDER.index(
        policy.default_max_auto_tier
    ):
        verdict = "requires_human_review"
        reasons.append(
            f"RepoClass '{policy.repo_class}' caps auto-apply at "
            f"'{policy.default_max_auto_tier}'; '{actual_tier}' requires human review."
        )

    if verdict == "allowed" and not intended_budget.auto_apply_allowed:
        verdict = "requires_human_review"
        reasons.append(
            f"Tier '{intended_tier}' requires RepoBox checkpoint and explicit human approval."
        )

    if not reasons:
        reasons.append(
            f"Proportional surgical fix: {total_files} file(s), {total_lines} line(s) "
            f"fits '{intended_tier}' budget for RepoClass '{policy.repo_class}'."
        )

    safe_slug = (
        "".join(
            ch if ch.isalnum() or ch in "._-" else "-" for ch in task_slug.strip().lower()
        ).strip("-")
        or "bandaid-fix"
    )

    return {
        "schema_version": REPOBAND_SCHEMA_VERSION,
        "verdict": verdict,
        "repo_class": policy.repo_class,
        "intended_tier": intended_tier,
        "actual_tier": actual_tier,
        "default_max_auto_tier": policy.default_max_auto_tier,
        "repair_branch": f"repoforge/repair/{safe_slug}",
        "total_files": total_files,
        "lines_added": total_added,
        "lines_removed": total_removed,
        "total_changed_lines": total_lines,
        "protected_hits": sorted(protected_hits),
        "verification_checks": list(policy.verification_checks),
        "reasons": reasons,
        "changes": normalized_changes,
        "change_table_markdown": render_change_table(normalized_changes),
    }


def render_change_table(changes: list[dict[str, Any]]) -> str:
    """Render a concise Markdown table summarizing exact file changes."""
    if not changes:
        return "_No file changes detected._"
    lines = [
        "| File | +Added | -Removed | Total | Protected? |",
        "| --- | ---: | ---: | ---: | :---: |",
    ]
    for row in changes:
        prot = "YES" if row.get("protected") else "no"
        lines.append(
            f"| `{row['path']}` | +{row['lines_added']} | -{row['lines_removed']} "
            f"| {row['total_lines']} | {prot} |"
        )
    return "\n".join(lines)


def collect_git_numstat(repo_path: str | Path, *, base_ref: str = "HEAD") -> list[dict[str, Any]]:
    """Read real per-file line additions/deletions from ``git diff --numstat``."""
    clean_ref = str(base_ref or "").strip()
    if (
        not clean_ref
        or clean_ref.startswith("-")
        or any(ch.isspace() or ch == "\x00" for ch in clean_ref)
    ):
        raise ValueError(f"base_ref must be a valid git ref not starting with '-': {base_ref!r}")
    root = Path(repo_path).expanduser().resolve()
    res = subprocess.run(
        [
            "git",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.hooksPath=/dev/null",
            "diff",
            "--numstat",
            clean_ref,
            "--",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or f"git diff --numstat {clean_ref} failed")
    changes: list[dict[str, Any]] = []
    for raw in res.stdout.splitlines():
        parts = raw.split("\t")
        if len(parts) < 3:
            continue
        add_s, rem_s, path = parts[0], parts[1], parts[2]
        added = int(add_s) if add_s.isdigit() else 0
        removed = int(rem_s) if rem_s.isdigit() else 0
        changes.append({"path": path, "lines_added": added, "lines_removed": removed})
    return changes


def inspect_repo_band(
    repo_path: str | Path,
    *,
    intended_tier: str = "nail",
    base_ref: str = "HEAD",
    task_slug: str = "bandaid-fix",
) -> dict[str, Any]:
    """Classify a repository and evaluate its current git diff (if any) under RepoBand."""
    rea_report = reverse_engineer_repo(repo_path)
    repo_class = rea_report["repo_class"]
    policy = policy_for_repo_class(repo_class)

    changes: list[dict[str, Any]] = []
    diff_status = "clean_or_no_git"
    root = Path(repo_path).expanduser().resolve()
    if (root / ".git").exists():
        try:
            changes = collect_git_numstat(root, base_ref=base_ref)
            diff_status = "diff_evaluated" if changes else "clean_working_tree"
        except RuntimeError as exc:
            diff_status = f"diff_unavailable: {exc}"

    band = evaluate_bandaid(repo_class, intended_tier, changes, task_slug=task_slug)
    return {
        "schema_version": REPOBAND_SCHEMA_VERSION,
        "repository": rea_report["repository"],
        "repo_path": rea_report["repo_path"],
        "repo_class": repo_class,
        "rank": rea_report["rank"],
        "policy": {
            "default_max_auto_tier": policy.default_max_auto_tier,
            "protected_patterns": list(policy.protected_patterns),
            "verification_checks": list(policy.verification_checks),
            "repair_guidance": policy.repair_guidance,
        },
        "diff_status": diff_status,
        "evaluation": band,
    }
