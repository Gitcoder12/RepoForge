import pytest

from repoforge.ironbox.policy import IronBoxPolicy


def test_default_policy_is_networkless_and_read_only():
    spec = IronBoxPolicy().to_runtime_spec()
    assert spec["network"] == "none"
    assert spec["rootfs_read_only"] is True
    assert spec["mount_host_home"] is False


@pytest.mark.parametrize("kwargs", [
    {"network_enabled": True},
    {"read_only_root": False},
    {"allow_host_home": True},
    {"allow_docker_socket": True},
    {"cpu_limit": 0},
    {"memory_mb": 32},
    {"pids_limit": 1},
    {"timeout_seconds": 0},
    {"writable_paths": ("../outside",)},
    {"writable_paths": ("/etc",)},
    {"writable_paths": (".",)},
    {"writable_paths": (r"..\\outside",)},
    {"writable_paths": (r"C:\\Windows",)},
])
def test_rejects_unsafe_policy(kwargs):
    with pytest.raises(ValueError):
        IronBoxPolicy(**kwargs).to_runtime_spec()


def test_allows_narrow_relative_workspace_mounts():
    spec = IronBoxPolicy(writable_paths=("workspace/output",)).to_runtime_spec()
    assert spec["writable_paths"] == ["workspace/output"]
