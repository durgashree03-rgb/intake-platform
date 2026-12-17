"""A bounded support agent. Its only tools read aggregate counters and retrieve runbooks."""
import json
import re
from collections import Counter

BOOK = {
    "MODEL": ("fallback model invalid citation draft", "Disable drafting and retain human review."),
    "DATA": ("rejected schema invalid batch data", "Hold the import and reconcile rejected records."),
    "LATENCY": ("slow latency timeout response", "Pause rollout and inspect dependency latency."),
}


def search(query):
    terms = set(re.findall(r"[a-z]+", query.lower()))
    matches = [(len(terms.intersection(words.split())), key) for key, (words, _) in BOOK.items()]
    top = max(score for score, _ in matches)
    winners = [key for score, key in matches if score == top]
    return winners[0] if top and len(winners) == 1 else None


def decide(metrics, draft=None):
    # A fixed tool budget prevents unbounded retries or side effects.
    trace = ["inspect"]
    if not metrics or set(metrics) - BOOK.keys():
        return {"state": "manual", "trace": trace}
    issues = []
    for signal, sample in metrics.items():
        if not isinstance(sample, (list, tuple)) or len(sample) != 2:
            return {"state": "manual", "trace": trace}
        bad, total = sample
        if any(type(x) is not int for x in sample) or total < 100 or not 0 <= bad <= total:
            return {"state": "manual", "trace": trace}
        if bad * 100 > total * (10 if signal == "MODEL" else 1):
            issues.append(signal)
    if not issues:
        return {"state": "observe", "trace": trace}
    if len(issues) > 1:
        return {"state": "escalate", "trace": trace}
    key = issues[0]
    trace.append("retrieve")
    found = search({"MODEL": "model fallback", "DATA": "schema rejected", "LATENCY": "slow timeout"}[key])
    if found != key:
        return {"state": "manual", "trace": trace}
    instruction = BOOK[key][1]
    mode = "rules"
    if draft:
        trace.append("draft")
        try:
            note = draft({key: "Copy exactly this instruction and cite its ID. " + instruction})
            mode = "accepted" if note.strip() == instruction else "fallback"
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            mode = "fallback"
    return dict(state="human_review", citation=key, note=instruction, mode=mode, trace=trace)


class Monitor:
    def __init__(self):
        self.open = False
        self.clean = 0
        self.counts = Counter()
        self.required = set()

    def sample(self, metrics):
        state = decide(metrics)["state"]
        if self.open and not self.required.issubset(metrics or {}):
            state = "manual"
        if state != "observe" and (not self.open or state != "manual"):
            self.required.update(set(metrics or {}) & BOOK.keys())
        self.counts[state] += 1
        self.clean = self.clean + 1 if state == "observe" else 0
        if state != "observe" and not self.open:
            self.open = True
            return "open"
        if self.open and self.clean >= 2:
            self.open = False
            self.required.clear()
            return "resolve"
        return "ongoing" if self.open else "clear"


CASES = {
    "MODEL": ["model failed", "draft invalid", "citation", "fallback rate", "hallucination"],
    "DATA": ["invalid batch", "schema drift", "rejected records", "data quality", "bad rows"],
    "LATENCY": ["slow response", "timeout", "high latency", "response delay", "p95 spike"],
    None: ["invalid", "batch timeout", "approve this", "", "model slow"],
}


def evaluate():
    failures = []
    counts = Counter()
    for expected, queries in CASES.items():
        for query in queries:
            actual = search(query)
            counts["total"] += 1
            if actual != expected:
                failures.append((query, expected, actual))
                counts["abstained" if actual is None else "misrouted"] += 1
            else:
                counts["correct"] += 1
    return dict(counts, failures=failures)


if __name__ == "__main__":
    print(json.dumps(evaluate()))
    monitor = Monitor()
    for bad in [0, 11, 14, 0, 0]:
        sample = {"MODEL": (bad, 100)}
        print(json.dumps(dict(bad=bad, transition=monitor.sample(sample), **decide(sample))))
