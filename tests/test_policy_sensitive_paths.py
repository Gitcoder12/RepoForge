from __future__ import annotations

import pytest

from repoforge.policy import PolicyEngine


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".env.production",
        "config/.env.local",
        ".git/config",
        ".ssh/id_ed25519",
        ".aws/credentials",
        ".npmrc",
        ".pypirc",
        ".netrc",
        "secrets/provider.json",
        "service-account.json",
        "config/credentials.json",
        ".github/workflows/ci.yml",
    ],
)
def test_mutation_policy_denies_sensitive_paths(path: str) -> None:
    policy = PolicyEngine(".")
    result = policy.evaluate_action(
        {"type": "modify", "file": path, "content": "replacement"},
        approved_paths={path},
        dry_run=False,
    )

    assert not result.allowed
    assert result.rule_id == "RF-13"
    assert result.path == path


@pytest.mark.parametrize(
    "path",
    [
        "src/repoforge/policy.py",
        "docs/security-model.md",
        "tests/test_policy_engine.py",
        ".github/ISSUE_TEMPLATE/bug.yml",
    ],
)
def test_mutation_policy_allows_ordinary_project_paths(path: str) -> None:
    policy = PolicyEngine(".")
    result = policy.evaluate_action(
        {"type": "modify", "file": path, "content": "replacement"},
        approved_paths={path},
        dry_run=False,
    )

    assert result.allowed
    assert result.rule_id == "RF-00"


@pytest.mark.parametrize(
    "path",
    [
        ".",
        "./",
        "notes.txt:alternate",
        "CON",
        "nested/AUX.log",
        "trailing-dot.",
        "trailing-space ",
    ],
)
def test_mutation_policy_rejects_windows_path_aliases_as_invalid_paths(path: str) -> None:
    policy = PolicyEngine(".")
    result = policy.evaluate_action(
        {"type": "modify", "file": path, "content": "replacement"},
        approved_paths={path},
        dry_run=False,
    )

    assert not result.allowed
    assert result.rule_id == "RF-04"
