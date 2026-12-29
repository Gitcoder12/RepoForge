#!/usr/bin/env python3
"""Refresh RepoForge's engineering research discovery feed."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from repoforge.research_feed import refresh_feed  # noqa: E402


if __name__ == "__main__":
    payload = refresh_feed(
        feed_path=ROOT / "src" / "repoforge" / "research_feed.json",
        markdown_path=ROOT / "docs" / "research-feed.md",
    )
    print(f"Refreshed {len(payload['records'])} unique engineering research records.")
    if payload["provider_errors"]:
        print(f"Provider/category failures: {len(payload['provider_errors'])}")
