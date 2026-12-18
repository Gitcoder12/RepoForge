"""CLI for RepoForge's names-only Repos Box and read-only repair path previews."""
from __future__ import annotations

import argparse
import difflib
import json
from pathlib import Path, PurePosixPath
from typing import Any

from repoforge.repo_catalog import discover_name_catalog
from repoforge.repo_inventory import discover_github_repositories


def _repair_path_preview(root: Path, action: dict[str, str], request: str) -> dict[str, Any]:
    relative = PurePosixPath(action["file"])
    candidate = root.joinpath(*relative.parts)
    old_text = ""
    safe_to_read = True
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            safe_to_read = False
            break
    if safe_to_read:
        try:
            resolved = candidate.resolve(strict=False)
            resolved.relative_to(root)
            if candidate.exists():
                if not candidate.is_file():
                    safe_to_read = False
                else:
                    old_text = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeError, ValueError):
            safe_to_read = False
    diff = ""
    if safe_to_read:
        diff = "".join(
            difflib.unified_diff(
                old_text.splitlines(keepends=True),
                action["content"].splitlines(keepends=True),
                fromfile=f"a/{action['file']}",
                tofile=f"b/{action['file']}",
            )
        )
    return {
        "path": action["file"],
        "operation": action["type"],
        "why": f"Proposed to address: {request}",
        "diff": diff if safe_to_read else None,
        "diff_status": "available" if safe_to_read else "withheld_unsafe_or_unreadable_path",
        "validation_plan": [
            "Run repository static validation after approval.",
            "Run the discovered test suite only in an explicitly trusted, isolated environment.",
        ],
    }


def build_repair_plan(
    repo_path: str | Path,
    request: str,
    *,
    provider: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Inspect a selected local repository and return exact proposed repair paths."""
    from repoforge.forge import ForgeWorkflow

    root = Path(repo_path).expanduser().resolve()
    report = ForgeWorkflow().run(root, request, provider=provider, model=model, apply=False)
    actions = report.get("actions", [])
    if actions:
        paths = [_repair_path_preview(root, action, request) for action in actions]
    else:
        paths = [
            {
                "path": path,
                "operation": "inspect_only",
                "why": "Relevant context file selected during read-only inspection; no patch was generated.",
                "diff": None,
                "diff_status": "no_patch",
                "validation_plan": ["Review the inspection and test plan before requesting a model proposal."],
            }
            for path in report.get("context_files", [])
        ]
    report["repair_paths"] = paths
    report["repair_plan_policy"] = {
        "mode": "read_only_preview",
        "files_modified": False,
        "requires_exact_path_approval_for_apply": True,
        "delete_actions_supported": False,
        "test_execution_sandboxed": False,
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="repoforge-box")
    subparsers = parser.add_subparsers(dest="command", required=True)

    catalog_parser = subparsers.add_parser("catalog", help="Browse repository names grouped by category.")
    catalog_parser.add_argument("query", nargs="?", default="stars:>0 is:public archived:false", help="Global GitHub search query; public repositories only.")
    catalog_parser.add_argument("--max-pages", type=int, default=10)
    catalog_parser.add_argument("--per-page", type=int, default=100)
    catalog_parser.add_argument("--exclude-owner", action="append", default=["Gitcoder12"], help="Exclude this owner from global results; repeat as needed.")
    catalog_parser.add_argument("--output", type=Path)

    repair_parser = subparsers.add_parser("repair-plan", help="Preview exact repair paths for a local repository.")
    repair_parser.add_argument("repo_path", type=Path)
    repair_parser.add_argument("request", help="What should be repaired or improved?")
    repair_parser.add_argument("--provider")
    repair_parser.add_argument("--model")
    repair_parser.add_argument("--output", type=Path)

    args = parser.parse_args(argv)
    try:
        if args.command == "catalog":
            result = discover_name_catalog(
                args.query,
                discover_github_repositories,
                exclude_owners=tuple(args.exclude_owner),
                max_pages=args.max_pages,
                per_page=args.per_page,
            )
        else:
            result = build_repair_plan(
                args.repo_path,
                args.request,
                provider=args.provider,
                model=args.model,
            )
        rendered = json.dumps(result, indent=2, ensure_ascii=False, default=str)
        if args.output:
            args.output.expanduser().parent.mkdir(parents=True, exist_ok=True)
            args.output.expanduser().write_text(rendered + "\n", encoding="utf-8")
            print(f"Report written to {args.output.expanduser()}")
        print(rendered)
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
