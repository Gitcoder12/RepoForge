"""RF-05.x / V-07: Read-only `.bootstrap` contract generator backed by Rust `forge-scanner`.

Inspects any repository without executing untrusted project code, detects languages,
package managers, build/test commands, and monorepo workspace layout, emits a
deterministic `.bootstrap.json` contract, and fails safely on unsupported/ambiguous repos.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from repoforge.rust_bridge import rust_generate_bootstrap

BOOTSTRAP_SCHEMA_VERSION = "1.0"
VALID_STATUSES = frozenset({"ready", "ambiguous", "unsupported"})
VALID_REPO_CLASSES = frozenset(
    {"python_only", "multi_language", "no_test_suite", "monorepo", "unsupported"}
)
_EXT_TO_LANG: dict[str, str] = {
    ".py": "Python",
    ".pyi": "Python",
    ".rs": "Rust",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".go": "Go",
    ".java": "Java",
    ".sh": "Shell",
    ".bash": "Shell",
}
_IGNORED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        "__pycache__",
        "node_modules",
        ".venv",
        "venv",
        "target",
        "dist",
        "build",
    }
)


def _python_fallback_bootstrap(root: Path) -> dict[str, Any]:
    lang_counts: dict[str, int] = {}
    manifests: list[str] = []
    manifest_names = {
        "Cargo.toml",
        "pyproject.toml",
        "package.json",
        "go.mod",
        "pom.xml",
        "Makefile",
    }
    for path in root.rglob("*"):
        if any(part in _IGNORED_DIRS for part in path.parts):
            continue
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if path.name in manifest_names:
            manifests.append(rel)
        lang = _EXT_TO_LANG.get(path.suffix.lower())
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1

    manifests.sort()
    languages = [lang for lang, _ in sorted(lang_counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    primary_language = languages[0] if languages else None

    package_managers: set[str] = set()
    build_commands: list[str] = []
    test_commands: list[str] = []
    reasons: list[str] = []

    has_uv = (root / "uv.lock").is_file()
    has_poetry = (root / "poetry.lock").is_file()
    if has_uv:
        package_managers.add("uv")
        build_commands.append("uv sync")
    elif has_poetry:
        package_managers.add("poetry")
        build_commands.append("poetry install")
    elif (root / "pyproject.toml").is_file() or (root / "setup.py").is_file():
        package_managers.add("pip")
        build_commands.append("python3 -m pip install -e .")
    elif (root / "requirements.txt").is_file():
        package_managers.add("pip")
        build_commands.append("python3 -m pip install -r requirements.txt")

    pkg_path = root / "package.json"
    if pkg_path.is_file():
        has_pkg_test = False
        try:
            pkg_data = json.loads(pkg_path.read_text(encoding="utf-8"))
            scripts = pkg_data.get("scripts") if isinstance(pkg_data, dict) else None
            has_pkg_test = bool(
                isinstance(scripts, dict)
                and isinstance(scripts.get("test"), str)
                and scripts["test"].strip()
            )
        except (OSError, json.JSONDecodeError):
            has_pkg_test = False
        if (root / "pnpm-lock.yaml").is_file():
            package_managers.add("pnpm")
            build_commands.append("pnpm install --frozen-lockfile")
            if has_pkg_test:
                test_commands.append("pnpm test")
        elif (root / "yarn.lock").is_file():
            package_managers.add("yarn")
            build_commands.append("yarn install --frozen-lockfile")
            if has_pkg_test:
                test_commands.append("yarn test")
        else:
            package_managers.add("npm")
            build_commands.append("npm install")
            if has_pkg_test:
                test_commands.append("npm test")
    if (root / "Cargo.toml").is_file():
        package_managers.add("cargo")
        build_commands.append("cargo build --workspace")
        test_commands.append("cargo test --workspace")
    if (root / "go.mod").is_file():
        package_managers.add("go")
        build_commands.append("go build ./...")
        test_commands.append("go test ./...")

    has_tests = any((root / d).is_dir() for d in ("tests", "test", "__tests__", "spec")) or any(
        p.name.startswith("test_") or p.name.endswith(("_test.py", ".test.js", ".test.ts"))
        for p in root.iterdir()
        if p.is_file()
    )
    members: set[str] = set()
    for mono_dir in ("packages", "services", "apps", "crates"):
        base = root / mono_dir
        if base.is_dir():
            for child in base.iterdir():
                if child.is_dir() and not child.name.startswith("."):
                    members.add(f"{mono_dir}/{child.name}")
                    if (child / "tests").is_dir() or (child / "test").is_dir():
                        has_tests = True

    if "Python" in languages and has_tests:
        test_commands.append("pytest -q")

    workspace_members = sorted(members)
    if not languages:
        repo_class = "unsupported"
        status = "unsupported"
        reasons.append("no supported source code languages detected")
    elif len(workspace_members) >= 2:
        repo_class = "monorepo"
        status = "ready"
    elif not has_tests and not test_commands:
        repo_class = "no_test_suite"
        status = "ready"
        reasons.append("no existing test suite detected; requires pre-registered acceptance oracle")
    elif len(languages) > 1:
        repo_class = "multi_language"
        status = "ready"
    elif languages == ["Python"]:
        repo_class = "python_only"
        status = "ready"
    elif not package_managers and not test_commands:
        repo_class = "unsupported"
        status = "ambiguous"
        reasons.append("single non-Python language with no recognized build/test manifest")
    else:
        repo_class = "multi_language"
        status = "ready"

    if has_uv and has_poetry:
        status = "ambiguous"
        reasons.append("conflicting Python lockfiles detected (uv.lock and poetry.lock)")

    contract: dict[str, Any] = {
        "schema_version": BOOTSTRAP_SCHEMA_VERSION,
        "status": status,
        "repo_class": repo_class,
        "primary_language": primary_language,
        "languages": languages,
        "package_managers": sorted(package_managers),
        "build_commands": build_commands,
        "test_commands": test_commands,
        "has_test_suite": has_tests,
        "workspace_members": workspace_members,
        "manifests": manifests,
        "reasons": reasons,
        "contract_sha256": "",
    }
    contract["contract_sha256"] = hashlib.sha256(
        json.dumps(contract, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return contract


def validate_bootstrap_contract(contract: dict[str, Any]) -> None:
    """Validate structural invariants of a `.bootstrap` contract; raises ValueError on violation."""
    required = {
        "schema_version",
        "status",
        "repo_class",
        "primary_language",
        "languages",
        "package_managers",
        "build_commands",
        "test_commands",
        "has_test_suite",
        "workspace_members",
        "manifests",
        "reasons",
        "contract_sha256",
    }
    missing = required - set(contract.keys())
    if missing:
        raise ValueError(f"bootstrap contract missing keys: {sorted(missing)}")
    if contract["status"] not in VALID_STATUSES:
        raise ValueError(f"invalid bootstrap status: {contract['status']!r}")
    if contract["repo_class"] not in VALID_REPO_CLASSES:
        raise ValueError(f"invalid repo_class: {contract['repo_class']!r}")
    sha = str(contract["contract_sha256"])
    if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError("contract_sha256 must be a 64-char lowercase hex SHA-256")


def generate_bootstrap_contract(
    repo_path: str | Path,
    *,
    use_rust: bool = True,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Generate and validate a deterministic `.bootstrap` contract for `repo_path`."""
    root = Path(repo_path).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"repository directory does not exist: {root}")

    contract: dict[str, Any] | None = None
    engine = "python"
    if use_rust:
        try:
            contract = rust_generate_bootstrap(root)
            if contract is not None:
                engine = "rust:forge-scanner"
        except Exception:
            contract = None

    if contract is None:
        contract = _python_fallback_bootstrap(root)

    validate_bootstrap_contract(contract)
    result = {**contract, "engine": engine}
    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return result
