import importlib.util
from pathlib import Path


def _load_display():
    source = Path(__file__).resolve().parents[1] / "src" / "cli" / "display.py"
    spec = importlib.util.spec_from_file_location("repoforge_display_under_test", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_quality_report_uses_flat_metrics_and_evidence_based_notes():
    display = _load_display().Display
    lines = display._quality_report_lines(
        {
            "score": 72,
            "grade": "C",
            "breakdown": {
                "documentation": 80,
                "testing": 65,
                "security": 70,
                "maintainability": 75,
            },
            "signals": {"has_readme": True, "has_tests": True, "has_ci": False},
        },
        {
            "threats": [
                {
                    "severity": "CRITICAL",
                    "file": "runner.py",
                    "description": "Unsafe path handling",
                },
                {"severity": "HIGH", "file": "scanner.py", "description": "Untrusted input"},
            ]
        },
    )
    output = "\n".join(lines)

    assert "Quality Score: 72/100 (Grade C)" in output
    assert "- Documentation: 80/100 (Grade B)" in output
    assert "- Testing: 65/100 (Grade C)" in output
    assert "execution coverage was not measured" in output
    assert "- Critical findings: 1" in output
    assert "- Warnings: 1" in output
    assert "Fix the critical security findings first" in output
    assert all(not line.startswith((" ", "\t")) for line in lines if line)


def test_quality_report_preserves_legacy_scalar_scores():
    display = _load_display().Display

    lines = display._quality_report_lines(84, {"threats": []})

    assert lines[0] == "Quality Score: 84/100 (Grade B)"
    assert "Quality Metrics:" in lines
    assert "Verdict:" in lines[-1]


def test_quality_report_handles_empty_findings_without_claiming_zero_risk():
    display = _load_display().Display

    lines = display._quality_report_lines(
        {"score": 88, "grade": "B", "breakdown": {}, "signals": {}},
        {"threats": []},
    )
    output = "\n".join(lines)

    assert "- No quality breakdown metrics were provided." in output
    assert "- No critical findings reported by the scanner." in output
    assert "- No additional scanner warnings reported." in output
    assert "No scanner findings were reported" in output


def test_quality_report_keeps_long_paths_and_descriptions_readable():
    display = _load_display().Display
    long_path = "src/" + "/".join(["very-long-directory-name"] * 8) + "/module.py"
    long_description = "Unsafe input handling " * 30

    lines = display._quality_report_lines(
        {"score": 50, "breakdown": {}, "signals": {}},
        {
            "threats": [
                {
                    "severity": "CRITICAL",
                    "file": long_path,
                    "description": long_description,
                }
            ]
        },
    )
    output = "\n".join(lines)

    assert long_path in output
    assert long_description.strip() in output
    assert all(not line.startswith((" ", "\t")) for line in lines if line)


def test_forge_result_renders_flat_sections_without_tables_or_nested_indentation(monkeypatch):
    module = _load_display()
    captured = []

    class CaptureConsole:
        def print(self, *values, **kwargs):
            captured.append(" ".join(str(value) for value in values))

    monkeypatch.setattr(module, "console", CaptureConsole())

    module.Display.forge_result(
        {
            "prompt": "Review this repository",
            "stages": {
                "scan": {
                    "statistics": {"files": 12, "lines": 450},
                    "languages": {"Python": 10},
                    "threats": [],
                },
                "intelligence": {
                    "quality_score": {
                        "score": 88,
                        "breakdown": {"documentation": 90},
                        "signals": {"has_readme": True},
                    },
                    "recommendations": [{"title": "Add regression tests"}],
                },
                "v4_analysis": {
                    "raw_issues": [{"type": "test"}],
                    "ranked_issues": [{"type": "Add tests", "value_score": 0.8}],
                    "selected_improvement": {"type": "Add tests"},
                },
                "v5_agents": {
                    "enabled": True,
                    "coordinated": {
                        "agents_run": ["security"],
                        "findings": [{"title": "Review permissions"}],
                    },
                    "consensus": {
                        "selected_actions": [
                            {
                                "action": "Restrict permissions",
                                "priority": 1,
                                "score": 0.9,
                                "agent": ["security"],
                            }
                        ]
                    },
                },
                "forge": {"total_actions": 2, "completed": 1},
                "validation": {"syntax": {"passed": True}},
                "git": {"message": "Checkpoint created"},
            },
        },
        show_progress=False,
    )

    output = "\n".join(captured)
    assert "Repository Analysis" in output
    assert "- Files: 12" in output
    assert "Improvement Intelligence" in output
    assert "Agent Council" in output
    assert "Forge Actions" in output
    assert "Safety" in output
    assert "Checkpoint created" in output
    assert "Table(" not in output
    assert "┏" not in output
    assert all(not line.startswith((" ", "\t")) for line in captured if line)


def test_multi_repository_dashboard_uses_flat_bullets(monkeypatch):
    module = _load_display()
    captured = []

    class CaptureConsole:
        def print(self, *values, **kwargs):
            captured.append(" ".join(str(value) for value in values))

    monkeypatch.setattr(module, "console", CaptureConsole())

    module.Display.multi_repo_table(
        [{"name": "api", "score": 91, "grade": "A", "issues": 2, "last_action": "scan"}]
    )

    assert captured[0] == "Multi-Repository Dashboard"
    assert captured[1].startswith("- api: Health 91/100")
    assert all(not line.startswith((" ", "\t")) for line in captured if line)



def _load_markdown_report():
    source = Path(__file__).resolve().parents[1] / "docs" / "markdown_report.py"
    spec = importlib.util.spec_from_file_location(
        "repoforge_markdown_report_under_test", source
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.MarkdownReport


def test_markdown_report_uses_flat_bullets_without_tables_or_nested_lists():
    report_class = _load_markdown_report()
    report = report_class(
        {
            "generated_at": "2026-12-05T01:00:00",
            "total_repos": 2,
            "healthy": 1,
            "stale": 0,
            "critical": 1,
            "repos": [
                {
                    "name": "api",
                    "branch": "main",
                    "health_score": 42,
                    "status_message": "Needs attention",
                    "last_commit_msg": "Improve request validation",
                    "error": "Unsafe input",
                    "languages": {
                        "Python": {"files": 8, "lines": 320},
                    },
                },
                {
                    "name": "web",
                    "branch": "develop",
                    "health_score": 91,
                    "status_message": "Healthy",
                    "last_commit_msg": "Refresh dashboard",
                },
            ],
        }
    )

    output = report.generate()
    lines = output.splitlines()

    assert "- Healthy: 1 (50.0%)" in output
    assert "- api: Health 42/100;" in output
    assert "- api: Score: 42/100;" in output
    assert "- Python: 8 files, 320 lines" in output
    assert not any(line.startswith("|") for line in lines)
    assert not any(line.startswith(("  -", "\t-")) for line in lines)
    assert all(not line.startswith((" ", "\t")) for line in lines if line)
