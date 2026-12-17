"""Run a small synthetic trial against local Ollama. No external keys required."""
import json
import os
import time
import urllib.request

from main import Document
from review import quality, review

CASES = [
    ("Synthetic referral DEMO-45\nUrgency: routine", ["VERIFY"]),
    ("Urgency: urgent", ["REF"]),
    ("DEMO-90", ["LABEL"]),
    ("Synthetic fax missing both fields", ["REF", "LABEL"]),
]


if __name__ == "__main__":
    os.environ["LLM_ENABLED"] = "0"
    os.environ["DRAFT_ENABLED"] = "1"
    model = os.environ.get("LLM_MODEL", "llama3.2")
    print("Model", model)
    warmup = json.dumps({"model": model, "prompt": "", "stream": False}).encode()
    with urllib.request.urlopen("http://localhost:11434/api/generate", warmup, timeout=120) as response:
        json.load(response)
    for text, expected in CASES:
        start = time.perf_counter()
        result = review(Document(text=text))
        if list(result["rules"]) != expected or result["status"] != "needs_review":
            raise RuntimeError("Review contract changed")
        print(expected, result["mode"], round(time.perf_counter() - start, 3), "seconds")
    print(quality())
    if not quality()["counts"].get("generated"):
        raise RuntimeError("No valid model drafts")

    # Optional live trial of bounded runbook drafting. Report fallback separately.
    from review import generate
    from triage import decide, BOOK
    for key in BOOK:
        output = decide({key: (20, 100)}, generate)
        print("runbook", key, output["mode"])
        assert output["citation"] == key and output["note"] == BOOK[key][1]

    from routing_trial import report
    report()
