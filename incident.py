"""Run a controlled dependency incident through the real review API in process."""
import json
import os
from unittest.mock import patch
from fastapi.testclient import TestClient
import review
from triage import Monitor, decide


def drill():
    monitor = Monitor()
    with TestClient(review.app) as client, patch.dict(os.environ, DRAFT_ENABLED="1", LLM_ENABLED="0"):
        for window, failures in enumerate([0, 11, 21, 0, 0], 1):
            before = client.get("/quality").json()
            outcomes = [TimeoutError() for _ in range(failures)] + [review.GUIDE["VERIFY"]] * (100-failures)
            with patch.object(review, "generate", side_effect=outcomes):
                for i in range(100):
                    result = client.post("/review", json={"text": f"DEMO-{i}\nUrgency: routine"})
                    assert result.status_code == 200 and result.json()["status"] == "needs_review"
            after = client.get("/quality").json()
            bad = after["counts"].get("fallback", 0) - before["counts"].get("fallback", 0)
            total = after["model_attempts"] - before["model_attempts"]
            assert (bad, total) == (failures, 100)
            sample = {"MODEL": (bad, total)}
            yield dict(window=window, fallbacks=bad, attempts=total,
                       transition=monitor.sample(sample), **decide(sample))


if __name__ == "__main__":
    transitions = []
    for row in drill():
        print(json.dumps(row))
        transitions.append(row["transition"])
    assert transitions == ["clear", "open", "ongoing", "ongoing", "resolve"]
