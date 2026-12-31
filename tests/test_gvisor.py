import subprocess

from repoforge.gvisor import GVisorSandbox


def test_gvisor_command_explicitly_selects_runsc(tmp_path):
    sandbox = GVisorSandbox()
    command = sandbox.build_command(tmp_path, ["python", "-m", "pytest"])
    assert "--runtime=runsc" in command
    assert "--network=none" in command
    assert "--read-only" in command


def test_gvisor_missing_runtime_fails_closed(monkeypatch):
    monkeypatch.setattr("repoforge.gvisor.shutil.which", lambda _: "/usr/bin/docker")
    monkeypatch.setattr(
        "repoforge.gvisor.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 0, stdout='{"runc":{}}', stderr=""
        ),
    )
    available, reason = GVisorSandbox.is_gvisor_available()
    assert available is False
    assert "not registered" in reason
