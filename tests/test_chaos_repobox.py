"""xQc / Bruce Schneier chaos & adversarial fuzzing tests for RepoBox and KnowledgeGraph."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.graph import RepoKnowledgeGraph
from repoforge.repobox import RepoBox


def test_chaos_malformed_utf8_binary_files_and_reserved_windows_names(tmp_path: Path) -> None:
    src = tmp_path / "weird_repo"
    src.mkdir()
    (src / "bad_utf8.py").write_bytes(b"\xff\xfe\x00def broken():\n    pass\n")
    (src / "good.py").write_text("def ok():\n    return 1\n", encoding="utf-8")

    # KnowledgeGraph must never crash on malformed UTF-8 bytes
    graph = RepoKnowledgeGraph(src).build()
    assert graph["summary"]["total_files"] == 2
    assert "good.py" in graph["nodes"]

    box = RepoBox(tmp_path / "box")
    box.import_repo(src, project_id="weird-1")

    # Reserved Windows device filenames and traversal paths MUST fail closed
    for hostile in ("CON", "NUL.py", "AUX", "COM1.txt", "../escape.py", "/etc/passwd", "a\x00b.py"):
        with pytest.raises(ValueError):
            box.propose_modifications(
                "weird-1",
                [{"type": "create", "file": hostile, "content": "x = 1\n"}],
            )


def test_chaos_malformed_action_plans_and_invalid_cli_inputs(tmp_path: Path) -> None:
    runner = CliRunner()
    box_dir = tmp_path / "box"
    RepoBox(box_dir).create_project("fuzz-app", template="python-lib")

    bad_json = tmp_path / "corrupt.json"
    bad_json.write_text("{not valid json!!!", encoding="utf-8")
    r_bad = runner.invoke(
        app,
        ["box", "plan", "fuzz-app", "--actions-file", str(bad_json), "--box-dir", str(box_dir)],
    )
    assert r_bad.exit_code == 2

    empty_actions = tmp_path / "empty.json"
    empty_actions.write_text("[]", encoding="utf-8")
    r_empty = runner.invoke(
        app,
        [
            "box",
            "plan",
            "fuzz-app",
            "--actions-file",
            str(empty_actions),
            "--box-dir",
            str(box_dir),
        ],
    )
    assert r_empty.exit_code == 2

    # Invalid project IDs and invalid sandbox backend must fail closed
    for bad_pid in ("../etc", "a/b", "a\\b", "", ".." * 40):
        with pytest.raises(ValueError):
            RepoBox(box_dir).verify_project(bad_pid)

    r_sbx = runner.invoke(
        app,
        ["box", "verify", "fuzz-app", "--sandbox", "host-unsafe", "--box-dir", str(box_dir)],
    )
    assert r_sbx.exit_code == 2


def test_chaos_box_verify_attaches_sha256_digest_to_checkpoint_manifest(tmp_path: Path) -> None:
    runner = CliRunner()
    box_dir = tmp_path / "verify_box"
    box = RepoBox(box_dir)
    created = box.create_project("verify-app", template="python-lib")
    init_chk = created["checkpoints"][-1]

    res = runner.invoke(app, ["box", "verify", "verify-app", "--box-dir", str(box_dir)])
    assert res.exit_code == 0, res.output
    payload = json.loads(res.stdout)
    assert payload["passed"] is True
    assert len(payload["verification_digest"]) == 64
    assert payload["attached_checkpoint_id"] == init_chk

    manifest_path = box_dir / "projects" / "verify-app" / "snapshots" / init_chk / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["verification_digest"] == payload["verification_digest"]


def test_chaos_concurrent_registry_reads_and_verifications(tmp_path: Path) -> None:
    box = RepoBox(tmp_path / "conc_box")
    for idx in range(4):
        box.create_project(f"svc-{idx}", template="python-lib")

    errors: list[Exception] = []

    def _worker(idx: int) -> None:
        try:
            res = box.verify_project(f"svc-{idx}", sandbox="none")
            assert res["passed"] is True
            listed = box.list_projects()
            assert len(listed) == 4
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
