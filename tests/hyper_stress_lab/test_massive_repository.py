"""Hyper Stress Lab: synthetic large-repository indexing regression tests."""

from pathlib import Path

from repoforge.dictionary import CodebaseIndexer


def _generate_python_repository(root: Path, count: int) -> None:
    for index in range(count):
        (root / f"module_{index:05d}.py").write_text(
            f"VALUE_{index} = {index}\n\ndef run_{index}():\n    return VALUE_{index}\n",
            encoding="utf-8",
        )


def test_indexes_one_thousand_synthetic_python_files(tmp_path):
    _generate_python_repository(tmp_path, 1_000)
    result = CodebaseIndexer(tmp_path, max_files=1_000).build()
    assert result["summary"]["candidate_files"] == 1_000
    assert result["summary"]["indexed_files"] == 1_000
    assert result["summary"]["skipped_files"] == 0
    assert result["summary"]["truncated"] is False
    assert result["summary"]["symbols"] == 1_000
    assert len(result["files"]) == 1_000


def test_large_repository_limit_is_explicit_and_deterministic(tmp_path):
    _generate_python_repository(tmp_path, 256)
    first = CodebaseIndexer(tmp_path, max_files=128).build()
    second = CodebaseIndexer(tmp_path, max_files=128).build()
    assert first["summary"]["candidate_files"] == 256
    assert first["summary"]["indexed_files"] == 128
    assert first["summary"]["skipped_files"] == 128
    assert first["summary"]["truncated"] is True
    assert [item["path"] for item in first["files"]] == [
        item["path"] for item in second["files"]
    ]
    assert first["files"][0]["path"] == "module_00000.py"
    assert first["files"][-1]["path"] == "module_00127.py"


def test_generated_and_vendor_directories_do_not_enter_the_index(tmp_path):
    _generate_python_repository(tmp_path, 4)
    ignored = tmp_path / "node_modules" / "vendor_pkg" / "ignored.py"
    ignored.parent.mkdir(parents=True)
    ignored.write_text("def should_not_be_indexed():\n    pass\n", encoding="utf-8")
    result = CodebaseIndexer(tmp_path, max_files=100).build()
    indexed_paths = {item["path"] for item in result["files"]}
    assert len(indexed_paths) == 4
    assert not any("node_modules" in path for path in indexed_paths)
