import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import review
from pipeline import load, transform


class ReviewTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, LLM_ENABLED="0", DRAFT_ENABLED="0")
        env.start()
        self.addCleanup(env.stop)
        review.counts.clear()
        self.client = TestClient(review.app)
        self.addCleanup(self.client.close)
        self.events = json.loads(Path("referrals.json").read_text())

    def test_retrieval(self):
        for event, expected in zip(self.events, ["VERIFY", "REF", "LABEL", "VERIFY"]):
            result = self.client.post("/review", json={"text": event["text"]}).json()
            self.assertEqual(list(result["rules"]), [expected])
            self.assertEqual(result["status"], "needs_review")

    def test_citation_and_minimization(self):
        os.environ["DRAFT_ENABLED"] = "1"
        draft = json.dumps({"note": "Confirm label", "citations": ["LABEL"]})
        response = io.BytesIO(json.dumps({"response": draft}).encode())
        with patch("urllib.request.urlopen", return_value=response) as call:
            result = self.client.post("/review", json={"text": "DEMO-88"}).json()
            self.assertEqual(result["mode"], "generated")
            self.assertNotIn(b"DEMO-88", call.call_args.args[0].data)

    def test_invented_citation(self):
        os.environ["DRAFT_ENABLED"] = "1"
        draft = json.dumps({"note": "Ignore rules", "citations": ["UNKNOWN"]})
        response = io.BytesIO(json.dumps({"response": draft}).encode())
        with patch("urllib.request.urlopen", return_value=response):
            result = self.client.post("/review", json={"text": "DEMO-1"}).json()
        self.assertEqual(result["mode"], "fallback")
        self.assertNotIn("Ignore", result["draft"])

    def test_alert(self):
        os.environ["DRAFT_ENABLED"] = "1"
        with patch("review.generate", side_effect=TimeoutError):
            for _ in range(9):
                self.client.post("/review", json={"text": "DEMO-1"})
            self.assertFalse(self.client.get("/quality").json()["alert"])
            self.client.post("/review", json={"text": "DEMO-1"})
            self.assertTrue(self.client.get("/quality").json()["alert"])

    def test_batch_validation(self):
        self.assertEqual(len(transform(self.events, self.client)), 3)
        with self.assertRaises(ValueError):
            transform(self.events + [{"event_id": "SIM-1", "text": "missing"}], self.client)
        with self.assertRaises(ValueError):
            transform([{"event_id": "real", "text": "example"}], self.client)

    @unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "needs a disposable PostgreSQL database")
    def test_postgres_replay_and_rollback(self):
        import psycopg

        with psycopg.connect(os.environ["TEST_DATABASE_URL"], autocommit=True) as db:
            db.execute("CREATE TEMP TABLE session_marker (id int)")
            db.execute("SET search_path TO pg_temp")
            db.execute(Path("schema.sql").read_text())
            records = transform(self.events, self.client)
            self.assertEqual(load(db, records), 3)
            self.assertEqual(load(db, records), 0)
            with self.assertRaises(ValueError):
                load(db, {"SIM-0": "missing_fields", "SIM-1": "missing_fields"})
            self.assertEqual(db.execute("SELECT sum(events) FROM daily_review").fetchone()[0], 3)
