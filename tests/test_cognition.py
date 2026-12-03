import pytest

from repoforge.cognition import build_swing_checkpoint, record_swing_learning


def sample_report():
    return {
        "before": {
            "name": "demo-repo",
            "rank": {"score": 75, "dimensions": {"documentation": 0, "tests": 20, "licensing": 0}},
        },
        "after": {"rank": {"score": 80}},
        "rank_change": 5,
        "applied": [{"path": ".gitignore", "status": "created"}],
    }


def test_blacksmith_checkpoint_prompts_explain_back_and_verification():
    checkpoint = build_swing_checkpoint(sample_report())

    assert checkpoint["module"] == "ark-cognition"
    assert checkpoint["rank"] == {"before": 75, "after": 80, "delta": 5}
    assert any("licensing" in prompt for prompt in checkpoint["prompts"])
    assert any(".gitignore" in prompt for prompt in checkpoint["prompts"])
    assert checkpoint["recall_schedule_days"] == [1, 3, 7]
    assert len(checkpoint["verification_steps"]) == 3


def test_blacksmith_checkpoint_rejects_invalid_report():
    with pytest.raises(ValueError, match="before snapshot"):
        build_swing_checkpoint({})


def test_record_swing_learning_uses_ark_tracker_contract():
    class FakeTracker:
        def record_work(self, task, **kwargs):
            return {"task": task, **kwargs}

    result = record_swing_learning(
        sample_report(),
        FakeTracker(),
        attempted_independently=True,
        explanation="I understand why this repo needs a license and ignore rules.",
        confidence=4,
    )

    assert result["ai_assisted"] is True
    assert result["attempted_independently"] is True
    assert result["confidence"] == 4
    assert "SWING assessment" in result["task"]
