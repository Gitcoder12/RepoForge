import asyncio
from pathlib import Path
from threading import Barrier
from unittest.mock import AsyncMock, patch

from typer.testing import CliRunner

from repoforge import __version__
from repoforge.cli import app
from repoforge.orchestrator import AIOrchestrator
from repoforge.providers.mock import MockProvider


def test_package_version_and_cli_help() -> None:
    assert __version__ == "0.6.0"
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "validate" in result.stdout
    assert "index" in result.stdout
    assert "version" in result.stdout
    assert "providers" in result.stdout
    assert "generate" in result.stdout
    assert "blacksmith" in result.stdout
    assert "megazords" in result.stdout
    assert "random-check" in result.stdout
    assert "memory" in result.stdout


def test_offline_provider_orchestration() -> None:
    orchestrator = AIOrchestrator()
    provider = MockProvider("offline result")
    orchestrator.register("mock", provider)
    orchestrator.pm.enable("mock")

    assert orchestrator.generate("hello") == "offline result"
    assert provider.calls[0]["prompt"] == "hello"


def test_crucible_uses_the_same_provider_contract_and_redacts_secrets() -> None:
    from repoforge.security.crucible import Crucible

    wrapped = MockProvider("safe response")
    guarded = Crucible(wrapped)
    result = guarded.generate("token sk-abcdefghijklmnopqrstuvwxyz0123456789 is present")

    assert result == "safe response"
    assert wrapped.calls[0]["prompt"] == ("token [REDACTED_BY_CRUCIBLE] is present")


def test_crucible_blocks_dangerous_provider_output() -> None:
    from repoforge.security.crucible import Crucible

    guarded = Crucible(MockProvider("rm -rf /"))
    assert guarded.generate("write a harmless summary").startswith("ERROR: Response blocked")


def test_validator_rejects_symlink_escape(tmp_path) -> None:
    from repoforge.validator import Validator

    repository = tmp_path / "repository"
    repository.mkdir()
    outside_file = tmp_path / "outside.py"
    outside_file.write_text("print('outside')\n", encoding="utf-8")
    (repository / "escape.py").symlink_to(outside_file)

    result = asyncio.run(Validator(str(repository)).validate())

    assert result["passed"] is False
    assert result["reason"] == "invalid_paths"
    assert result["invalid_paths"][0]["file"] == "escape.py"


def test_orchestrator_requires_explicit_choice_when_multiple_providers_are_enabled() -> None:
    import pytest

    orchestrator = AIOrchestrator()
    orchestrator.register("first", MockProvider("first result"))
    orchestrator.register("second", MockProvider("second result"))
    orchestrator.pm.enable("first")
    orchestrator.pm.enable("second")

    with pytest.raises(ValueError, match="Specify a provider"):
        orchestrator.generate("hello")

    assert orchestrator.generate("hello", provider="second") == "second result"


def test_validator_rejects_self_referential_python_symlink(tmp_path) -> None:
    from repoforge.validator import Validator

    repository = tmp_path / "repository"
    repository.mkdir()
    loop = repository / "loop.py"
    loop.symlink_to(loop)

    result = asyncio.run(Validator(str(repository)).validate())

    assert result["passed"] is False
    assert result["reason"] == "invalid_paths"
    assert result["invalid_paths"][0]["file"] == "loop.py"


def test_cli_shows_validation_diagnostics(tmp_path) -> None:
    result_data = {
        "passed": False,
        "reason": "pytest_failed",
        "results": [{"file": "src/example.py", "error": "syntax error"}],
        "invalid_paths": [],
        "output": "1 failed",
        "test_run": {"status": "failed"},
    }
    with patch(
        "repoforge.cli.Validator.validate",
        new=AsyncMock(return_value=result_data),
    ):
        result = CliRunner().invoke(app, ["validate", str(tmp_path)])

    assert result.exit_code == 1
    assert "src/example.py: syntax error" in result.output
    assert "1 failed" in result.output


def test_validator_does_not_execute_target_tests_by_default(tmp_path, monkeypatch) -> None:
    from repoforge.validator import Validator

    (tmp_path / "safe.py").write_text("VALUE = 1\n", encoding="utf-8")
    create_process = AsyncMock(side_effect=AssertionError("pytest must not run by default"))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", create_process)

    result = asyncio.run(Validator(str(tmp_path)).validate())

    assert result["passed"] is True
    assert result["test_run"]["status"] == "skipped"
    create_process.assert_not_awaited()


