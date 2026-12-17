"""Synthetic prior-authorization intake. The assistant can only draft review notes."""
import json
import os
import urllib.request
from collections import Counter
from threading import Lock

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict

from main import Document, intake

app = FastAPI(title="Synthetic referral review")
GUIDE = {
    "REF": "Reference missing or ambiguous. Check the source reference with the sender.",
    "LABEL": "Urgency missing or ambiguous. Ask the sender to confirm the label.",
    "VERIFY": "Compare the extracted fields against the original synthetic referral.",
    "HOLD": "Extraction unavailable or inconsistent. Check the original manually.",
}
counts = Counter()
lock = Lock()


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    citations: list[str]
    note: str


def retrieve(fields):
    if fields is None:
        return ["HOLD"]
    selected = []
    if not fields.reference:
        selected.append("REF")
    if fields.urgency == "unknown":
        selected.append("LABEL")
    return selected or ["VERIFY"]


def generate(context):
    # Send only allowlisted process guidance. The model never sees document text.
    # Restrict the model vocabulary to retrieved IDs. Still reject duplicates below.
    schema = Draft.model_json_schema()
    citations = schema["properties"]["citations"]
    citations.update(minItems=len(context), maxItems=len(context))
    citations["items"]["enum"] = list(context)
    schema["properties"]["note"].update(minLength=1, maxLength=300)
    prompt = ("Write one short administrative review reminder based only on these rules. "
              "Return JSON with note and citations, listing every rule ID exactly once. "
              "Use exactly these citation IDs: " + json.dumps(list(context)) +
              ". Never recommend clinical action. Rules: " + json.dumps(context))
    payload = {"model": os.getenv("LLM_MODEL", "llama3.2"), "stream": False,
               "format": schema, "prompt": prompt, "options": {"temperature": 0}}
    request = urllib.request.Request("http://localhost:11434/api/generate",
                                     json.dumps(payload).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as response:
        draft = Draft.model_validate_json(json.load(response)["response"])
    if sorted(draft.citations) != sorted(context) or not 1 <= len(draft.note.strip()) <= 300:
        raise ValueError("Invalid draft")
    return draft.note


@app.post("/review")
def review(document: Document):
    result = intake(document)
    context = {key: GUIDE[key] for key in retrieve(result["fields"])}
    mode = "rules"
    note = " ".join(context.values())
    if os.getenv("DRAFT_ENABLED") == "1":
        try:
            note = generate(context)
            mode = "generated"
        except (ValueError, OSError, KeyError, TypeError):
            mode = "fallback"
    with lock:
        counts[mode] += 1
        counts[result["reason"]] += 1
    return {"status": "needs_review", "reason": result["reason"],
            "rules": context, "draft": note, "mode": mode}


@app.get("/quality")
def quality():
    with lock:
        snapshot = counts.copy()
    attempts = snapshot["generated"] + snapshot["fallback"]
    return {"counts": dict(snapshot), "model_attempts": attempts,
            "alert": attempts >= 10 and snapshot["fallback"] / attempts > 0.1}
