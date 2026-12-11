import yaml
from pathlib import Path


def test_github_action_is_composite_and_read_only():
    root = Path(__file__).resolve().parents[1]
    action = yaml.safe_load((root / "action.yml").read_text(encoding="utf-8"))

    assert action["runs"]["using"] == "composite"
    steps = action["runs"]["steps"]
    audit = next(step for step in steps if step.get("id") == "audit")
    assert "repoforge blacksmith" in audit["run"]
    assert "--apply" not in audit["run"]
    assert "report-path" in action["outputs"]
    assert "const audit = report.after || report;" in audit["run"]
    assert "audit.rank" in action["runs"]["steps"][-1]["with"]["script"]
    comment = next(step for step in steps if step.get("uses", "").startswith("actions/github-script@"))
    assert "pull_request" in comment["if"]
    assert comment.get("continue-on-error") is True
