"""Security hygiene, bounded catalog read, and plan-digest approval tests (RF-1 / RF-2)."""

from __future__ import annotations

import ast
import io
from pathlib import Path
from unittest.mock import patch

import pytest

from repoforge import model_discovery
from repoforge.plan_digest import (
    build_checkpoint_manifest,
    compute_file_sha256,
    compute_plan_digest,
    verify_plan_approval,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_no_os_system_calls_remain_under_src() -> None:
    offenders: list[str] = []
    for py_file in (REPO_ROOT / "src").rglob("*.py"):
        tree = ast.parse(
            py_file.read_text(encoding="utf-8", errors="ignore"), filename=str(py_file)
        )
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "system"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "os"
            ):
                offenders.append(f"{py_file.relative_to(REPO_ROOT)}:{node.lineno}")
    assert offenders == [], f"Unexpected os.system() calls found in: {offenders}"


def test_model_discovery_rejects_oversized_catalog_response() -> None:
    class OversizedResponse(io.BytesIO):
        status = 200

        def __enter__(self) -> OversizedResponse:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    oversized = OversizedResponse(b"{" + (b" " * (model_discovery.MAX_CATALOG_BYTES + 16)))
    with (
        patch.object(model_discovery, "urlopen", return_value=oversized),
        pytest.raises(RuntimeError, match="exceeded"),
    ):
        model_discovery.fetch_json(model_discovery.OPENROUTER_MODELS_URL)


def test_plan_digest_approval_enforces_digest_head_and_prewrite_hashes(tmp_path: Path) -> None:
    target = tmp_path / "module.py"
    target.write_text("VALUE = 1\n", encoding="utf-8")
    before = {"module.py": compute_file_sha256(target)}
    actions = [{"action": "modify", "file": "module.py", "content": "VALUE = 2\n"}]
    digest = compute_plan_digest(
        base_git_sha="abc123",
        actions=actions,
        before_hashes=before,
    )

    ok = verify_plan_approval(
        repo_root=tmp_path,
        approved_digest=digest,
        expected_base_sha="abc123",
        current_base_sha="abc123",
        actions=actions,
        expected_before_hashes=before,
    )
    assert ok.valid is True

    wrong_digest = verify_plan_approval(
        repo_root=tmp_path,
        approved_digest="0" * 64,
        expected_base_sha="abc123",
        current_base_sha="abc123",
        actions=actions,
        expected_before_hashes=before,
    )
    assert wrong_digest.valid is False
    assert "digest" in wrong_digest.reason

    moved_head = verify_plan_approval(
        repo_root=tmp_path,
        approved_digest=digest,
        expected_base_sha="abc123",
        current_base_sha="def456",
        actions=actions,
        expected_before_hashes=before,
    )
    assert moved_head.valid is False
    assert "HEAD" in moved_head.reason

    # Simulate TOCTOU file mutation after approval was calculated.
    target.write_text("VALUE = 999\n", encoding="utf-8")
    stale_file = verify_plan_approval(
        repo_root=tmp_path,
        approved_digest=digest,
        expected_base_sha="abc123",
        current_base_sha="abc123",
        actions=actions,
        expected_before_hashes=before,
    )
    assert stale_file.valid is False
    assert "pre-write content changed" in stale_file.reason

    manifest = build_checkpoint_manifest(
        base_git_sha="abc123",
        plan_digest=digest,
        before_hashes=before,
        after_hashes={"module.py": compute_file_sha256(target)},
        validation_passed=True,
    )
    assert manifest["schema_version"] == "1.0"
    assert manifest["plan_digest"] == digest
    assert manifest["touched_paths"] == ["module.py"]
    assert manifest["validation_passed"] is True