def test_validator_blocks_target_test_execution_without_isolation(tmp_path, monkeypatch) -> None:
    from repoforge.validator import Validator

    (tmp_path / "safe.py").write_text("VALUE = 1\n", encoding="utf-8")
    create_process = AsyncMock(side_effect=AssertionError("pytest must not execute"))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", create_process)

    result = asyncio.run(Validator(str(tmp_path)).validate(run_tests=True))

    assert result["passed"] is False
    assert result["reason"] == "test_execution_blocked"
    assert result["test_run"]["status"] == "blocked_unisolated"
    create_process.assert_not_awaited()


def test_validator_cli_returns_nonzero_when_test_execution_is_blocked(tmp_path) -> None:
    result = CliRunner().invoke(app, ["validate", str(tmp_path), "--run-tests"])

    assert result.exit_code == 2
    assert "blocked" in result.output.lower()


def test_validator_rejects_invalid_target_and_timeout(tmp_path) -> None:
    import pytest

    from repoforge.validator import Validator

    validator = Validator(str(tmp_path))
    (tmp_path / "note.txt").write_text("not python", encoding="utf-8")

    invalid_target = asyncio.run(validator.validate(target_files=["note.txt"]))
    assert invalid_target["passed"] is False
    assert invalid_target["reason"] == "invalid_paths"

    with pytest.raises(ValueError, match="test_timeout"):
        asyncio.run(validator.validate(test_timeout=0))


def test_orchestrator_registers_and_enables_explicit_real_provider():
    orchestrator = AIOrchestrator()
    provider = MockProvider("adapter result")

    with patch("repoforge.providers.factory.ProviderFactory.get", return_value=provider) as build:
        registered = orchestrator.register_real_provider(
            "DeepSeek",
            model="deepseek-flash",
            timeout=30.0,
        )

    build.assert_called_once_with(
        "deepseek",
        model="deepseek-flash",
        timeout=30.0,
    )
    assert registered is provider
    assert orchestrator.providers["deepseek"] is provider
    assert "deepseek" in orchestrator.pm.enabled
    assert orchestrator.generate("hello", provider="deepseek") == "adapter result"


def test_orchestrator_rejects_duplicate_real_provider_registration():
    import pytest

    orchestrator = AIOrchestrator()
    orchestrator.register("deepseek", MockProvider("existing"))

    with pytest.raises(ValueError, match="already registered"):
        orchestrator.register_real_provider("deepseek")


def test_generate_cli_uses_the_orchestrator_for_explicit_provider():
    with (
        patch("repoforge.orchestrator.AIOrchestrator.register_real_provider") as register,
        patch(
            "repoforge.orchestrator.AIOrchestrator.generate",
            return_value="integrated provider response",
        ) as generate,
    ):
        result = CliRunner().invoke(
            app,
            [
                "generate",
                "review this patch",
                "--provider",
                "deepseek",
                "--model",
                "deepseek-flash",
                "--timeout",
                "20",
                "--max-tokens",
                "1024",
            ],
        )

    assert result.exit_code == 0
    assert result.stdout.strip() == "integrated provider response"
    register.assert_called_once_with("deepseek", model="deepseek-flash", timeout=20.0)
    generate.assert_called_once_with(
        "review this patch",
        provider="deepseek",
        max_tokens=1024,
    )


def test_validate_cli_only_reports_failed_files_and_shows_threats(tmp_path) -> None:
    threat_message = "REVIEW: Potentially destructive operation 'subprocess.run()' at line 4"
    result_data = {
        "passed": False,
        "reason": "validation_failed",
        "results": [
            {"file": "safe.py", "passed": True},
            {
                "file": "review.py",
                "passed": False,
                "threats": [threat_message],
            },
            {"file": "broken.py", "passed": False, "error": "line 2: invalid syntax"},
        ],
        "invalid_paths": [{"file": "escape.py", "error": "path escapes repository root"}],
        "test_run": {"status": "not_started"},
    }
    with patch(
        "repoforge.cli.Validator.validate",
        new=AsyncMock(return_value=result_data),
    ):
        result = CliRunner().invoke(app, ["validate", str(tmp_path)])

    assert result.exit_code == 1
    assert "safe.py" not in result.output
    assert "review.py: REVIEW: Potentially destructive operation" in result.output
    assert "broken.py: line 2: invalid syntax" in result.output
    assert "escape.py: path escapes repository root" in result.output


