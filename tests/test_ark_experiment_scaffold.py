import json

import pytest

from repoforge.ark_experiment_scaffold import (
    render_ark_experiment_scaffold,
    write_ark_experiment_scaffold,
)


def test_renders_deterministic_safe_scaffold():
    filename, content = render_ark_experiment_scaffold(
        {
            "experiment_id": "curriculum-v1",
            "scenario_ids": ["hard-case", "baseline"],
            "metrics": ["success_rate", "hazard_violation_rate"],
        }
    )
    assert filename == "test_ark_experiment_curriculum_v1.py"
    assert "SCENARIO_IDS = ['baseline', 'hard-case']" in content
    assert "pytest.skip" in content


@pytest.mark.parametrize(
    "bad",
    [
        {"experiment_id": "../evil", "scenario_ids": ["baseline"]},
        {"experiment_id": "ok", "scenario_ids": ["x'); import os; #"]},
        {"experiment_id": "ok", "scenario_ids": "not-a-list"},
    ],
)
def test_rejects_unsafe_spec(bad):
    with pytest.raises(ValueError):
        render_ark_experiment_scaffold(bad)


def test_writer_is_create_only(tmp_path):
    spec = tmp_path / "spec.json"
    spec.write_text(
        json.dumps({"experiment_id": "demo", "scenario_ids": ["baseline"]}),
        encoding="utf-8",
    )
    output = tmp_path / "generated"
    created = write_ark_experiment_scaffold(spec, output)
    assert created.is_file()
    with pytest.raises(FileExistsError):
        write_ark_experiment_scaffold(spec, output)
