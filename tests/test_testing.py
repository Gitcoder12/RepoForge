"""Tests for safe test discovery and fail-closed execution."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

import repoforge.testing as testing_module
from repoforge.testing import TestForge


def test_testforge_plans_python_tests_without_executing(tmp_path: Path, monkeypatch) -> None:
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_sample.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    def unexpected_popen(*args, **kwargs):
        raise AssertionError("plan-only mode must not execute repository code")

    monkeypatch.setattr(subprocess, "Popen", unexpected_popen)
    report = TestForge(tmp_path).run()

    assert report["mode"] == "plan_only"
    assert report["status"] == "planned"
    assert report["execution_is_sandboxed"] is False
    assert "execution is disabled" in report["warning"].lower()
    assert report["commands"][0]["ecosystem"] == "python"
    assert report["commands"][0]["command"][-2:] == ["pytest", "-q"]


def test_testforge_detects_go_and_javascript_test_commands(tmp_path: Path) -> None:
    (tmp_path / "go.mod").write_text("module example\n", encoding="utf-8")
    (tmp_path / "service_test.go").write_text("package example\n", encoding="utf-8")
    (tmp_path / "package.json").write_text('{"scripts":{"test":"vitest run"}}', encoding="utf-8")
    (tmp_path / "app.test.ts").write_text("export {}\n", encoding="utf-8")

    commands = TestForge(tmp_path).plan()["commands"]

    assert {item["ecosystem"] for item in commands} == {"go", "javascript"}
    assert any(item["command"] == ["go", "test", "./..."] for item in commands)
    assert any(item["command"] == ["npm", "test"] for item in commands)


def test_testforge_skips_dependency_folders_and_bounds_scan(tmp_path: Path) -> None:
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "dependency_test.go").write_text(
        "package dependency\n", encoding="utf-8"
    )
    (tmp_path / "one.py").write_text("print('one')\n", encoding="utf-8")
    (tmp_path / "two.py").write_text("print('two')\n", encoding="utf-8")

    report = TestForge(tmp_path, max_files=1).plan()

    assert report["scan"]["truncated"] is True
    assert report["scan"]["complete"] is False
    assert report["scan"]["files_scanned"] == 1
    assert report["status"] == "scan_incomplete"


def test_testforge_does_not_follow_symlink_directories(tmp_path: Path) -> None:
    external = tmp_path.parent / "testforge-external"
    external.mkdir(exist_ok=True)
    (external / "external_test.go").write_text("package external\n", encoding="utf-8")
    (tmp_path / "linked").symlink_to(external, target_is_directory=True)

    report = TestForge(tmp_path).plan()

    assert report["status"] == "no_tests_detected"
    assert report["scan"]["complete"] is True


def test_testforge_returns_no_tests_for_empty_repository(tmp_path: Path) -> None:
    report = TestForge(tmp_path).plan()

    assert report["status"] == "no_tests_detected"
    assert report["commands"] == []


def test_testforge_blocks_unisolated_execution(tmp_path: Path, monkeypatch) -> None:
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_sample.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    def unexpected_popen(*args, **kwargs):
        raise AssertionError("unisolated execution must fail closed")

    monkeypatch.setattr(subprocess, "Popen", unexpected_popen)
    report = TestForge(tmp_path).run(execute=True)

    assert report["status"] == "blocked_unisolated"
    assert report["execution_blocked"] is True
    assert report["mode"] == "plan_only"
    assert "No repository-controlled command was started" in report["warning"]
    assert "results" not in report


def test_testforge_does_not_execute_after_incomplete_scan(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "one.py").write_text("print('one')\n", encoding="utf-8")
    (tmp_path / "two.py").write_text("print('two')\n", encoding="utf-8")

    def unexpected_popen(*args, **kwargs):
        raise AssertionError("incomplete scans must never execute a partial plan")

    monkeypatch.setattr(subprocess, "Popen", unexpected_popen)
    report = TestForge(tmp_path, max_files=1).run(execute=True)

    assert report["status"] == "scan_incomplete"
    assert report["mode"] == "plan_only"
    assert "results" not in report


def test_testforge_rejects_invalid_timeout_and_execute_type(tmp_path: Path) -> None:
    runner = TestForge(tmp_path)

    with pytest.raises(ValueError, match="timeout"):
        runner.run(timeout=0)
    with pytest.raises(ValueError, match="execute"):
        runner.run(execute="yes")


def test_testforge_filters_common_credentials(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "secret")
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    monkeypatch.setenv("DATABASE_URL", "postgres://user:secret@example/db")
    monkeypatch.setenv("DOCKER_AUTH_CONFIG", '{"auths":{"registry":{"auth":"secret"}}}')
    monkeypatch.setenv("PATH", "/usr/bin")

    environment = TestForge._safe_environment()

    assert "OPENAI_API_KEY" not in environment
    assert "GITHUB_TOKEN" not in environment
    assert "DATABASE_URL" not in environment
    assert "DOCKER_AUTH_CONFIG" not in environment
    assert environment["PATH"] == "/usr/bin"


def test_testforge_finds_root_python_tests_when_tests_directory_is_empty(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "test_root.py").write_text("def test_root():\n    assert True\n", encoding="utf-8")

    report = TestForge(tmp_path).plan()

    assert any(item["ecosystem"] == "python" for item in report["commands"])


def test_testforge_detects_javascript_tests_in_dunder_tests(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text('{"scripts":{"test":"jest"}}', encoding="utf-8")
    test_dir = tmp_path / "src" / "__tests__"
    test_dir.mkdir(parents=True)
    (test_dir / "widget.js").write_text("module.exports = 1\n", encoding="utf-8")

    commands = TestForge(tmp_path).plan()["commands"]

    assert any(item["ecosystem"] == "javascript" for item in commands)


def test_testforge_detects_maven_tests_in_nested_module(tmp_path: Path) -> None:
    module = tmp_path / "service"
    test_dir = module / "src" / "test" / "java"
    test_dir.mkdir(parents=True)
    (module / "pom.xml").write_text("<project/>\n", encoding="utf-8")
    (test_dir / "ServiceTest.java").write_text("class ServiceTest {}\n", encoding="utf-8")

    commands = TestForge(tmp_path).plan()["commands"]

    assert any(
        item["command"] == ["mvn", "-q", "-f", "service/pom.xml", "test"] for item in commands
    )


def test_testforge_detects_gradle_tests_in_nested_module(tmp_path: Path) -> None:
    wrapper = "gradlew.bat" if os.name == "nt" else "gradlew"
    (tmp_path / wrapper).write_text("@echo off\r\nexit /b 0\r\n", encoding="utf-8")
    test_dir = tmp_path / "service" / "src" / "test" / "java"
    test_dir.mkdir(parents=True)
    (test_dir / "ServiceTest.java").write_text("class ServiceTest {}\n", encoding="utf-8")

    commands = TestForge(tmp_path).plan()["commands"]

    assert any(item["ecosystem"] == "java-gradle" for item in commands)


def test_testforge_detects_dotnet_slnx_and_uses_explicit_target(tmp_path: Path) -> None:
    (tmp_path / "App.slnx").write_text("<Solution/>\n", encoding="utf-8")
    project = tmp_path / "src" / "App" / "App.csproj"
    project.parent.mkdir(parents=True)
    project.write_text("<Project/>\n", encoding="utf-8")

    commands = TestForge(tmp_path).plan()["commands"]

    assert any(item["command"] == ["dotnet", "test", "App.slnx", "--nologo"] for item in commands)


def test_testforge_uses_windows_process_tree_termination(monkeypatch) -> None:
    class Process:
        pid = 321
        killed = False

        def poll(self):
            return None

        def kill(self):
            self.killed = True

    process = Process()
    captured = {}

    def fake_taskkill(command, **kwargs):
        captured["command"] = command
        captured.update(kwargs)
        return subprocess.CompletedProcess(command, 1, stdout="", stderr="denied")

    monkeypatch.setattr(testing_module.os, "name", "nt")
    monkeypatch.setattr(subprocess, "run", fake_taskkill)

    TestForge._kill_process(process)

    assert captured["command"] == ["taskkill", "/PID", "321", "/T", "/F"]
    assert captured["timeout"] == 10
    assert process.killed is True


def test_testforge_detects_linux_kselftest_target_without_running_make(tmp_path, monkeypatch):
    (tmp_path / "Makefile").write_text(
        "kselftest: headers\n\t@echo run kernel selftests\n",
        encoding="utf-8",
    )

    def unexpected_popen(*args, **kwargs):
        raise AssertionError("Makefiles must never be executed during discovery")

    monkeypatch.setattr(subprocess, "Popen", unexpected_popen)
    report = TestForge(tmp_path).plan()

    make_commands = [item for item in report["commands"] if item["ecosystem"] == "make"]
    assert len(make_commands) == 1
    assert make_commands[0]["command"] == ["make", "kselftest"]
    assert "static text inspection only" in make_commands[0]["reason"]


def test_testforge_detects_lite_test_target_in_makefile(tmp_path):
    (tmp_path / "Makefile").write_text(
        ".PHONY: clean lite-test\nlite-test: all\n\t./debian/tests/lite-test\n",
        encoding="utf-8",
    )
    report = TestForge(tmp_path).plan()
    make_commands = [item for item in report["commands"] if item["ecosystem"] == "make"]
    assert [item["command"] for item in make_commands] == [["make", "lite-test"]]


def test_testforge_ignores_makefile_comments_phony_and_assignments(tmp_path):
    (tmp_path / "Makefile").write_text(
        "# kselftest: comment only\n.PHONY: test\ntest := not-a-target\nall: build\n",
        encoding="utf-8",
    )
    report = TestForge(tmp_path).plan()
    assert not any(item["ecosystem"] == "make" for item in report["commands"])
    assert report["status"] == "no_tests_detected"


def test_testforge_detects_standalone_node_tests_without_package_json(tmp_path):
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "site.test.cjs").write_text("const test = require('node:test');\n")
    (tests_dir / "extra.test.mjs").write_text("import test from 'node:test';\n")

    report = TestForge(tmp_path).plan()
    js_cmds = [item for item in report["commands"] if item["ecosystem"] == "javascript"]
    assert len(js_cmds) == 1
    assert js_cmds[0]["command"] == [
        "node",
        "--test",
        "tests/extra.test.mjs",
        "tests/site.test.cjs",
    ]
    assert report["status"] == "planned"


def test_testforge_detects_cmake_ctest_projects(tmp_path):
    (tmp_path / "CMakeLists.txt").write_text(
        "cmake_minimum_required(VERSION 3.18)\nproject(demo)\nenable_testing()\n",
        encoding="utf-8",
    )
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_core.cpp").write_text("int main() { return 0; }\n", encoding="utf-8")

    report = TestForge(tmp_path).plan()
    cpp_cmds = [item for item in report["commands"] if item["ecosystem"] == "cpp"]
    assert len(cpp_cmds) == 1
    assert cpp_cmds[0]["command"] == ["ctest", "--test-dir", "build", "--output-on-failure"]
    assert report["status"] == "planned"
