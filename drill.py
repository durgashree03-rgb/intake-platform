"""Run against a fresh, isolated in-process instance."""
from fastapi.testclient import TestClient

from main import app


def drill():
    with TestClient(app) as client:
        for _ in range(99):
            client.get("/lookup/demo").raise_for_status()
        for expected in ("proceed", "hold"):
            response = client.get("/lookup/demo?fail=true")
            if response.status_code != 503:
                raise RuntimeError("Expected simulated outage")
            gate = client.get("/metrics").json()["release"]
            print(gate)
            if gate["decision"] != expected:
                raise RuntimeError("Unexpected gate result. Inspect latency and errors.")


if __name__ == "__main__":
    drill()
