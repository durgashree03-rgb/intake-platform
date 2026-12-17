"""Stream synthetic review events into a restartable local analytics store."""
import json
import re
import sqlite3
from collections import Counter
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from extraction import evidence
from review import retrieve


def initialize(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS facts(
      event TEXT PRIMARY KEY, day TEXT NOT NULL, category TEXT NOT NULL, fingerprint TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS by_day ON facts(day, category);
    CREATE TABLE IF NOT EXISTS rejects(
      batch TEXT, line INTEGER, reason TEXT, PRIMARY KEY(batch,line));
    CREATE TABLE IF NOT EXISTS commits(batch TEXT PRIMARY KEY, digest TEXT, summary TEXT);
    CREATE VIEW IF NOT EXISTS daily AS
      SELECT day,category,count(*) AS events FROM facts GROUP BY day,category;
    """)


def normalize(line):
    row = json.loads(line)
    if not isinstance(row, dict) or set(row) != {"id", "day", "v", "text"}:
        raise ValueError("schema")
    if type(row["v"]) is not int or row["v"] != 1:
        raise ValueError("version")
    event, text = row["id"], row["text"]
    if not re.fullmatch(r"SIM-[0-9]{1,12}", event) or not 1 <= len(text) <= 10000 or not isinstance(text, str):
        raise ValueError("fields")
    day = date.fromisoformat(row["day"]).isoformat()
    category = "+".join(retrieve(evidence(text)))
    fingerprint = sha256(json.dumps([day, text]).encode()).hexdigest()
    return event, day, category, fingerprint


def ingest(db, batch, lines):
    if not re.fullmatch(r"B-[0-9]{1,12}", batch):
        raise ValueError("Synthetic batch ID required")
    stats = Counter()
    digest = sha256()
    with db:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT digest FROM commits WHERE batch=?", (batch,)).fetchone()
        for index, line in enumerate(lines, 1):
            raw = line.encode()
            digest.update(len(raw).to_bytes(8, "big") + raw)
            stats["rows"] += 1
            if prior:
                continue
            try:
                record = normalize(line)
            except (ValueError, TypeError, RecursionError):
                db.execute("INSERT INTO rejects VALUES(?,?,?)", (batch, index, "invalid_record"))
                stats["rejected"] += 1
                continue
            inserted = db.execute("INSERT INTO facts VALUES(?,?,?,?) ON CONFLICT(event) DO NOTHING", record)
            if inserted.rowcount:
                stats["inserted"] += 1
            else:
                old = db.execute("SELECT fingerprint FROM facts WHERE event=?", (record[0],)).fetchone()
                if old != (record[-1],):
                    raise ValueError("Conflicting event. Roll back and reconcile.")
                stats["duplicate"] += 1
        if prior:
            if prior[0] != digest.hexdigest():
                raise ValueError("Batch ID reused with different content")
            return {"replay": True, "inserted": 0}
        if not stats["rows"]:
            raise ValueError("Empty batch")
        summary = dict(stats, alert=stats["rejected"] * 100 > stats["rows"])
        db.execute("INSERT INTO commits VALUES(?,?,?)", (batch, digest.hexdigest(), json.dumps(summary)))
    return summary


def synthetic(n):
    for i in range(n):
        yield json.dumps(dict(id=f"SIM-{i}", v=1, day=f"2026-12-{1+i%7:02}",
                              text=f"DEMO-{i}" + ("\nUrgency: routine" if i % 3 else "")))


def benchmark(n):
    with TemporaryDirectory() as folder:
        source = Path(folder) / "events.jsonl"
        with source.open("w") as f:
            for line in synthetic(n):
                print(line, file=f)
        db = sqlite3.connect(Path(folder) / "lab.db")
        initialize(db)
        start = perf_counter()
        with source.open() as stream:
            summary = ingest(db, "B-1", stream)
        seconds = perf_counter() - start
        with source.open() as stream:
            replay = ingest(db, "B-1", stream)
        report = db.execute("SELECT * FROM daily ORDER BY day,category").fetchall()
        assert sum(r[2] for r in report) == n and replay["inserted"] == 0
        db.close()
        return dict(summary, seconds=round(seconds, 4), rows_per_second=round(n / seconds),
                    daily_groups=len(report), replay_inserted=replay["inserted"])


if __name__ == "__main__":
    for size in (1000, 10000, 100000):
        print(json.dumps(benchmark(size)))
