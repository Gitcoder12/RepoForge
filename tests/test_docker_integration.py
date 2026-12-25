"""Container-gated integration tests for RepoForge's DockerSandbox.

These tests exercise a live Docker daemon when available (testing `--network=none`,
`--read-only`, and pytest inside `/workspace:ro`) and skip cleanly when Docker is
not running on the host/CI runner.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from repoforge.sandbox import DockerSandbox, DockerSandboxConfig

_DOCKER_OK, _DOCKER_DETAIL = DockerSandbox.is_available(timeout=3.0)


@pytest.mark.docker
@pytest.mark.skipif(not _DOCKER_OK, reason=f"Docker daemon unavailable: {_DOCKER_DETAIL}")
def test_live_docker_sandbox_enforces_readonly_network_none_and_runs_python(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "fixture_repo"
    repo.mkdir()
    (repo / "check_env.py").write_text(
        "import socket\n"
        "from pathlib import Path\n"
        "# 1. Rootfs / workspace must be read-only\n"
        "try:\n"
        "    Path('/workspace/pwned.txt').write_text('no')\n"
        "    raise SystemExit(10)\n"
        "except OSError:\n"
        "    pass\n"
        "# 2. Network egress must fail under --network=none\n"
        "try:\n"
        "    s = socket.create_connection(('1.1.1.1', 80), timeout=1)\n"
        "    s.close()\n"
        "    raise SystemExit(11)\n"
        "except OSError:\n"
        "    pass\n"
        "print('SANDBOX_ENFORCED_OK')\n",
        encoding="utf-8",
    )
    sbx = DockerSandbox(DockerSandboxConfig(image="python:3.12-slim", timeout_seconds=30))
    res = sbx.run(repo, ["python", "/workspace/check_env.py"])
    if res["status"] == "failed" and "Unable to find image" in res.get("output", ""):
        pytest.skip("python:3.12-slim image not cached locally")
    assert res["status"] == "passed", res
    assert "SANDBOX_ENFORCED_OK" in res["output"]
