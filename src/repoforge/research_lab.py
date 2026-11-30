"""Local, append-only research experiment ledger.

This module records evidence; it does not execute project code or certify claims.
"""
from __future__ import annotations
import argparse
from contextlib import closing
import hashlib
import json
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

GENESIS = "0" * 64
EVENT_TYPES = {"experiment_started", "experiment_finished", "failure_recorded", "breakthrough_recorded"}

def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

def _connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS events (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        event_type TEXT NOT NULL,
        experiment_id TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        prev_hash TEXT NOT NULL,
        event_hash TEXT NOT NULL UNIQUE
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_events_experiment ON events(experiment_id, seq)")
    return conn

def _event_hash(prev_hash: str, body: dict[str, Any]) -> str:
    return hashlib.sha256((prev_hash + _canonical(body)).encode("utf-8")).hexdigest()

def append_event(db_path: str | Path, event_type: str, experiment_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"Unsupported event type: {event_type}")
    if not experiment_id.strip():
        raise ValueError("experiment_id must not be empty")
    with closing(_connect(db_path)) as conn, conn:
        previous = conn.execute("SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1").fetchone()
        prev_hash = previous["event_hash"] if previous else GENESIS
        body = {
            "event_id": str(uuid.uuid4()),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "experiment_id": experiment_id,
            "payload": payload,
        }
        digest = _event_hash(prev_hash, body)
        conn.execute(
            """INSERT INTO events
            (event_id, created_at, event_type, experiment_id, payload_json, prev_hash, event_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (body["event_id"], body["created_at"], event_type, experiment_id, _canonical(payload), prev_hash, digest),
        )
        return {**body, "prev_hash": prev_hash, "event_hash": digest}

def read_events(db_path: str | Path, experiment_id: str | None = None) -> list[dict[str, Any]]:
    with closing(_connect(db_path)) as conn:
        if experiment_id:
            rows = conn.execute("SELECT * FROM events WHERE experiment_id=? ORDER BY seq", (experiment_id,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM events ORDER BY seq").fetchall()
    return [{
        "seq": row["seq"], "event_id": row["event_id"], "created_at": row["created_at"],
        "event_type": row["event_type"], "experiment_id": row["experiment_id"],
        "payload": json.loads(row["payload_json"]), "prev_hash": row["prev_hash"],
        "event_hash": row["event_hash"],
    } for row in rows]

def verify_chain(db_path: str | Path) -> tuple[bool, str]:
    events = read_events(db_path)
    previous = GENESIS
    for event in events:
        body = {
            "event_id": event["event_id"], "created_at": event["created_at"],
            "event_type": event["event_type"], "experiment_id": event["experiment_id"],
            "payload": event["payload"],
        }
        if event["prev_hash"] != previous:
            return False, f"Broken previous-hash link at event #{event['seq']}"
        if event["event_hash"] != _event_hash(previous, body):
            return False, f"Event hash mismatch at event #{event['seq']}"
        previous = event["event_hash"]
    return True, f"Verified {len(events)} events; hash chain is intact"

def _artifact_records(paths: list[str]) -> list[dict[str, str]]:
    records = []
    for raw_path in paths:
        path = Path(raw_path).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"Artifact does not exist or is not a file: {path}")
        records.append({"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    return records

def render_report(events: list[dict[str, Any]]) -> str:
    experiments: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        experiments.setdefault(event["experiment_id"], []).append(event)
    lines = ["# Research Lab Report", "", f"Events recorded: {len(events)}", ""]
    for experiment_id, records in experiments.items():
        started = next((e for e in records if e["event_type"] == "experiment_started"), None)
        title = started["payload"].get("title", experiment_id) if started else experiment_id
        lines.extend([f"## {title}", "", f"- Experiment ID: {experiment_id}"])
        for event in records:
            payload = event["payload"]
            lines.append(f"- **{event['event_type']}** ({event['created_at']})")
            for key, value in payload.items():
                if value not in (None, "", [], {}):
                    lines.append(f"  - {key}: {json.dumps(value, ensure_ascii=False)}")
        lines.append("")
    return "\n".join(lines)

def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Record reproducible research experiments.")
    parser.add_argument("--db", default=".research-lab/lab.sqlite3", help="SQLite ledger path")
    commands = parser.add_subparsers(dest="action", required=True)
    start = commands.add_parser("start", help="Start an experiment")
    start.add_argument("--title", required=True)
    start.add_argument("--hypothesis", required=True)
    start.add_argument("--method", default="")
    start.add_argument("--seed", default="")
    start.add_argument("--config", default="")
    finish = commands.add_parser("finish", help="Record a result; does not run commands")
    finish.add_argument("--id", required=True)
    finish.add_argument("--status", required=True, choices=["passed", "failed", "inconclusive"])
    finish.add_argument("--summary", required=True)
    finish.add_argument("--command", default="", help="Command run elsewhere")
    finish.add_argument("--exit-code", type=int)
    finish.add_argument("--artifact", action="append", default=[])
    failure = commands.add_parser("failure", help="Append a failure record")
    failure.add_argument("--id", required=True)
    failure.add_argument("--title", required=True)
    failure.add_argument("--symptom", required=True)
    failure.add_argument("--cause", default="unknown")
    failure.add_argument("--resolution", default="unresolved")
    failure.add_argument("--evidence", action="append", default=[])
    breakthrough = commands.add_parser("breakthrough", help="Append evidence-backed breakthrough")
    breakthrough.add_argument("--id", required=True)
    breakthrough.add_argument("--claim", required=True)
    breakthrough.add_argument("--evidence", action="append", required=True)
    breakthrough.add_argument("--limitations", default="")
    listing = commands.add_parser("list", help="List events")
    listing.add_argument("--id")
    report = commands.add_parser("report", help="Write Markdown report")
    report.add_argument("--out", default="RESEARCH_LAB_REPORT.md")
    export = commands.add_parser("export", help="Export JSON Lines")
    export.add_argument("--out", default="research-lab.jsonl")
    commands.add_parser("verify", help="Verify hash chain")
    return parser

def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.action == "start":
            experiment_id = str(uuid.uuid4())
            event = append_event(args.db, "experiment_started", experiment_id, {
                "title": args.title, "hypothesis": args.hypothesis,
                "method": args.method, "seed": args.seed, "config": args.config,
            })
            print(f"Started experiment {experiment_id}")
            print(f"Event hash: {event['event_hash']}")
        elif args.action == "finish":
            payload = {
                "status": args.status, "summary": args.summary, "command": args.command,
                "exit_code": args.exit_code, "artifacts": _artifact_records(args.artifact),
            }
            event = append_event(args.db, "experiment_finished", args.id, payload)
            if args.status == "failed":
                append_event(args.db, "failure_recorded", args.id, {
                    "title": "Experiment failed", "symptom": args.summary,
                    "cause": "not classified", "resolution": "investigation required",
                    "evidence": [item["path"] for item in payload["artifacts"]],
                    "source_event": event["event_id"],
                })
            print(f"Recorded {args.status} result for {args.id}")
        elif args.action == "failure":
            append_event(args.db, "failure_recorded", args.id, {
                "title": args.title, "symptom": args.symptom, "cause": args.cause,
                "resolution": args.resolution, "evidence": args.evidence,
            })
            print(f"Failure recorded for {args.id}")
        elif args.action == "breakthrough":
            append_event(args.db, "breakthrough_recorded", args.id, {
                "claim": args.claim, "evidence": args.evidence, "limitations": args.limitations,
            })
            print(f"Breakthrough evidence recorded for {args.id}")
        elif args.action == "list":
            for event in read_events(args.db, args.id):
                print(f"{event['seq']:04d} {event['event_type']:<24} {event['experiment_id']} {event['payload']}")
        elif args.action == "report":
            Path(args.out).write_text(render_report(read_events(args.db)), encoding="utf-8")
            print(f"Wrote {args.out}")
        elif args.action == "export":
            rows = read_events(args.db)
            Path(args.out).write_text("".join(_canonical(row) + "\n" for row in rows), encoding="utf-8")
            print(f"Exported {len(rows)} events to {args.out}")
        elif args.action == "verify":
            valid, message = verify_chain(args.db)
            print(message)
            return 0 if valid else 1
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"research-lab: {exc}", file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
