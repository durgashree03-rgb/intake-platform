import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from incident_store import ingest

BAD = {"MODEL": (11, 100)}
OK = {"MODEL": (0, 100)}


class Continuity(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "incident.db"

    def test_restart_and_replay(self):
        windows = [(1, BAD), (2, OK), (2, OK), (3, OK)]
        self.assertEqual([ingest(self.path, i, m) for i, m in windows],
                         ["open", "ongoing", "duplicate", "resolve"])

    def test_overlap(self):
        both = dict(OK, DATA=(0, 100))
        events = [BAD, {"DATA": (5, 100)}, OK, OK, both, both]
        self.assertEqual([ingest(self.path, i, m) for i, m in enumerate(events, 1)],
                         ["open", "ongoing", "ongoing", "ongoing", "ongoing", "resolve"])

    def test_gap_and_conflict(self):
        ingest(self.path, 1, BAD)
        for seq in (1, 3):
            with self.assertRaises(ValueError):
                ingest(self.path, seq, OK)
        self.assertEqual(ingest(self.path, 2, OK), "ongoing")

    def test_racing_observers(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: ingest(self.path, 1, BAD), range(4)))
        self.assertEqual(results.count("open"), 1)
        self.assertEqual(results.count("duplicate"), 3)

    def test_reject_text(self):
        with self.assertRaises(ValueError):
            ingest(self.path, 1, {"MODEL": ["unexpected", 100]})
