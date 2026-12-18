"""Contract tests for ARK-to-RepoForge interoperability."""

import pytest

from repoforge.integrations.ark import evaluate_ark_request, validate_ark_request


def sample_request():
    return {
        "contract": "ark-repoforge",
        "contract_version": "1.0",
        "request_id": "integration-smoke",
        "producer": "ark",
        "consumer": "repoforge",
        "execution": "plan_only",
        "scope": "synthetic_fixtures_only",
        "seed": 17,
        "divisions": ["archer", "armada"],
        "modes": [
            {"mode_id": "A01", "division": "archer"},
            {"mode_id": "B02", "division": "armada"},
        ],
    }


def test_validates_and_evaluates_ark_request():
    result = evaluate_ark_request(
        sample_request(),
        {"synthetic": True, "unexpected_surfaces": ["example.test"]},
    )
    assert result["request_id"] == "integration-smoke"
    assert result["producer"] == "repoforge"
    assert [item["mode_id"] for item in result["findings"]] == ["A01", "B02"]
    assert result["findings"][0]["status"] == "finding"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"contract_version": "99"}, "version"),
        ({"execution": "execute"}, "plan_only"),
        ({"scope": "live"}, "synthetic"),
        ({"modes": [{"mode_id": "Z99", "division": "archer"}]}, "unknown"),
        ({"modes": [{"mode_id": "A01", "division": "armada"}]}, "mismatch"),
    ],
)
def test_rejects_invalid_contract(change, message):
    request = sample_request()
    request.update(change)
    with pytest.raises(ValueError, match=message):
        validate_ark_request(request)


def test_rejects_non_synthetic_fixture():
    with pytest.raises(ValueError, match="synthetic"):
        evaluate_ark_request(sample_request(), {"synthetic": False})
