"""Deterministic, safe repository scaffolder (`repoforge create`).

Creates clean, tested, CI-ready repositories from verified templates without
overwriting existing non-empty directories or escaping the target directory.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

VALID_TEMPLATES = ("python-lib", "fastapi-api", "cli-tool")
_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{1,60}$")


def normalize_package_name(project_name: str) -> str:
    """Validate project name and derive a valid Python package identifier."""
    cleaned = project_name.strip()
    if not _NAME_PATTERN.match(cleaned):
        raise ValueError(
            "project_name must start with a letter and use 2-61 "
            "alphanumeric, '-', or '_' characters"
        )
    pkg = cleaned.lower().replace("-", "_")
    if not pkg.isidentifier():
        raise ValueError(f"Derived package name {pkg!r} is not a valid Python identifier")
    return pkg


def _template_files(project_name: str, pkg: str, template: str, description: str) -> dict[str, str]:
    summary = description.strip() or f"{project_name} generated with RepoForge."
    common_gitignore = (
        "__pycache__/\n*.py[cod]\n.venv/\n.pytest_cache/\n.ruff_cache/\n.env\ndist/\nbuild/\n"
    )
    ci_yml = (
        "name: CI\n\n"
        "on:\n"
        "  push:\n"
        "    branches: [main]\n"
        "  pull_request:\n"
        "    branches: [main]\n\n"
        "permissions:\n"
        "  contents: read\n\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - uses: actions/checkout@v4\n"
        "      - uses: actions/setup-python@v5\n"
        '        with:\n          python-version: "3.12"\n'
        '      - run: python -m pip install -e ".[dev]"\n'
        "      - run: ruff check src tests\n"
        "      - run: pytest -q\n"
    )

    if template == "fastapi-api":
        deps = '    "fastapi>=0.115.0",\n    "uvicorn>=0.32.0",\n'
        scripts = ""
        main_code = (
            '"""FastAPI service entry point."""\n\n'
            "from __future__ import annotations\n\n"
            "from fastapi import FastAPI\n\n"
            f'app = FastAPI(title="{project_name}", version="0.1.0")\n\n\n'
            '@app.get("/health")\n'
            "def health() -> dict[str, str]:\n"
            f'    return {{"status": "ok", "service": "{pkg}"}}\n'
        )
        test_code = (
            '"""API smoke tests."""\n\n'
            f"from {pkg}.main import health\n\n\n"
            "def test_health_payload() -> None:\n"
            f'    assert health() == {{"status": "ok", "service": "{pkg}"}}\n'
        )
        module_path = f"src/{pkg}/main.py"
    elif template == "cli-tool":
        deps = ""
        scripts = f'\n[project.scripts]\n{project_name.lower()} = "{pkg}.cli:main"\n'
        main_code = (
            '"""Command-line entry point."""\n\n'
            "from __future__ import annotations\n\n"
            "import argparse\n\n\n"
            "def greet(name: str = 'world') -> str:\n"
            '    return f"Hello, {name}!"\n\n\n'
            "def main(argv: list[str] | None = None) -> int:\n"
            f'    parser = argparse.ArgumentParser(prog="{project_name.lower()}")\n'
            '    parser.add_argument("--name", default="world")\n'
            "    args = parser.parse_args(argv)\n"
            "    print(greet(args.name))\n"
            "    return 0\n\n\n"
            'if __name__ == "__main__":\n'
            "    raise SystemExit(main())\n"
        )
        test_code = (
            '"""CLI smoke tests."""\n\n'
            f"from {pkg}.cli import greet, main\n\n\n"
            "def test_greet_and_cli(capsys) -> None:\n"
            '    assert greet("RepoForge") == "Hello, RepoForge!"\n'
            '    assert main(["--name", "Builder"]) == 0\n'
            '    assert "Hello, Builder!" in capsys.readouterr().out\n'
        )
        module_path = f"src/{pkg}/cli.py"
    else:
        deps = ""
        scripts = ""
        main_code = (
            '"""Core library module."""\n\n'
            "from __future__ import annotations\n\n\n"
            "def version_info() -> dict[str, str]:\n"
            f'    return {{"package": "{pkg}", "version": "0.1.0"}}\n'
        )
        test_code = (
            '"""Library smoke tests."""\n\n'
            f"from {pkg}.core import version_info\n\n\n"
            "def test_version_info() -> None:\n"
            f'    assert version_info()["package"] == "{pkg}"\n'
        )
        module_path = f"src/{pkg}/core.py"

    pyproject = (
        "[build-system]\n"
        'requires = ["setuptools>=68", "wheel"]\n'
        'build-backend = "setuptools.build_meta"\n\n'
        "[project]\n"
        f'name = "{project_name.lower()}"\n'
        'version = "0.1.0"\n'
        f'description = "{summary.replace(chr(34), chr(39))}"\n'
        'readme = "README.md"\n'
        'requires-python = ">=3.11"\n'
        f"dependencies = [\n{deps}]\n\n"
        "[project.optional-dependencies]\n"
        'dev = ["pytest>=8.0", "ruff>=0.6"]\n'
        f"{scripts}\n"
        "[tool.setuptools.packages.find]\n"
        'where = ["src"]\n\n'
        "[tool.pytest.ini_options]\n"
        'testpaths = ["tests"]\n'
        'pythonpath = ["src"]\n'
    )
    readme = (
        f"# {project_name}\n\n"
        f"{summary}\n\n"
        "## Quickstart\n\n"
        "```bash\n"
        'python -m pip install -e ".[dev]"\n'
        "pytest -q\n"
        "ruff check src tests\n"
        "```\n"
    )
    return {
        ".gitignore": common_gitignore,
        ".github/workflows/ci.yml": ci_yml,
        "README.md": readme,
        "pyproject.toml": pyproject,
        f"src/{pkg}/__init__.py": f'"""Package {pkg}."""\n\n__version__ = "0.1.0"\n',
        module_path: main_code,
        f"tests/test_{pkg}.py": test_code,
    }


def scaffold_repository(
    project_name: str,
    parent_dir: str | Path,
    *,
    template: str = "python-lib",
    description: str = "",
) -> dict[str, Any]:
    """Create a clean, validated repository under parent_dir / project_name."""
    if template not in VALID_TEMPLATES:
        raise ValueError(f"Unknown template {template!r}; choose from {VALID_TEMPLATES}")
    pkg = normalize_package_name(project_name)
    base = Path(parent_dir).resolve()
    target = (base / project_name.strip()).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise ValueError("Target directory escapes parent_dir") from exc

    if target.exists() and any(target.iterdir()):
        raise FileExistsError(f"Target directory already exists and is not empty: {target}")

    files = _template_files(project_name.strip(), pkg, template, description)
    created: list[str] = []
    for rel_path, content in sorted(files.items()):
        dest = target / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        created.append(rel_path)

    return {
        "project_name": project_name.strip(),
        "package_name": pkg,
        "template": template,
        "path": str(target),
        "created_files": created,
    }
