"""Run two loopback Uvicorn processes. An in-process router controls the active port."""
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx


@contextmanager
def instance(revision):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        base = "http://127.0.0.1:" + str(sock.getsockname()[1])
        cmd = [sys.executable, "-m", "uvicorn", "review:app", "--fd", str(sock.fileno()),
               "--log-level", "error"]
        env = dict(os.environ, DRAFT_ENABLED="0", LLM_ENABLED="0")
        proc = subprocess.Popen(cmd, cwd=Path(__file__).parent, env=env, pass_fds=(sock.fileno(),))
        try:
            with httpx.Client(base_url=base, trust_env=False, timeout=2) as client:
                for _ in range(20):
                    if proc.poll() is not None:
                        raise RuntimeError("Startup failed")
                    try:
                        if client.get("/quality").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.1)
                else:
                    raise TimeoutError("No ready instance")
                yield revision, client
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def probe(slot):
    result = slot[1].post("/review", json={"text": "DEMO-8\nUrgency: routine"})
    result.raise_for_status()
    body = result.json()
    return body["status"] == "needs_review" and list(body["rules"]) == ["VERIFY"]


def rollout(blue, green, postcheck=probe):
    if not probe(blue):
        raise RuntimeError("Baseline unhealthy")
    try:
        if not probe(green):
            return blue, "hold"
        active = green
        if postcheck(active):
            return active, "promote"
    except (httpx.HTTPError, KeyError, ValueError):
        pass
    if not probe(blue):
        raise RuntimeError("Rollback unhealthy")
    return blue, "rollback"


if __name__ == "__main__":
    with instance("blue") as blue, instance("green") as green:
        for check in (probe, lambda slot: False):
            slot, action = rollout(blue, green, check)
            print(action, slot[0], "healthy", probe(slot))
