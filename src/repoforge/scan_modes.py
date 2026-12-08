"""Safe, read-only multi-mode repository scanner.

The scanner reads repository files as data. It never imports, executes, installs, or
modifies target-repository code. Results distinguish complete scans from bounded samples.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any

SENSITIVE_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    ".env.staging",
    "credentials",
    "secrets.json",
    "id_rsa",
    "id_ed25519",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".next",
    ".nuxt",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "coverage",
    ".idea",
    ".vscode",
    ".repoforge",
    ".ssh",
    ".aws",
    ".gnupg",
}


@dataclass(frozen=True)
class ScanOptions:
    mode: str = "spread"
    coverage: str = "full"
    paths: tuple[str, ...] = ()
    query: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    max_files: int = 10_000
    max_file_bytes: int = 1_000_000
    seed: int = 42
    workers: int = 4
    include_content: bool = True


def _validate(options: ScanOptions) -> None:
    if options.mode not in {"spread", "scatter", "focus", "laser", "burst"}:
        raise ValueError("mode must be spread, scatter, focus, laser, or burst")
    if options.coverage not in {"full", "partial"}:
        raise ValueError("coverage must be full or partial")
    if options.mode in {"focus", "laser"} and not options.paths:
        raise ValueError(f"{options.mode} mode requires at least one --path")
    if options.mode == "laser" and not (
        options.query or options.start_line is not None or options.end_line is not None
    ):
        raise ValueError("laser mode requires --query or a line range")
    if options.start_line is not None and options.start_line < 1:
        raise ValueError("start_line must be >= 1")
    if options.end_line is not None and options.end_line < 1:
        raise ValueError("end_line must be >= 1")
    if (
        options.start_line is not None
        and options.end_line is not None
        and options.end_line < options.start_line
    ):
        raise ValueError("end_line must be >= start_line")
    for name, value in (
        ("max_files", options.max_files),
        ("max_file_bytes", options.max_file_bytes),
        ("workers", options.workers),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be a positive integer")


def _discover(root: Path) -> tuple[list[Path], list[str]]:
    found: list[Path] = []
    errors: list[str] = []

    def on_error(error: OSError) -> None:
        errors.append(f"{type(error).__name__}: {error}")

    for current, directories, filenames in os.walk(
        root, topdown=True, followlinks=False, onerror=on_error
    ):
        base = Path(current)
        directories[:] = [
            name for name in directories if name not in SKIP_DIRS and not (base / name).is_symlink()
        ]
        for filename in filenames:
            path = base / filename
            if path.is_symlink() or not path.is_file():
                continue
            try:
                path.resolve().relative_to(root)
            except (OSError, ValueError):
                continue
            found.append(path)
    return sorted(found, key=lambda item: item.relative_to(root).as_posix().casefold()), errors


def _matches(path: Path, root: Path, patterns: tuple[str, ...]) -> bool:
    relative = path.relative_to(root).as_posix()
    for raw in patterns:
        pattern = raw.replace("\\", "/").strip("/")
        if not pattern:
            continue
        if relative == pattern or relative.startswith(pattern.rstrip("/") + "/"):
            return True
        if PurePosixPath(relative).match(pattern):
            return True
    return False


def _select(paths: list[Path], root: Path, options: ScanOptions) -> tuple[list[Path], bool]:
    candidates = paths
    if options.paths:
        candidates = [path for path in candidates if _matches(path, root, options.paths)]

    if options.mode == "scatter":
        shuffled = list(candidates)
        random.Random(options.seed).shuffle(shuffled)
        candidates = shuffled
    elif options.mode == "spread":
        buckets: dict[str, list[Path]] = {}
        for path in candidates:
            relative = path.relative_to(root)
            bucket = relative.parts[0] if len(relative.parts) > 1 else "."
            buckets.setdefault(bucket, []).append(path)
        balanced: list[Path] = []
        keys = sorted(buckets)
        index = 0
        while True:
            added = False
            for key in keys:
                if index < len(buckets[key]):
                    balanced.append(buckets[key][index])
                    added = True
            if not added:
                break
            index += 1
        candidates = balanced
    elif options.mode in {"focus", "laser"}:
        candidates = sorted(candidates, key=lambda item: item.as_posix().casefold())

    truncated = len(candidates) > options.max_files
    if options.coverage == "partial" or truncated:
        candidates = candidates[: options.max_files]
    return candidates, truncated


def _scan_one(path: Path, root: Path, options: ScanOptions) -> dict[str, Any]:
    relative = path.relative_to(root).as_posix()
    filename = path.name.casefold()
    if (
        filename in SENSITIVE_NAMES
        or filename.startswith(".env")
        or any(token in filename for token in ("secret", "credential", "private_key"))
        or path.suffix.casefold() in SENSITIVE_SUFFIXES
    ):
        return {"path": relative, "status": "sensitive_skipped"}
    try:
        stat = path.stat()
        if stat.st_size > options.max_file_bytes:
            return {"path": relative, "status": "skipped_too_large", "size_bytes": stat.st_size}
        raw = path.read_bytes()
    except OSError as exc:
        return {"path": relative, "status": "unreadable", "error": f"{type(exc).__name__}: {exc}"}

    if b"\x00" in raw:
        return {"path": relative, "status": "binary", "size_bytes": len(raw)}
    source = raw.decode("utf-8-sig", errors="replace")
    lines = source.splitlines()
    first = options.start_line or 1
    last = options.end_line or len(lines)
    selected = [
        (number, line)
        for number, line in enumerate(lines, start=1)
        if first <= number <= last
        and (options.query is None or options.query.casefold() in line.casefold())
    ]
    if options.mode == "laser" and options.query is not None:
        selected = [
            (number, line)
            for number, line in selected
            if options.query.casefold() in line.casefold()
        ]
    selected_content = "\n".join(line for _, line in selected)
    record: dict[str, Any] = {
        "path": relative,
        "status": "scanned",
        "size_bytes": len(raw),
        "line_count": len(lines),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "selected_line_count": len(selected),
        "selected_lines": [number for number, _ in selected],
    }
    if options.include_content:
        record["content"] = (
            selected_content
            if (
                options.mode == "laser"
                or options.start_line is not None
                or options.end_line is not None
                or options.query is not None
            )
            else source
        )
    return record


def scan_repository(repo_path: str | Path, options: ScanOptions | None = None) -> dict[str, Any]:
    """Scan a repository in spread, scatter, focus, laser, or burst mode."""
    selected_options = options or ScanOptions()
    _validate(selected_options)
    root = Path(repo_path).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"repository path must be an existing directory: {repo_path}")

    discovered, walk_errors = _discover(root)
    selected, truncated = _select(discovered, root, selected_options)
    no_matches = bool(selected_options.paths) and not any(
        _matches(path, root, selected_options.paths) for path in discovered
    )
    if selected_options.mode == "burst":
        with ThreadPoolExecutor(max_workers=selected_options.workers) as pool:
            records = list(
                pool.map(lambda item: _scan_one(item, root, selected_options), selected)
            )
    else:
        records = [_scan_one(item, root, selected_options) for item in selected]

    scanned = sum(item["status"] == "scanned" for item in records)
    skipped = len(records) - scanned
    complete = not truncated and not walk_errors and skipped == 0 and not no_matches
    repository_complete = complete and len(selected) == len(discovered)
    return {
        "schema_version": 1,
        "repository": root.name,
        "root": str(root),
        "mode": selected_options.mode,
        "coverage": selected_options.coverage,
        "complete": complete,
        "repository_complete": repository_complete,
        "no_matches": no_matches,
        "summary": {
            "discovered_files": len(discovered),
            "selected_files": len(selected),
            "scanned_files": scanned,
            "skipped_files": skipped,
            "truncated": truncated,
            "walk_errors": len(walk_errors),
            "no_matches": no_matches,
        },
        "walk_errors": walk_errors,
        "options": asdict(selected_options),
        "files": records,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only multi-mode repository scanner")
    parser.add_argument("repo", type=Path)
    parser.add_argument(
        "--mode", choices=("spread", "scatter", "focus", "laser", "burst"), default="spread"
    )
    parser.add_argument("--coverage", choices=("full", "partial"), default="full")
    parser.add_argument(
        "--path", action="append", default=[], help="Path, directory, or glob; repeatable"
    )
    parser.add_argument("--query", help="Case-insensitive text filter (laser mode)")
    parser.add_argument("--start-line", type=int)
    parser.add_argument("--end-line", type=int)
    parser.add_argument("--max-files", type=int, default=10_000)
    parser.add_argument("--max-file-bytes", type=int, default=1_000_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--include-content", action="store_true")
    args = parser.parse_args(argv)
    options = ScanOptions(
        mode=args.mode,
        coverage=args.coverage,
        paths=tuple(args.path),
        query=args.query,
        start_line=args.start_line,
        end_line=args.end_line,
        max_files=args.max_files,
        max_file_bytes=args.max_file_bytes,
        seed=args.seed,
        workers=args.workers,
        include_content=args.include_content,
    )
    try:
        report = scan_repository(args.repo, options)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        destination = args.output.expanduser()
        if destination.is_symlink():
            parser.error("report output must not be a symlink")
        destination = destination.resolve(strict=False)
        try:
            destination.relative_to(Path(args.repo).expanduser().resolve())
        except ValueError:
            pass
        else:
            parser.error("report output must be outside the scanned repository")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(rendered + "\n", encoding="utf-8")
        print(f"Report written: {destination}")
    print(
        json.dumps(
            {
                "repository": report["repository"],
                "mode": report["mode"],
                "coverage": report["coverage"],
                "complete": report["complete"],
                **report["summary"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
