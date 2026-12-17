"""Measure file ingestion and in-process review concurrency separately."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from statistics import median
from time import perf_counter
from fastapi.testclient import TestClient
from review import app
from warehouse import benchmark


def load(workers, requests=400):
    with TestClient(app) as client:
        def request(i):
            start = perf_counter()
            response = client.post("/review", json={"text": f"DEMO-{i}\nUrgency: routine"})
            assert response.status_code == 200 and response.json()["status"] == "needs_review"
            return (perf_counter() - start) * 1000

        request(0)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            start = perf_counter()
            times = sorted(pool.map(request, range(requests)))
            elapsed = perf_counter() - start
    return dict(clients=workers, requests=requests, rps=round(requests/elapsed),
                median_ms=round(median(times), 2), p95_ms=round(times[requests*95//100-1], 2))


if __name__ == "__main__":
    os.environ.update(LLM_ENABLED="0", DRAFT_ENABLED="0")
    for n in (1000, 10000, 100000):
        runs = [benchmark(n) for _ in range(3)]
        print(json.dumps(dict(rows=n, median_rps=median(r["rows_per_second"] for r in runs),
                              trials=runs)), flush=True)
    for workers in (1, 4, 12):
        print(json.dumps(load(workers)))
