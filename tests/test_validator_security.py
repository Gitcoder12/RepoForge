from pathlib import Path

import pytest

from repoforge.validator import ThreatVisitor, Validator


def test_threat_visitor_handles_nested_attribute_calls() -> None:
    import ast

    tree = ast.parse("os.path.join('a', 'b')\nsubprocess.run(['echo', 'ok'])")
    visitor = ThreatVisitor()

    visitor.visit(tree)

    assert any("subprocess.run" in item for item in visitor.threats)


def test_validator_rejects_path_traversal(tmp_path: Path) -> None:
    validator = Validator(str(tmp_path))

    with pytest.raises(ValueError, match="escapes repository root"):
        validator._resolve_target("../outside.py")


def test_validator_fails_closed_on_syntax_error(tmp_path: Path) -> None:
    source = tmp_path / "broken.py"
    source.write_text("def broken(:\n", encoding="utf-8")

    result = Validator(str(tmp_path))._check_syntax(source)

    assert result["passed"] is False
    assert "error" in result


def test_validator_scan_rejects_symlink_escape(tmp_path: Path) -> None:
    import asyncio

    repository = tmp_path / "repository"
    repository.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("print('outside')\n", encoding="utf-8")
    (repository / "escape.py").symlink_to(outside)

    result = asyncio.run(Validator(str(repository)).validate())

    assert result["passed"] is False
    assert result["reason"] == "invalid_paths"
    assert result["invalid_paths"][0]["file"] == "escape.py"


def test_validator_blocks_target_test_execution(tmp_path: Path) -> None:
    import asyncio

    result = asyncio.run(Validator(str(tmp_path)).validate(run_tests=True))

    assert result["passed"] is False
    assert result["reason"] == "test_execution_blocked"
    assert result["test_run"]["status"] == "blocked_unisolated"


def test_validator_review_flags_do_not_fail_static_validation(tmp_path: Path) -> None:
    import asyncio

    source = tmp_path / "compat.py"
    source.write_text(
        "module = __import__('json')\n"
        "subprocess.run(['tool'], check=False)\n"
        "requests.get('https://example.invalid')\n",
        encoding="utf-8",
    )

    result = asyncio.run(Validator(str(tmp_path)).validate())

    assert result["passed"] is True
    row = next(item for item in result["results"] if item["file"] == "compat.py")
    assert row["passed"] is True
    assert row["threats"] == []
    assert len(row["review_flags"]) == 3
    assert all(item.startswith("REVIEW:") for item in row["review_flags"])


def test_validator_keeps_eval_and_exec_as_blocking_findings(tmp_path: Path) -> None:
    import asyncio

    source = tmp_path / "dynamic.py"
    source.write_text("eval('1 + 1')\nexec('x = 1')\n", encoding="utf-8")

    result = asyncio.run(Validator(str(tmp_path)).validate())

    assert result["passed"] is False
    row = next(item for item in result["results"] if item["file"] == "dynamic.py")
    assert row["passed"] is False
    assert len(row["threats"]) == 2
    assert row["review_flags"] == []

@pytest.mark.parametrize(
    "source",
    [
        "subprocess.Popen(['echo', 'unsafe'])",
        "subprocess.check_output(['echo', 'unsafe'])",
        "os.execv('/bin/echo', ['echo', 'unsafe'])",
        "shutil.rmtree('/tmp/unsafe')",
        "os.removedirs('/tmp/unsafe')",
        "os.replace('old', 'new')",
        "shutil.move('old', 'new')",
    ],
)
def test_threat_visitor_flags_process_and_delete_variants_as_review(source: str) -> None:
    import ast

    visitor = ThreatVisitor()
    visitor.visit(ast.parse(source))

    assert len(visitor.threats) == 1
    assert visitor.threats[0].startswith("REVIEW:")
    assert "Potentially destructive operation" in visitor.threats[0]
