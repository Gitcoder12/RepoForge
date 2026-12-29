#!/usr/bin/env python3
"""Refresh RepoForge's categorized RepoFeed (JSON + Markdown catalogue)."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from repoforge.repo_feed import (  # noqa: E402
    DEFAULT_PUBLIC_QUERIES,
    collect_repo_feed,
    save_repo_feed,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Refresh RepoForge's categorized GitHub RepoFeed.")
    parser.add_argument(
        "--owner",
        action="append",
        dest="owners",
        help="GitHub username/owner whose full repository list should be indexed (repeatable).",
    )
    parser.add_argument(
        "--no-public",
        action="store_true",
        help="Skip bounded public GitHub category discovery and index owners only.",
    )
    parser.add_argument(
        "--owner-max-pages",
        type=int,
        default=10,
        help="Max 100-repo pages to fetch per owner (default: 10 = up to 1,000 repos/owner).",
    )
    parser.add_argument(
        "--public-per-page",
        type=int,
        default=15,
        help="Public repositories per category query (default: 15).",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=ROOT / "data" / "repo_feed.json",
        help="Output JSON path (default: data/repo_feed.json).",
    )
    parser.add_argument(
        "--md-out",
        type=Path,
        default=ROOT / "docs" / "repo-feed.md",
        help="Output Markdown catalogue path (default: docs/repo-feed.md).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="Per-request HTTP timeout in seconds (default: 20.0).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    owners = args.owners or [
        o.strip()
        for o in os.environ.get("REPOFORGE_FEED_OWNERS", "Gitcoder12").split(",")
        if o.strip()
    ]
    public_queries = () if args.no_public else DEFAULT_PUBLIC_QUERIES
    token = os.environ.get("GITHUB_TOKEN") or None

    payload = collect_repo_feed(
        owners=owners,
        public_queries=public_queries,
        token=token,
        owner_max_pages=args.owner_max_pages,
        public_max_pages=1,
        public_per_page=args.public_per_page,
        timeout=args.timeout,
    )
    if payload["total_repositories"] == 0:
        print(
            f"RepoFeed collected 0 repositories (errors={payload['errors']}); "
            "refusing to overwrite outputs.",
            file=sys.stderr,
        )
        return 1

    json_path, md_path = save_repo_feed(args.json_out, args.md_out, payload)
    print(
        f"Saved RepoFeed: {payload['total_repositories']} unique repos "
        f"(owner={payload['owner_repositories']}, public={payload['public_repositories']}, "
        f"errors={len(payload['errors'])}) -> {json_path} & {md_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
