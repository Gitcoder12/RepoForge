from pathlib import Path

import pytest

from repoforge.dependency_box import (
    DependencyBox,
    DependencyBoxError,
    find_venv_python,
    resolve_repository,
)


def test_resolve_repository_requires_git_directory(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    assert resolve_repository(tmp_path) == tmp_path.resolve()


def test_resolve_repository_rejects_non_repository(tmp_path: Path) -> None:
    with pytest.raises(DependencyBoxError, match=r"\.git"):
        resolve_repository(tmp_path)


def test_find_venv_python_refuses_global_interpreter(tmp_path: Path) -> None:
    with pytest.raises(DependencyBoxError, match="global Python"):
        find_venv_python(tmp_path)


def test_find_venv_python_uses_repo_venv(tmp_path: Path) -> None:
    executable = (
        tmp_path / ".venv" / ("Scripts/python.exe" if __import__("os").name == "nt" else "bin/python")
    )
    executable.parent.mkdir(parents=True)
    executable.write_text("", encoding="utf-8")
    assert find_venv_python(tmp_path) == executable


def test_install_requires_requirements_file_inside_repo(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    outside = tmp_path.parent / "external-requirements.txt"
    outside.write_text("example-package\n", encoding="utf-8")
    try:
        with pytest.raises(DependencyBoxError, match="inside"):
            DependencyBox(tmp_path / "cache").install(tmp_path, outside)
    finally:
        outside.unlink(missing_ok=True)


def test_clean_requires_explicit_confirmation(tmp_path: Path) -> None:
    with pytest.raises(DependencyBoxError, match="confirmation"):
        DependencyBox(tmp_path / "cache").clean()
