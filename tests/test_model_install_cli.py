"""Tests for the explicit local Ollama model installer command."""

from __future__ import annotations

from types import SimpleNamespace

from typer.testing import CliRunner

from repoforge.cli import app

runner = CliRunner()


def test_model_install_invokes_ollama_with_one_model(monkeypatch):
    captured = {}
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/ollama")

    def fake_run(args, check, timeout):
        captured["args"] = args
        captured["check"] = check
        captured["timeout"] = timeout
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr("subprocess.run", fake_run)
    result = runner.invoke(app, ["model-install", "qwen2.5:7b"])

    assert result.exit_code == 0, result.output
    assert captured == {
        "args": ["/usr/bin/ollama", "pull", "qwen2.5:7b"],
        "check": False,
        "timeout": 1800,
    }
    assert "Model installed: qwen2.5:7b" in result.output


def test_model_install_reports_missing_ollama(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _name: None)
    result = runner.invoke(app, ["model-install", "llama3.2"])

    assert result.exit_code == 2
    assert "Install Ollama first" in result.output


def test_model_install_rejects_option_like_or_invalid_model_tags(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _name: "/usr/bin/ollama")
    result = runner.invoke(app, ["model-install", "bad tag"])

    assert result.exit_code == 2
    assert "Invalid model tag" in result.output


def test_model_install_reports_ollama_failure(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda _name: "/usr/bin/ollama")
    monkeypatch.setattr(
        "subprocess.run",
        lambda *_args, **_kwargs: SimpleNamespace(returncode=1),
    )
    result = runner.invoke(app, ["model-install", "llama3.2"])

    assert result.exit_code == 1
    assert "could not install" in result.output


def test_model_install_stops_after_download_timeout(monkeypatch):
    import subprocess

    monkeypatch.setattr("shutil.which", lambda _name: "/usr/bin/ollama")

    def timeout(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(["ollama", "pull"], timeout=1800)

    monkeypatch.setattr("subprocess.run", timeout)
    result = runner.invoke(app, ["model-install", "llama3.2", "--timeout", "10"])

    assert result.exit_code == 1
    assert "download exceeded the 10-second limit" in result.output