def test_large_static_validation_runs_concurrently_and_keeps_all_results(tmp_path):
    from repoforge.validator import Validator

    for index in range(12):
        (tmp_path / f"module_{index:02}.py").write_text(f"VALUE = {index}\n", encoding="utf-8")

    validator = Validator(str(tmp_path))
    barrier = Barrier(2)

    def concurrent_check(path):
        barrier.wait(timeout=3)
        return {"file": path.name, "passed": True}

    validator._check_syntax = concurrent_check
    result = asyncio.run(validator.validate(run_tests=False))

    assert result["passed"] is True
    assert len(result["results"]) == 12
    assert {row["file"] for row in result["results"]} == {
        f"module_{index:02}.py" for index in range(12)
    }


def test_testforge_cli_returns_nonzero_when_execution_is_blocked(tmp_path) -> None:
    result = CliRunner().invoke(app, ["test", str(tmp_path), "--execute"])

    assert result.exit_code == 1
    assert "blocked_unisolated" in result.output


def test_forge_rejects_target_test_execution_before_planning(tmp_path) -> None:
    import pytest

    from repoforge.forge import ForgeWorkflow

    with pytest.raises(ValueError, match="verified OS isolation backend"):
        ForgeWorkflow().run(
            tmp_path,
            "inspect this repository",
            provider="mock",
            apply=True,
            run_tests=True,
        )


def test_legacy_utils_validator_fails_closed_without_subprocess(tmp_path, monkeypatch) -> None:
    from importlib.util import module_from_spec, spec_from_file_location

    legacy_path = Path(__file__).resolve().parents[1] / "src" / "utils" / "validator.py"
    spec = spec_from_file_location("repoforge_legacy_utils_validator", legacy_path)
    assert spec is not None and spec.loader is not None
    legacy_module = module_from_spec(spec)
    spec.loader.exec_module(legacy_module)
    LegacyValidator = legacy_module.Validator

    create_process = AsyncMock(side_effect=AssertionError("legacy pytest must not execute"))
    monkeypatch.setattr(asyncio, "create_subprocess_exec", create_process)

    result = asyncio.run(LegacyValidator(str(tmp_path)).validate())

    assert result["passed"] is False
    assert result["reason"] == "test_execution_blocked"
    create_process.assert_not_awaited()


def test_blacksmith_cli_passes_explicit_file_limit(tmp_path, monkeypatch) -> None:
    from repoforge import blacksmith as blacksmith_module

    captured = {}

    class FakeBlacksmith:
        def __init__(self, repo_path, *, max_files):
            captured["repo_path"] = repo_path
            captured["max_files"] = max_files

        def run(self, *, apply_fixes=False):
            return {"repository": "fixture", "mode": "dry_run"}

    monkeypatch.setattr(blacksmith_module, "Blacksmith", FakeBlacksmith)
    result = CliRunner().invoke(app, ["blacksmith", str(tmp_path), "--max-files", "123"])

    assert result.exit_code == 0, result.output
    assert captured["repo_path"] == tmp_path
    assert captured["max_files"] == 123


def test_blacksmith_cli_keeps_default_file_limit(tmp_path, monkeypatch) -> None:
    from repoforge import blacksmith as blacksmith_module

    captured = {}

    class FakeBlacksmith:
        def __init__(self, repo_path, *, max_files):
            captured["max_files"] = max_files

        def run(self, *, apply_fixes=False):
            return {"repository": "fixture", "mode": "dry_run"}

    monkeypatch.setattr(blacksmith_module, "Blacksmith", FakeBlacksmith)
    result = CliRunner().invoke(app, ["blacksmith", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert captured["max_files"] == 20_000


def test_testforge_cli_passes_explicit_file_limit_without_execution(tmp_path, monkeypatch) -> None:
    from repoforge import testing as testing_module

    captured = {}

    class FakeTestForge:
        def __init__(self, repo_path, *, max_files):
            captured["repo_path"] = repo_path
            captured["max_files"] = max_files

        def run(self, *, execute=False, timeout=120):
            captured["execute"] = execute
            return {"repository": "fixture", "status": "planned", "commands": []}

    monkeypatch.setattr(testing_module, "TestForge", FakeTestForge)
    result = CliRunner().invoke(app, ["test", str(tmp_path), "--max-files", "234"])

    assert result.exit_code == 0, result.output
    assert captured["repo_path"] == tmp_path
    assert captured["max_files"] == 234
    assert captured["execute"] is False


def test_scan_cli_file_limit_rejects_values_above_safety_bound(tmp_path) -> None:
    result = CliRunner().invoke(app, ["blacksmith", str(tmp_path), "--max-files", "500001"])

    assert result.exit_code != 0
    assert "--max-files" in result.output or "500000" in result.output
