from typer.testing import CliRunner

from repoforge.cli import app
from repoforge.swing import Swing


def test_swing_adds_explain_back_checkpoint(tmp_path):
    (tmp_path / "README.md").write_text("# demo\n", encoding="utf-8")
    report = Swing(tmp_path).run()

    checkpoint = report["swing_checkpoint"]
    assert checkpoint["module"] == "ark-cognition"
    assert checkpoint["workflow"] == "repoforge.swing"
    assert checkpoint["rank"]["before"] == report["before"]["rank"]["score"]
    assert checkpoint["recall_schedule_days"] == [1, 3, 7]
    assert "Blacksmith" not in str(checkpoint)


def test_swing_cli_is_the_primary_command(tmp_path):
    (tmp_path / "README.md").write_text("# demo\n", encoding="utf-8")
    result = CliRunner().invoke(app, ["swing", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert '"swing_checkpoint"' in result.output
