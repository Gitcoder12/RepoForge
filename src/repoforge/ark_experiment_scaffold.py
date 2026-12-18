"""Generate safe pytest scaffolds from ARK experiment manifests."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def render_ark_experiment_scaffold(spec: dict[str, Any]) -> tuple[str, str]:
    if not isinstance(spec, dict):
        raise ValueError("experiment spec must be a JSON object")

    experiment_id = spec.get("experiment_id")
    scenarios = spec.get("scenario_ids")
    metrics = spec.get("metrics", [])

    if not isinstance(experiment_id, str) or not re.fullmatch(
        r"[a-zA-Z0-9_-]{1,64}", experiment_id
    ):
        raise ValueError("experiment_id must contain only letters, digits, '_' or '-'")
    if (
        not isinstance(scenarios, list)
        or not scenarios
        or any(
            not isinstance(item, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", item)
            for item in scenarios
        )
    ):
        raise ValueError("scenario_ids must be a non-empty list of safe identifiers")
    if not isinstance(metrics, list) or any(
        not isinstance(item, str) or not re.fullmatch(r"[a-zA-Z0-9_]{1,80}", item)
        for item in metrics
    ):
        raise ValueError("metrics must be a list of safe metric identifiers")

    scenarios = sorted(set(scenarios))
    metrics = sorted(set(metrics))
    filename = f"test_ark_experiment_{experiment_id.replace('-', '_')}.py"
    content = (
        '"""Generated test scaffold for an ARK experiment; review before use."""\n\n'
        "import pytest\n\n"
        f"EXPERIMENT_ID = {experiment_id!r}\n"
        f"SCENARIO_IDS = {scenarios!r}\n"
        f"EXPECTED_METRICS = {metrics!r}\n\n"
        "def test_experiment_manifest_is_well_formed():\n"
        "    assert EXPERIMENT_ID\n"
        "    assert SCENARIO_IDS\n"
        "    assert len(SCENARIO_IDS) == len(set(SCENARIO_IDS))\n"
        "    assert all(isinstance(item, str) and item for item in SCENARIO_IDS)\n"
        "    assert all(isinstance(item, str) and item for item in EXPECTED_METRICS)\n\n"
        "@pytest.mark.parametrize('scenario_id', SCENARIO_IDS)\n"
        "def test_scenario_has_reviewed_execution_adapter(scenario_id):\n"
        "    pytest.skip('Connect this scenario to its reviewed ARK execution adapter')\n"
    )
    return filename, content


def write_ark_experiment_scaffold(spec_path: str | Path, output_dir: str | Path) -> Path:
    source = Path(spec_path).expanduser().resolve(strict=True)
    spec = json.loads(source.read_text(encoding="utf-8"))
    filename, content = render_ark_experiment_scaffold(spec)
    destination_root = Path(output_dir).expanduser().resolve()
    destination_root.mkdir(parents=True, exist_ok=True)
    destination = destination_root / filename

    # Exclusive creation prevents a race from overwriting an existing file.
    with destination.open("x", encoding="utf-8", newline="") as stream:
        stream.write(content)
    return destination
