"""Synthetic intake and a read-only dependency simulation."""
import logging
import time
import uuid
from collections import deque
from threading import Lock

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from extraction import extract

app = FastAPI(title="Intake platform")
lock = Lock()
samples = deque(maxlen=1000)
totals = {"requests": 0, "errors": 0, "total_latency_ms": 0.0}


class Document(BaseModel):
    text: str = Field(min_length=1, max_length=10000)


@app.middleware("http")
async def observe(request: Request, call_next):
    started = time.perf_counter()
    request_id = str(uuid.uuid4())
    try:
        response = await call_next(request)
    except Exception:
        logging.error("Unexpected request failure id=%s", request_id)
        response = JSONResponse({"detail": "internal error"}, status_code=500)
    elapsed = (time.perf_counter() - started) * 1000
    if request.url.path not in ("/metrics", "/health"):
        failed = response.status_code >= 500
        with lock:
            totals["requests"] += 1
            totals["errors"] += int(failed)
            totals["total_latency_ms"] += elapsed
            if response.status_code < 400 or failed:
                samples.append((failed, elapsed))
    response.headers["X-Request-ID"] = request_id
    return response


def release_gate(window):
    # Joint objective: each request must be both available and fast.
    bad = sum(failed or latency > 500 for failed, latency in window)
    budget = len(window) // 100 - bad
    if len(window) < 100:
        decision = "collect_more_data"
    else:
        decision = "hold" if budget < 0 else "proceed"
    return {"samples": len(window), "bad": bad, "remaining": budget, "decision": decision}


@app.get("/metrics")
def metrics():
    with lock:
        snapshot = totals.copy()
        window = list(samples)
    count = snapshot["requests"]
    return {
        "requests": count,
        "errors": snapshot["errors"],
        "average_latency_ms": round(snapshot["total_latency_ms"] / count, 3) if count else 0,
        "success_rate": 1 - snapshot["errors"] / count if count else None,
        "release": release_gate(window),
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/intake")
def intake(document: Document):
    reason, fields = extract(document.text)
    return {"status": "needs_review", "reason": reason, "fields": fields}


def bounded_retry(operation, attempts=3):
    if not 1 <= attempts <= 5:
        raise ValueError("Expected one to five attempts")
    for index in range(attempts):
        try:
            return operation()
        except TimeoutError:
            if index + 1 == attempts:
                raise
            time.sleep(0.01 * 2**index)


@app.get("/lookup/{reference}")
def lookup(reference: str, fail: bool = False):
    def dependency():
        if fail:
            raise TimeoutError("Simulated timeout")
        return {"reference": reference, "status": "found"}

    try:
        return bounded_retry(dependency)
    except TimeoutError as error:
        raise HTTPException(503, "dependency unavailable") from error
