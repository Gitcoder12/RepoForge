"""Regression tests for model registry and combination recommendations."""
import pytest

from repoforge.model_intelligence import (
    MODEL_REGISTRY,
    classify_task,
    list_models,
    recommend_combinations,
)


def test_registry_contains_multiple_provider_companies():
    companies = {item.company for item in MODEL_REGISTRY}
    assert {"OpenAI", "Anthropic", "Google", "DeepSeek", "xAI", "Meta"} <= companies


def test_unknown_specifications_are_not_fabricated():
    discovery = [item for item in MODEL_REGISTRY if item.model_id is None]
    assert discovery
    assert all(item.context_window is None for item in discovery)
    assert all(item.input_price_per_million is None for item in discovery)


def test_list_models_filters_provider_and_can_hide_discovery_entries():
    assert all(item["provider"] == "openai" for item in list_models("openai"))
    exact = list_models(include_discovery=False)
    assert exact
    assert all(item["model_id"] is not None for item in exact)


@pytest.mark.parametrize(
    ("task", "expected"),
    [
        ("audit authentication vulnerabilities", "security"),
        ("debug failing API tests", "security"),  # security terms are deliberately prioritized
        ("fix a crash and traceback", "debugging"),
        ("design service architecture", "architecture"),
        ("increase test coverage", "testing"),
        ("improve README documentation", "documentation"),
        ("reduce request latency", "performance"),
        ("compare research papers", "research"),
    ],
)
def test_task_classification(task, expected):
    assert classify_task(task) == expected


def test_security_recommendation_includes_independent_review_and_scanners():
    result = recommend_combinations("find SQL injection vulnerabilities")
    assert result["category"] == "security"
    recipe = result["recommendations"][0]
    assert "independent_critic" in recipe["roles"]
    assert "static_scanner" in recipe["roles"]
    assert recipe["requires_human_approval"] is True


def test_low_budget_caps_model_roles_and_never_executes():
    result = recommend_combinations("complex repository architecture", budget="low")
    assert len(result["recommendations"][0]["roles"]) <= 3
    assert "no API cost is incurred" in result["safety_note"]


def test_empty_task_and_invalid_budget_are_rejected():
    with pytest.raises(ValueError):
        classify_task(" ")
    with pytest.raises(ValueError):
        recommend_combinations("debug", budget="unlimited")
