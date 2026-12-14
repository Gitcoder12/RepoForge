import subprocess

import pytest

from repoforge.policy import PolicyEngine


def _git_repo(path, branch="repoforge/repair/policy-test"):
    subprocess.run(["git", "init", "-b", branch], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "tests@example.invalid"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "RepoForge Tests"], cwd=path, check=True)
    (path / "tracked.txt").write_text("baseline", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-m", "baseline"], cwd=path, check=True, capture_output=True)


def test_dirty_worktree_is_denied_without_staging_user_changes(tmp_path):
    _git_repo(tmp_path)
    (tmp_path / "user.txt").write_text("keep me", encoding="utf-8")
    result = PolicyEngine(tmp_path).check_repository()
    assert not result.allowed
    assert result.rule_id == "RF-02"
    assert (tmp_path / "user.txt").read_text(encoding="utf-8") == "keep me"


def test_non_repair_branch_is_denied(tmp_path):
    _git_repo(tmp_path, branch="feature/policy-test")
    result = PolicyEngine(tmp_path).check_repository()
    assert not result.allowed
    assert result.rule_id == "RF-03"


def test_protected_branch_is_denied(tmp_path):
    _git_repo(tmp_path, branch="main")
    result = PolicyEngine(tmp_path).check_repository()
    assert not result.allowed
    assert result.rule_id == "RF-03"


def test_exact_path_approval_required_for_mutation():
    policy = PolicyEngine(".")
    action = {"type": "modify", "file": "src/example.py", "content": "pass"}
    assert not policy.evaluate_action(action).allowed
    assert policy.evaluate_action(action, approved_paths={"src/example.py"}).allowed


def test_delete_requires_separate_approval():
    policy = PolicyEngine(".")
    action = {"type": "delete", "file": "old.py"}
    assert not policy.evaluate_action(action, approved_paths={"old.py"}).allowed
    assert policy.evaluate_action(action, approved_paths={"old.py"}, allow_delete=True).allowed


def test_absolute_and_parent_traversal_paths_are_denied():
    policy = PolicyEngine(".")
    assert not policy.evaluate_action({"type": "modify", "file": "../secret"}).allowed
    assert not policy.evaluate_action({"type": "modify", "file": "/tmp/secret"}).allowed

@pytest.mark.parametrize(
    "filepath",
    [
        "",
        "   ",
        "../secret.txt",
        r"..\\secret.txt",
        "nested/../../secret.txt",
        r"nested\\..\\..\\secret.txt",
        "/tmp/secret.txt",
        r"\\\\server\\share\\secret.txt",
        r"C:\\Windows\\system.ini",
        r"C:relative-secret.txt",
        r"\\rooted\\secret.txt",
        "nul\\x00byte.txt",
        "CON",
        "con.txt",
        "NUL.log",
        "AUX",
        "COM1",
        "LPT9.txt",
        r"folder\\NUL\\payload.txt",
        "report.txt:alternate-stream",
        "trailing-dot.",
        "trailing-space ",
        "bad<name>.txt",
    ],
)
def test_policy_rejects_posix_and_windows_traversal_forms(filepath):
    result = PolicyEngine(".").evaluate_action(
        {"type": "create", "file": filepath, "content": "blocked"}
    )
    assert not result.allowed
    assert result.rule_id == "RF-04"

