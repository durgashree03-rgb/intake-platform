import io
import json
import os
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from extraction import Fields, evidence
from main import app, bounded_retry, release_gate


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        env = patch.dict(os.environ, LLM_ENABLED="0")
        env.start()
        self.addCleanup(env.stop)

    def submit(self, text="DEMO-42\nUrgency: emergency"):
        return self.client.post("/intake", json={"text": text})

    def test_complete(self):
        result = self.submit().json()
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["fields"], {"reference": "DEMO-42", "urgency": "urgent"})

    def test_missing(self):
        self.assertEqual(self.submit("empty").json()["reason"], "missing_fields")

    def test_invalid(self):
        for text in ("", "x" * 10001):
            self.assertEqual(self.submit(text).status_code, 422)

    def test_ambiguous(self):
        text = "DEMO-1 DEMO-2\nUrgency: routine\nUrgency: urgent"
        self.assertEqual(evidence(text), Fields(None, "unknown"))

    def test_unknown(self):
        self.assertEqual(evidence("XDEMO-4\nUrgency: urgent maybe"), Fields(None, "unknown"))

    def model_response(self, content):
        os.environ["LLM_ENABLED"] = "1"
        body = json.dumps({"message": {"content": content}}).encode()
        with patch("urllib.request.urlopen", return_value=io.BytesIO(body)):
            return self.submit().json()

    def test_model_agreement(self):
        result = self.model_response('{"reference":"DEMO-42","urgency":"urgent"}')
        self.assertEqual(result["reason"], "human_validation_required")

    def test_unsupported_reference(self):
        result = self.model_response('{"reference":"DEMO-3","urgency":"urgent"}')
        self.assertEqual(result["reason"], "source_mismatch")
        self.assertIsNone(result["fields"])

    def test_broken_model(self):
        for content in ("[", "{}", "null", '{"reference":1,"urgency":"urgent"}'):
            self.assertEqual(self.model_response(content)["reason"], "extraction_failed")

    def test_timeout(self):
        os.environ["LLM_ENABLED"] = "1"
        with patch("urllib.request.urlopen", side_effect=TimeoutError):
            self.assertEqual(self.submit().json()["reason"], "extraction_failed")

    def test_observation(self):
        before = self.client.get("/metrics").json()
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        success = self.client.get("/lookup/demo")
        self.assertEqual(success.status_code, 200)
        failure = self.client.get("/lookup/demo?fail=true")
        self.assertEqual(failure.status_code, 503)
        self.assertNotEqual(success.headers["X-Request-ID"], failure.headers["X-Request-ID"])
        after = self.client.get("/metrics").json()
        self.assertEqual(after["requests"], before["requests"] + 2)
        self.assertEqual(after["errors"], before["errors"] + 1)

    def test_retry(self):
        operation = Mock(side_effect=[TimeoutError(), TimeoutError(), "ok"])
        with patch("main.time.sleep") as sleep:
            self.assertEqual(bounded_retry(operation), "ok")
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.01, 0.02])

    def test_permanent_failure(self):
        operation = Mock(side_effect=ValueError)
        with self.assertRaises(ValueError):
            bounded_retry(operation)
        self.assertEqual(operation.call_count, 1)

    def test_gate(self):
        window = [(False, 500)] * 99
        self.assertEqual(release_gate(window)["decision"], "collect_more_data")
        window.append((True, 501))
        self.assertEqual(release_gate(window)["remaining"], 0)
        self.assertEqual(release_gate(window)["decision"], "proceed")
        window.append((False, 501))
        self.assertEqual(release_gate(window)["decision"], "hold")
