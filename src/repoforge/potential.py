"""Read-only repository potential discovery.

This module inventories observable repository evidence and derives bounded,
reviewable opportunities. It never imports or executes target-repository code.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules",
    "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    ".tox", ".nox", "dist", "build", "coverage", ".next", ".turbo",
    "vendor", "target", ".idea", ".vscode",
}
LANGUAGES = {
    ".py": "Python", ".pyi": "Python", ".js": "JavaScript",
    ".jsx": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript", ".go": "Go",
    ".rs": "Rust", ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin",
    ".cs": "C#", ".cpp": "C++", ".cc": "C++", ".c": "C",
    ".h": "C/C++", ".hpp": "C++", ".rb": "Ruby", ".php": "PHP",
    ".swift": "Swift", ".dart": "Dart", ".scala": "Scala",
    ".sh": "Shell", ".sql": "SQL", ".vue": "Vue", ".svelte": "Svelte",
    ".html": "HTML", ".css": "CSS", ".scss": "SCSS",
}
MANIFESTS = {
    "pyproject.toml": "Python packaging/configuration",
    "setup.py": "Python packaging", "requirements.txt": "Python dependencies",
    "Pipfile": "Pipenv dependencies", "poetry.lock": "Poetry lockfile",
    "package.json": "Node package manifest", "pnpm-lock.yaml": "pnpm lockfile",
    "yarn.lock": "Yarn lockfile", "package-lock.json": "npm lockfile",
    "Cargo.toml": "Rust package manifest", "go.mod": "Go module manifest",
    "pom.xml": "Maven build", "build.gradle": "Gradle build",
    "build.gradle.kts": "Gradle Kotlin build", "Gemfile": "Ruby dependencies",
    "composer.json": "PHP dependencies", "pubspec.yaml": "Dart package manifest",
}
MAX_FILE_BYTES = 1_000_000


def _read_text(path: Path, limit: int = 200_000) -> str:
    try:
        if path.stat().st_size > limit:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def scan_repository(root: str | Path, *, max_files: int = 20_000,
                    max_file_bytes: int = MAX_FILE_BYTES) -> dict[str, Any]:
    """Scan a local repository without running its code or build tools."""
    base = Path(root).expanduser().resolve(strict=True)
    if not base.is_dir():
        raise ValueError("repository path must be a directory")
    if isinstance(max_files, bool) or not isinstance(max_files, int) or max_files < 1:
        raise ValueError("max_files must be a positive integer")
    if isinstance(max_file_bytes, bool) or not isinstance(max_file_bytes, int) or max_file_bytes < 1:
        raise ValueError("max_file_bytes must be a positive integer")

    files: list[Path] = []
    skipped_large = 0
    truncated = False
    for current, dirs, names in os.walk(base, topdown=True, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(current) / d).is_symlink())
        for name in sorted(names):
            path = Path(current) / name
            if path.is_symlink() or not path.is_file():
                continue
            try:
                if path.stat().st_size > max_file_bytes:
                    skipped_large += 1
                    continue
            except OSError:
                continue
            files.append(path)
            if len(files) >= max_files:
                truncated = True
                break
        if truncated:
            break

    def rel(path: Path) -> str:
        return path.relative_to(base).as_posix()
    names = {p.name for p in files}
    relnames = {rel(p) for p in files}
    languages = Counter(LANGUAGES[p.suffix.lower()] for p in files if p.suffix.lower() in LANGUAGES)
    manifests = [{"path": rel(p), "kind": MANIFESTS[p.name]}
                 for p in files if p.name in MANIFESTS]
    tests = [rel(p) for p in files if (
        p.name.lower().startswith(("test_", "tests_")) or
        p.name.lower().endswith(("_test.py", ".spec.ts", ".spec.js", ".test.ts", ".test.js")) or
        "test" in p.parts[-2:-1]
    )]
    docs = [rel(p) for p in files if p.name.lower() in {
        "readme.md", "contributing.md", "architecture.md", "docs.md", "security.md",
        "code_of_conduct.md", "support.md"
    } or p.suffix.lower() in {".md", ".rst"} and "docs" in p.parts]
    workflows = [rel(p) for p in files if ".github/workflows/" in rel(p) or
                 ".gitlab-ci.yml" in rel(p) or "Jenkinsfile" == p.name]
    configs = {
        "ci": bool(workflows),
        "container": any(p.name in {"Dockerfile", "compose.yaml", "docker-compose.yml", "Containerfile"} for p in files),
        "license": any(p.name.lower().startswith("license") for p in files),
        "security_policy": "security.md" in {n.lower() for n in names},
        "contribution_guide": "contributing.md" in {n.lower() for n in names},
        "type_or_lint_config": any(p.name in {
            "mypy.ini", ".mypy.ini", "ruff.toml", ".ruff.toml", ".eslintrc",
            "eslint.config.js", "tsconfig.json", ".pre-commit-config.yaml"
        } for p in files),
        "observability": any(token in rel(p).lower() for p in files
                             for token in ("otel", "telemetry", "metrics", "logging")),
        "api_schema": any(p.name.lower() in {"openapi.yaml", "openapi.yml", "openapi.json", "schema.graphql"} for p in files),
    }

    python_files = [p for p in files if p.suffix == ".py"]
    parsed_python = 0
    import_edges = 0
    syntax_errors = 0
    for path in python_files[: min(len(python_files), 2_000)]:
        source = _read_text(path, min(max_file_bytes, 300_000))
        if not source:
            continue
        try:
            tree = ast.parse(source, filename=rel(path))
            parsed_python += 1
            import_edges += sum(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(tree))
        except (SyntaxError, ValueError):
            syntax_errors += 1

    opportunities: list[dict[str, Any]] = []
    def add(key: str, title: str, tier: str, evidence: list[str], why: str,
            next_step: str, confidence: str = "high") -> None:
        opportunities.append({
            "id": key, "title": title, "horizon": tier, "status": "candidate",
            "confidence": confidence, "evidence": evidence,
            "why_it_matters": why, "next_step": next_step,
            "verification": "Add a focused test or reproducible check and compare before/after evidence.",
        })

    if not tests:
        add("test-foundation", "Establish an automated test baseline", "near_term", [],
            "No conventional test files were discovered; this may be a false negative for nonstandard test layouts.",
            "Confirm the test framework, add one smoke test, then establish a repeatable suite.")
    if not configs["ci"]:
        add("continuous-integration", "Add continuous integration", "near_term", [],
            "No common CI workflow file was discovered.",
            "Add a minimal CI workflow for supported runtimes and run lint plus tests.")
    if not configs["license"]:
        add("license", "Clarify project licensing", "near_term", [],
            "No root or nested file named LICENSE* was discovered.",
            "Choose a license with maintainer/legal input; do not infer one automatically.")
    if not configs["security_policy"]:
        add("security-policy", "Publish a security reporting policy", "near_term", [],
            "No SECURITY.md file was discovered.",
            "Document supported versions and a private vulnerability-reporting channel.")
    if not configs["contribution_guide"]:
        add("contribution-guide", "Document the contribution workflow", "near_term", [],
            "No CONTRIBUTING.md file was discovered.",
            "Document setup, tests, review expectations and branch conventions.")
    if not configs["container"] and manifests:
        add("reproducible-runtime", "Evaluate a reproducible development environment", "extended",
            [m["path"] for m in manifests[:5]],
            "A package/build manifest exists but no common container definition was found.",
            "Decide whether a devcontainer or container build is useful; add one only if it improves reproducibility.")
    if not configs["observability"]:
        add("observability", "Assess structured logging and operational telemetry", "extended", [],
            "No obvious telemetry/metrics paths were found by filename heuristics.",
            "Map critical runtime flows first, then add structured logs and metrics where operators need them.",
            "medium")
    if not configs["api_schema"] and any(k in " ".join(relnames).lower() for k in ("api", "route", "endpoint")):
        add("api-contracts", "Consider explicit API contracts", "extended", [],
            "API-like paths exist but no common OpenAPI or GraphQL schema was discovered.",
            "Inspect actual endpoints and consumers before choosing an API contract format.", "medium")
    if len(files) > 500 and not configs["type_or_lint_config"]:
        add("static-analysis", "Strengthen static analysis and type contracts", "extended", [],
            "A sizeable source inventory was found without a common lint/type configuration.",
            "Select language-appropriate checks and ratchet them in without hiding existing failures.", "medium")

    opportunities.sort(key=lambda x: ({"near_term": 0, "extended": 1, "frontier": 2}[x["horizon"]], x["id"]))
    return {
        "schema_version": "1.0",
        "engine": "RepoForge Potential",
        "repository": str(base),
        "mode": "read_only_static",
        "limits": {
            "max_files": max_files, "max_file_bytes": max_file_bytes,
            "files_examined": len(files), "truncated": truncated,
            "oversized_files_skipped": skipped_large,
            "python_files_parsed": parsed_python, "python_syntax_errors": syntax_errors,
            "target_code_executed": False, "dependencies_installed": False,
            "builds_or_tests_run": False,
        },
        "inventory": {
            "files": len(files), "languages": dict(sorted(languages.items())),
            "manifests": manifests, "test_files": tests[:200], "documentation_files": docs[:200],
            "ci_files": workflows[:100], "python_import_statements": import_edges,
        },
        "signals": configs,
        "potential": {
            "near_term": [x["id"] for x in opportunities if x["horizon"] == "near_term"],
            "extended": [x["id"] for x in opportunities if x["horizon"] == "extended"],
            "frontier": [],
            "ceiling_statement": (
                "This is a bounded static discovery pass, not an absolute maximum. "
                "Near-term items appear compatible with the observed structure; extended items "
                "need design review. Frontier opportunities require product requirements and experiments."
            ),
        },
        "opportunities": opportunities,
        "unknowns": [
            "Runtime behavior, actual test quality, deployment health and user demand were not measured.",
            "Filename and manifest heuristics can miss custom conventions and monorepo boundaries.",
            "No opportunity is proof of a defect or guaranteed improvement.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(prog="repoforge-potential",
        description="Read-only discovery of a repository's evidenced buildable potential.")
    parser.add_argument("repository", nargs="?", default=".")
    parser.add_argument("--max-files", type=int, default=20_000)
    parser.add_argument("--max-file-bytes", type=int, default=MAX_FILE_BYTES)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = scan_repository(args.repository, max_files=args.max_files,
                                 max_file_bytes=args.max_file_bytes)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
        print(f"Potential report written to {args.output}")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
