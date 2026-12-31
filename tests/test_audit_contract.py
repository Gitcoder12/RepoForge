import json

import pytest

from repoforge.audit_contract import (
    GENESIS,
    append_audit_record,
    build_audit_record,
    verify_audit_ledger,
)


def test_audit_ledger_appends_and_verifies_hash_chain(tmp_path):
    path = tmp_path / "audit.jsonl"
    first = build_audit_record(
        run_id="r1",
        sequence=0,
        request="inspect",
        raw_response="ok",
        parse_result={"accepted": True},
        state_before="requested",
        state_after="parsed",
        endpoint="local://model",
    )
    append_audit_record(path, first)
    second = build_audit_record(
        run_id="r1",
        sequence=1,
        request="repair",
        raw_response="done",
        parse_result={"accepted": True},
        state_before="parsed",
        state_after="validated",
        endpoint="local://model",
        previous_hash=first["record_hash"],
    )
    append_audit_record(path, second)
    result = verify_audit_ledger(path)
    assert result["valid"] is True
    assert len(result["records"]) == 2
    assert result["records"][0]["previous_hash"] == GENESIS


def test_audit_ledger_detects_tampering(tmp_path):
    path = tmp_path / "audit.jsonl"
    record = build_audit_record(
        run_id="r1",
        sequence=0,
        request="inspect",
        raw_response="ok",
        parse_result={},
        state_before="a",
        state_after="b",
        endpoint="local",
    )
    append_audit_record(path, record)
    row = json.loads(path.read_text())
    row["state_after"] = "tampered"
    path.write_text(json.dumps(row) + "\n")
    result = verify_audit_ledger(path)
    assert result["valid"] is False
    assert "hash mismatch" in result["errors"][0]


def test_audit_record_rejects_invalid_sequence():
    with pytest.raises(ValueError, match="sequence"):
        build_audit_record(
            run_id="r1",
            sequence=True,
            request="",
            raw_response="",
            parse_result={},
            state_before="",
            state_after="",
            endpoint="",
        )
