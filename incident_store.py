"""Persist one stream of consecutive aggregate windows. Never store referral text."""
import json
import sqlite3
from triage import Monitor, BOOK


def ingest(path, window, signals):
    if type(window) is not int or window < 1:
        raise ValueError("Expected a positive sequence number")
    if not isinstance(signals, dict) or not signals.keys() <= BOOK.keys():
        raise ValueError("Unknown metric")
    for pair in signals.values():
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or any(type(x) is not int for x in pair) or not 0 <= pair[0] <= pair[1]):
            raise ValueError("Expected integer bad and total counts")
    payload = json.dumps(signals, sort_keys=True)
    db = sqlite3.connect(path)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS windows(
                seq INTEGER PRIMARY KEY, payload TEXT, transition TEXT,
                active INTEGER, clean INTEGER, required TEXT)""")
            prior = db.execute("SELECT payload FROM windows WHERE seq=?", (window,)).fetchone()
            if prior:
                if prior[0] != payload:
                    raise ValueError("Conflicting replay")
                return "duplicate"
            last = db.execute("SELECT seq,active,clean,required FROM windows ORDER BY seq DESC LIMIT 1").fetchone()
            if window != (last[0] + 1 if last else 1):
                raise ValueError("Missing window. Replay in order.")
            monitor = Monitor()
            if last:
                monitor.open = bool(last[1])
                monitor.clean = last[2]
                monitor.required = set(json.loads(last[3]))
            # Remember new breaches even while an older signal is missing.
            for key, (bad, total) in signals.items():
                if total >= 100 and bad * 100 > total * (10 if key == "MODEL" else 1):
                    monitor.required.add(key)
            transition = monitor.sample(signals)
            db.execute("INSERT INTO windows VALUES(?,?,?,?,?,?)",
                       (window, payload, transition, monitor.open, monitor.clean,
                        json.dumps(sorted(monitor.required))))
            return transition
    finally:
        db.close()
