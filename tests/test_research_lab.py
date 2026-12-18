from __future__ import annotations
import json
import sqlite3
import pytest
from repoforge.research_lab import append_event, read_events, verify_chain

def test_append_and_verify_chain(tmp_path):
    db = tmp_path / "lab.sqlite3"
    first = append_event(db, "experiment_started", "exp-1", {"title": "baseline"})
    append_event(db, "experiment_finished", "exp-1", {"status": "passed"})
    valid, message = verify_chain(db)
    assert valid
    assert "2 events" in message
    assert read_events(db)[0]["event_hash"] == first["event_hash"]

def test_tampering_is_detected(tmp_path):
    db = tmp_path / "lab.sqlite3"
    append_event(db, "experiment_started", "exp-1", {"title": "baseline"})
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE events SET payload_json=? WHERE seq=1", (json.dumps({"title": "tampered"}),))
    valid, message = verify_chain(db)
    assert not valid
    assert "hash mismatch" in message

def test_events_are_ordered_and_linked(tmp_path):
    db = tmp_path / "lab.sqlite3"
    append_event(db, "experiment_started", "exp-1", {"title": "one"})
    append_event(db, "failure_recorded", "exp-1", {"symptom": "crash"})
    events = read_events(db, "exp-1")
    assert [event["seq"] for event in events] == [1, 2]
    assert events[1]["prev_hash"] == events[0]["event_hash"]

def test_rejects_unknown_event_type(tmp_path):
    with pytest.raises(ValueError, match="Unsupported"):
        append_event(tmp_path / "lab.sqlite3", "invented", "exp-1", {})

def test_rejects_empty_experiment_id(tmp_path):
    with pytest.raises(ValueError, match="experiment_id"):
        append_event(tmp_path / "lab.sqlite3", "experiment_started", " ", {})
