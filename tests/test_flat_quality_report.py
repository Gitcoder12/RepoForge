import importlib.util
from pathlib import Path


def _load_display():
    source = Path(__file__).resolve().parents[1] / "src" / "cli" / "display.py"
    spec = importlib.util.spec_from_file_location("repoforge_display_under_test", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Display


def test_quality_report_uses_flat_metrics_and_evidence_based_notes():
    display = _load_display()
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
                {"severity": "CRITICAL", "file": "runner.py", "description": "Unsafe path handling"},
                {"severity": "HIGH", "file": "scanner.py", "description": "Untrusted input"},
            ]
        },
    )
    output = "\n".join(lines)
    assert "Quality Score: 72/100 (Grade C)" in output
    assert "Documentation: 80/100 (Grade B)" in output
    assert "Testing Score: 65/100 (Grade C)" in output
    assert "execution coverage was not measured" in output
    assert "✗ 1 critical finding(s)" in output
    assert "⚠ 1 warning(s)" in output
    assert "Fix the critical security findings first" in output


def test_quality_report_handles_empty_findings_without_claiming_zero_risk():
    display = _load_display()
    lines = display._quality_report_lines(
        {"score": 88, "grade": "B", "breakdown": {}, "signals": {}},
        {"threats": []},
    )
    output = "\n".join(lines)
    assert "✓ No critical findings reported by the scanner." in output
    assert "✓ No additional scanner warnings reported." in output
    assert "No scanner findings were reported" in output
