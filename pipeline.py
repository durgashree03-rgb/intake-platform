"""Batch synthetic referrals into an append-only, deduplicated review ledger."""
import argparse
import json
import os
import re
from pathlib import Path

import httpx

REASONS = ("human_validation_required", "missing_fields", "source_mismatch", "extraction_failed")


def transform(events, client):
    records = {}
    for row in events:
        event_id = row["event_id"]
        if not re.fullmatch(r"SIM-[0-9]{1,12}", event_id):
            raise ValueError("Invalid synthetic event ID")
        response = client.post("/review", json={"text": row["text"]})
        response.raise_for_status()
        result = response.json()
        if result["status"] != "needs_review" or result["reason"] not in REASONS:
            raise ValueError("Unexpected review result")
        if event_id in records and records[event_id] != result["reason"]:
            raise ValueError("Conflicting event outcome")
        records[event_id] = result["reason"]
    return records


def load(connection, records):
    inserted = 0
    with connection.transaction():
        for event_id, reason in sorted(records.items()):
            row = connection.execute(
                "INSERT INTO review_event(event_id, reason) VALUES (%s, %s) "
                "ON CONFLICT (event_id) DO NOTHING RETURNING event_id", (event_id, reason)
            ).fetchone()
            if row:
                inserted += 1
            else:
                existing = connection.execute(
                    "SELECT reason FROM review_event WHERE event_id = %s", (event_id,)
                ).fetchone()
                if existing != (reason,):
                    raise ValueError("Conflicting replay. Reconcile before continuing.")
    return inserted


if __name__ == "__main__":
    import psycopg

    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    with httpx.Client(base_url="http://127.0.0.1:8001", timeout=40) as client:
        records = transform(json.loads(args.source.read_text()), client)
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        print({"unique_events": len(records), "inserted": load(connection, records)})
