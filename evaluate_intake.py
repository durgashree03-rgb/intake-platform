"""Evaluate extraction on synthetic examples with explicit expected outcomes."""
import argparse
import os
import sys
from collections import Counter
from time import perf_counter

from extraction import Fields, extract

CASES = [
    ("standard", "DEMO-42\nUrgency: routine", Fields("DEMO-42", "routine")),
    ("alias", "DEMO-8\nUrgency: emergency", Fields("DEMO-8", "urgent")),
    ("spacing", "  URGENCY: Urgent  \nDEMO-9", Fields("DEMO-9", "urgent")),
    ("duplicate", "DEMO-1 DEMO-1\nUrgency: routine", Fields("DEMO-1", "routine")),
    ("missing", "Urgency: routine", Fields(None, "routine")),
    ("multiple", "DEMO-4 DEMO-5\nUrgency: urgent", Fields(None, "urgent")),
    ("conflict", "DEMO-6\nUrgency: routine\nUrgency: urgent", Fields("DEMO-6", "unknown")),
    ("unrecognized", "DEMO-7\nUrgency: elevated", Fields("DEMO-7", "unknown")),
    ("inline label", "DEMO-2 Urgency: routine", Fields("DEMO-2", "routine")),
    ("quoted", 'Old note: "DEMO-3"\nDEMO-4\nUrgency: urgent', Fields("DEMO-4", "urgent")),
]


def evaluate():
    counts = Counter()
    started = perf_counter()
    for label, text, expected in CASES:
        reason, result = extract(text)
        counts[reason] += 1
        counts["reference_matches"] += int(result is not None and result.reference == expected.reference)
        counts["urgency_matches"] += int(result is not None and result.urgency == expected.urgency)
        if result != expected:
            print(f"{label}: expected {expected}, received {result} ({reason})")
        else:
            counts["exact_matches"] += 1
    print(f"{len(CASES)} examples in {perf_counter() - started:.3f}s")
    print(dict(counts))
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="store_true", help="Compare with local Ollama")
    args = parser.parse_args()
    os.environ["LLM_ENABLED"] = "1" if args.model else "0"
    scores = evaluate()
    if scores["extraction_failed"] or scores["exact_matches"] < 8:
        sys.exit(1)
