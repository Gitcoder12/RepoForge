"""End-to-end and adversarial security tests for RepoBox."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.repobox import RepoBox


def _init_sample_git_repo(repo_dir: Path) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "README.md").write_text("# Sample App\n", encoding="utf-8")
    (repo_dir / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(
        ["git", "init", "-b", "feature/demo"], cwd=repo_dir, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"], cwd=repo_dir, check=True, capture_output=True
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo_dir,
        check=True,
        capture_output=True,
    )
    subprocess.run(["git", "add", "."], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "initial"], cwd=repo_dir, check=True, capture_output=True
    )


def test_repobox_import_inspect_digest_apply_checkpoint_and_export(tmp_path: Path) -> None:
    original = tmp_path / "original_repo"
    _init_sample_git_repo(original)
    box = RepoBox(tmp_path / "box")

    meta = box.import_repo(original, project_id="sample-app")
    assert meta["project_id"] == "sample-app"
    assert meta["files_imported"] >= 2

    listed = box.list_projects()
    assert len(listed) == 1
    assert listed[0]["project_id"] == "sample-app"

    inspection = box.inspect_project("sample-app")
    assert inspection["static_validation"]["passed"] is True
    assert inspection["codebase_index_summary"]["indexed_files"] >= 1

    # Propose modification, verify wrong digest is blocked, then apply with valid digest.
    proposal = box.propose_modifications(
        "sample-app",
        [{"type": "modify", "file": "app.py", "content": "VALUE = 42\n"}],
    )
    assert "-VALUE = 1" in proposal["diffs"]["app.py"]
    assert "+VALUE = 42" in proposal["diffs"]["app.py"]

    blocked = box.apply_proposal("sample-app", proposal, approved_digest="0" * 64)
    assert blocked["status"] == "blocked"
    assert (box.workspace_path("sample-app") / "app.py").read_text(
        encoding="utf-8"
    ) == "VALUE = 1\n"

    # Non-repair branch must fail closed under PolicyEngine rule RF-03.
    denied_branch = box.apply_proposal(
        "sample-app", proposal, approved_digest=proposal["plan_digest"]
    )
    assert denied_branch["status"] == "failed"

    # Switching isolated workspace to repoforge/repair/<task> satisfies RF-03.
    repair_branch = box.prepare_repair_branch("sample-app", "update-value")
    assert repair_branch == "repoforge/repair/update-value"

    applied = box.apply_proposal("sample-app", proposal, approved_digest=proposal["plan_digest"])
    assert applied["status"] == "completed"
    assert applied["static_validation"]["passed"] is True
    assert (box.workspace_path("sample-app") / "app.py").read_text(
        encoding="utf-8"
    ) == "VALUE = 42\n"

    # Original directory MUST remain completely untouched.
    assert (original / "app.py").read_text(encoding="utf-8") == "VALUE = 1\n"

    # Export clean standalone repository.
    exported = tmp_path / "exported_repo"
    exp_res = box.export_project("sample-app", exported)
    assert exp_res["files_exported"] >= 2
    assert (exported / "app.py").read_text(encoding="utf-8") == "VALUE = 42\n"


def test_repobox_blocks_toctou_stale_file_before_apply(tmp_path: Path) -> None:
    original = tmp_path / "repo"
    _init_sample_git_repo(original)
    box = RepoBox(tmp_path / "box")
    box.import_repo(original, project_id="toctou-app")

    proposal = box.propose_modifications(
        "toctou-app",
        [{"type": "modify", "file": "app.py", "content": "VALUE = 2\n"}],
    )
    # Tamper workspace file after proposal was hashed.
    (box.workspace_path("toctou-app") / "app.py").write_text("VALUE = 999\n", encoding="utf-8")
    res = box.apply_proposal("toctou-app", proposal, approved_digest=proposal["plan_digest"])
    assert res["status"] == "blocked"
    assert "pre-write content changed" in res["reason"]


def test_repobox_rejects_traversal_escaping_symlinks_and_nonempty_export(tmp_path: Path) -> None:
    box = RepoBox(tmp_path / "box")
    src = tmp_path / "src_repo"
    src.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("top-secret", encoding="utf-8")
    (src / "escape.txt").symlink_to(outside)

    with pytest.raises(ValueError, match="project_id"):
        box.import_repo(src, project_id="../escape")

    with pytest.raises(PermissionError, match="escaping symlink"):
        box.import_repo(src, project_id="bad-link")

    created = box.create_project("clean-lib", template="python-lib", description="Safe test lib")
    assert created["initial_validation_passed"] is True

    non_empty = tmp_path / "existing_export"
    non_empty.mkdir()
    (non_empty / "keep.txt").write_text("preserve me", encoding="utf-8")
    with pytest.raises(FileExistsError):
        box.export_project("clean-lib", non_empty)


def test_repobox_cli_end_to_end(tmp_path: Path) -> None:
    runner = CliRunner()
    box_dir = tmp_path / "cli_box"

    c_res = runner.invoke(
        app,
        ["box", "create", "hello-svc", "--template", "cli-tool", "--box-dir", str(box_dir)],
    )
    assert c_res.exit_code == 0, c_res.output
    assert json.loads(c_res.stdout)["project_id"] == "hello-svc"

    l_res = runner.invoke(app, ["box", "list", "--box-dir", str(box_dir)])
    assert l_res.exit_code == 0, l_res.output
    assert json.loads(l_res.stdout)["count"] == 1

    i_res = runner.invoke(app, ["box", "inspect", "hello-svc", "--box-dir", str(box_dir)])
    assert i_res.exit_code == 0, i_res.output
    assert json.loads(i_res.stdout)["static_validation"]["passed"] is True

    export_dir = tmp_path / "cli_export"
    e_res = runner.invoke(
        app,
        ["box", "export", "hello-svc", "--to", str(export_dir), "--box-dir", str(box_dir)],
    )
    assert e_res.exit_code == 0, e_res.output
    assert (export_dir / "src" / "hello_svc" / "cli.py").is_file()


def test_repobox_cli_plan_diff_apply_and_rollback_end_to_end(tmp_path: Path) -> None:
    runner = CliRunner()
    original = tmp_path / "orig_repo"
    _init_sample_git_repo(original)
    box_dir = tmp_path / "box_root"

    imp = runner.invoke(
        app, ["box", "import", str(original), "--id", "svc-a", "--box-dir", str(box_dir)]
    )
    assert imp.exit_code == 0, imp.output

    actions_file = tmp_path / "plan.json"
    actions_file.write_text(
        json.dumps(
            {
                "actions": [
                    {"type": "modify", "file": "app.py", "content": "VALUE = 100\n"},
                    {"type": "create", "file": "helper.py", "content": "HELPER = True\n"},
                ]
            }
        ),
        encoding="utf-8",
    )

    plan_res = runner.invoke(
        app,
        [
            "box",
            "plan",
            "svc-a",
            "--actions-file",
            str(actions_file),
            "--repair-task",
            "upgrade-val",
            "--box-dir",
            str(box_dir),
        ],
    )
    assert plan_res.exit_code == 0, plan_res.output
    proposal = json.loads(plan_res.stdout)
    digest = proposal["plan_digest"]
    assert proposal["branch"] == "repoforge/repair/upgrade-val"
    assert len(digest) == 64

    # Inspect proposal diff in JSON and raw modes.
    diff_res = runner.invoke(app, ["box", "diff", "svc-a", "--box-dir", str(box_dir)])
    assert diff_res.exit_code == 0, diff_res.output
    diff_payload = json.loads(diff_res.stdout)
    assert diff_payload["plan_digest"] == digest
    assert "+VALUE = 100" in diff_payload["unified_diff"]
    assert "+HELPER = True" in diff_payload["unified_diff"]

    raw_diff = runner.invoke(
        app, ["box", "diff", "svc-a", "--digest", digest, "--raw", "--box-dir", str(box_dir)]
    )
    assert raw_diff.exit_code == 0, raw_diff.output
    assert "-VALUE = 1" in raw_diff.stdout

    # Apply with matching SHA-256 digest.
    apply_res = runner.invoke(
        app,
        ["box", "apply", "svc-a", "--digest", digest, "--box-dir", str(box_dir)],
    )
    assert apply_res.exit_code == 0, apply_res.output
    applied = json.loads(apply_res.stdout)
    assert applied["status"] == "completed"
    chk_id = applied["checkpoint_id"]

    ws = RepoBox(box_dir).workspace_path("svc-a")
    assert (ws / "app.py").read_text(encoding="utf-8") == "VALUE = 100\n"
    assert (ws / "helper.py").read_text(encoding="utf-8") == "HELPER = True\n"
    # Original user directory MUST never be touched.
    assert (original / "app.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    assert not (original / "helper.py").exists()

    # Checkpoint diff inspection.
    chk_diff = runner.invoke(
        app, ["box", "diff", "svc-a", "--checkpoint", chk_id, "--box-dir", str(box_dir)]
    )
    assert chk_diff.exit_code == 0, chk_diff.output
    assert json.loads(chk_diff.stdout)["checkpoint_id"] == chk_id

    # Rollback restores exact pre-modification state and deletes created file.
    rb_res = runner.invoke(
        app,
        ["box", "rollback", "svc-a", "--checkpoint", chk_id, "--box-dir", str(box_dir)],
    )
    assert rb_res.exit_code == 0, rb_res.output
    rb_payload = json.loads(rb_res.stdout)
    assert rb_payload["status"] == "completed"
    assert rb_payload["verified"] is True
    assert rb_payload["restored_files"] == ["app.py"]
    assert rb_payload["removed_files"] == ["helper.py"]
    assert (ws / "app.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    assert not (ws / "helper.py").exists()
    # Original user directory still untouched after rollback.
    assert (original / "app.py").read_text(encoding="utf-8") == "VALUE = 1\n"


def test_repobox_cli_blocks_wrong_digest_moved_head_toctou_and_non_repair_branch(
    tmp_path: Path,
) -> None:
    runner = CliRunner()
    original = tmp_path / "adv_repo"
    _init_sample_git_repo(original)
    box_dir = tmp_path / "adv_box"
    box = RepoBox(box_dir)
    box.import_repo(original, project_id="adv-app")

    # 1. Plan on non-repair branch (feature/demo) -> wrong digest blocked first.
    plan_non_repair = runner.invoke(
        app,
        [
            "box",
            "plan",
            "adv-app",
            "--file",
            "app.py",
            "--content",
            "VALUE = 7\n",
            "--box-dir",
            str(box_dir),
        ],
    )
    assert plan_non_repair.exit_code == 0, plan_non_repair.output
    digest_nr = json.loads(plan_non_repair.stdout)["plan_digest"]

    wrong_digest = runner.invoke(
        app,
        ["box", "apply", "adv-app", "--digest", "f" * 64, "--box-dir", str(box_dir)],
    )
    assert wrong_digest.exit_code == 2
    assert json.loads(wrong_digest.stdout)["status"] == "blocked"

    # 2. Valid digest on non-repair branch MUST fail closed under RF-03.
    denied_branch = runner.invoke(
        app,
        ["box", "apply", "adv-app", "--digest", digest_nr, "--box-dir", str(box_dir)],
    )
    assert denied_branch.exit_code == 2
    denied_payload = json.loads(denied_branch.stdout)
    assert denied_payload["status"] == "failed"
    assert "repoforge/repair/" in denied_payload["reason"]

    # 3. Plan on repair branch, then move HEAD -> apply MUST block.
    plan_repair = runner.invoke(
        app,
        [
            "box",
            "plan",
            "adv-app",
            "--file",
            "app.py",
            "--content",
            "VALUE = 8\n",
            "--repair-task",
            "head-check",
            "--box-dir",
            str(box_dir),
        ],
    )
    assert plan_repair.exit_code == 0, plan_repair.output
    digest_r = json.loads(plan_repair.stdout)["plan_digest"]

    ws = box.workspace_path("adv-app")
    (ws / "README.md").write_text("# Updated\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=ws, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "move head"], cwd=ws, check=True, capture_output=True)

    moved_head = runner.invoke(
        app,
        ["box", "apply", "adv-app", "--digest", digest_r, "--box-dir", str(box_dir)],
    )
    assert moved_head.exit_code == 2
    moved_payload = json.loads(moved_head.stdout)
    assert moved_payload["status"] == "blocked"
    assert "HEAD changed" in moved_payload["reason"]

    # 4. Re-plan at new HEAD, then tamper app.py before apply -> TOCTOU blocked.
    plan_toctou = runner.invoke(
        app,
        [
            "box",
            "plan",
            "adv-app",
            "--file",
            "app.py",
            "--content",
            "VALUE = 9\n",
            "--box-dir",
            str(box_dir),
        ],
    )
    assert plan_toctou.exit_code == 0, plan_toctou.output
    digest_t = json.loads(plan_toctou.stdout)["plan_digest"]
    (ws / "app.py").write_text("VALUE = 555\n", encoding="utf-8")

    toctou_res = runner.invoke(
        app,
        ["box", "apply", "adv-app", "--digest", digest_t, "--box-dir", str(box_dir)],
    )
    assert toctou_res.exit_code == 2
    toctou_payload = json.loads(toctou_res.stdout)
    assert toctou_payload["status"] == "blocked"
    assert "pre-write content changed" in toctou_payload["reason"]


def test_repobox_rollback_detects_tampered_snapshot_traversal_and_non_repair_branch(
    tmp_path: Path,
) -> None:
    runner = CliRunner()
    original = tmp_path / "rb_repo"
    _init_sample_git_repo(original)
    box_dir = tmp_path / "rb_box"
    box = RepoBox(box_dir)
    box.import_repo(original, project_id="rb-app")

    proposal = box.propose_modifications(
        "rb-app",
        [{"type": "modify", "file": "app.py", "content": "VALUE = 77\n"}],
        repair_task="rb-sec",
    )
    applied = box.apply_proposal("rb-app", proposal, approved_digest=proposal["plan_digest"])
    assert applied["status"] == "completed"
    chk_id = applied["checkpoint_id"]

    # Traversal checkpoint ID rejected.
    trav = runner.invoke(
        app,
        ["box", "rollback", "rb-app", "--checkpoint", "../escape", "--box-dir", str(box_dir)],
    )
    assert trav.exit_code == 2

    # Tamper snapshot before-file -> rollback MUST fail closed without modifying workspace.
    snap_app = box_dir / "projects" / "rb-app" / "snapshots" / chk_id / "before" / "app.py"
    original_snap_bytes = snap_app.read_bytes()
    snap_app.write_text("VALUE = 666\n", encoding="utf-8")

    tampered = runner.invoke(
        app,
        ["box", "rollback", "rb-app", "--checkpoint", chk_id, "--box-dir", str(box_dir)],
    )
    assert tampered.exit_code == 2
    tampered_payload = json.loads(tampered.stdout)
    assert tampered_payload["status"] == "blocked"
    assert "integrity mismatch" in tampered_payload["reason"]
    assert (box.workspace_path("rb-app") / "app.py").read_text(encoding="utf-8") == "VALUE = 77\n"

    # Restore valid snapshot, switch workspace off repoforge/repair/* -> RF-03 blocks rollback.
    snap_app.write_bytes(original_snap_bytes)
    ws = box.workspace_path("rb-app")
    subprocess.run(["git", "checkout", "feature/demo"], cwd=ws, check=True, capture_output=True)
    off_branch = runner.invoke(
        app,
        ["box", "rollback", "rb-app", "--checkpoint", chk_id, "--box-dir", str(box_dir)],
    )
    assert off_branch.exit_code == 2
    assert "repoforge/repair/" in json.loads(off_branch.stdout)["reason"]


def test_repobox_nested_create_rollback_prunes_empty_dirs_and_blocks_delete(tmp_path: Path) -> None:
    original = tmp_path / "nest_repo"
    _init_sample_git_repo(original)
    box = RepoBox(tmp_path / "nest_box")
    box.import_repo(original, project_id="nest-app")

    # Delete action MUST fail closed under RF-06 (allow_delete=False)
    del_prop = box.propose_modifications(
        "nest-app",
        [{"type": "delete", "file": "app.py"}],
        repair_task="nest-check",
    )
    del_res = box.apply_proposal("nest-app", del_prop, approved_digest=del_prop["plan_digest"])
    assert del_res["status"] == "failed"
    assert (box.workspace_path("nest-app") / "app.py").is_file()

    # Nested create + rollback leaves clean working tree with empty dir pruned
    prop = box.propose_modifications(
        "nest-app",
        [{"type": "create", "file": "nested/sub/mod.py", "content": "X = 1\n"}],
    )
    applied = box.apply_proposal("nest-app", prop, approved_digest=prop["plan_digest"])
    assert applied["status"] == "completed"
    ws = box.workspace_path("nest-app")
    assert (ws / "nested" / "sub" / "mod.py").is_file()

    rb = box.rollback_checkpoint("nest-app", applied["checkpoint_id"])
    assert rb["status"] == "completed"
    assert not (ws / "nested").exists()
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=ws, capture_output=True, text=True, check=True
    )
    assert status.stdout.strip() == ""


def test_repobox_blocks_toctou_intra_repo_symlink_swap_before_apply(tmp_path: Path) -> None:
    original = tmp_path / "sym_repo"
    _init_sample_git_repo(original)
    box = RepoBox(tmp_path / "sym_box")
    box.import_repo(original, project_id="sym-app")

    proposal = box.propose_modifications(
        "sym-app",
        [{"type": "modify", "file": "app.py", "content": "VALUE = 77\n"}],
        repair_task="sym-guard",
    )
    ws = box.workspace_path("sym-app")
    # Swap app.py for an intra-repo symlink pointing to README.md after proposal was hashed.
    (ws / "app.py").unlink()
    (ws / "app.py").symlink_to(ws / "README.md")

    blocked = box.apply_proposal("sym-app", proposal, approved_digest=proposal["plan_digest"])
    assert blocked["status"] == "blocked"
    assert "symlink" in blocked["reason"]
