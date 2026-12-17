# Document intake and release reliability
 
[Explore the analytics pipeline, model evaluation and 500-request incident drill](OPERATIONS.md)


What happens when a document contains conflicting references, a model invents a field, or a dependency times out? This FastAPI lab makes those failures reproducible and shows when an engineering team would pause a release.

The project uses synthetic input and was developed with AI assistance. It contains no employer code. Every intake response requires human review.

[![Verification](https://github.com/durgashree03-rgb/intake-platform/actions/workflows/checks.yml/badge.svg)](https://github.com/durgashree03-rgb/intake-platform/actions)

**Start with the [review pipeline](DELIVERY.md)** for a synthetic healthcare fax, a rule-grounded assistant and replay-safe PostgreSQL reporting. Read the [evaluation](EVALUATION.md) for two extraction failures, or run the [outage drill](drill.py) to see when a release should stop.

## Training and project origin

This AI-assisted portfolio implementation draws on healthcare document workflow experience. The examples are invented and contain no patient records, employer code or course solutions.

Intellipaat training included *Online Session-MS SQL Weekday-BC=261011* (SQL Assignment – 1, SQL Assignment – 2, SQL Assignment – 3, SQL Case Study – 1 and SQL Case Study – 2) and *Online Session-EPGC Cloud-BC=231111 B_(AWS)* (Assignment – Python Basic Constructs). The exercises covered Python fundamentals and working with relational data. My independent extension uses those skills to validate synthetic records, handle duplicates and aggregate daily results in PostgreSQL. The API and model workflow are independent of the course assignments.

## Model trial

With a local Ollama model installed, run `LLM_MODEL=llama3.2 python model_trial.py`. The trial reports generated versus fallback responses and elapsed seconds for four synthetic cases. It checks routing and output structure. Clinical accuracy and production performance are outside this exercise.

## Try the outage drill

Use Python 3.12 from the repository root.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python drill.py
```

The drill sends 99 healthy lookups and two failures to an isolated app. Each failed lookup exhausts three attempts. Only the final response counts toward the budget.

| Requests | Bad responses | Budget left | Recommendation |
| ---: | ---: | ---: | --- |
| 100 | 1 | 0 | Proceed |
| 101 | 2 | −1 | Hold |

The example assumes healthy responses take at most 500 ms. The drill fails if the observed decision differs. See the [release playbook](PLAYBOOK.md) for the decision owner and recovery steps.

## Architecture

```mermaid
flowchart TD
    C[Client] --> M[Request ID and timer]
    M --> I[POST /intake]
    I --> R[Parse explicit evidence]
    R -->|Rules only| H[Human review response]
    R -->|Model enabled| L[Compare local Ollama output]
    L -->|Agreement| H
    L -->|Mismatch or error| W[Withhold fields]
    W --> H
    M --> Q[GET /lookup]
    Q --> D[Simulated dependency with timeout retries]
    M --> S[Process-local request window]
    S --> G[GET /metrics and release recommendation]
```

The two routes share instrumentation. Lookup is an independent fault simulator. The app returns a review response without storing a queue or recording any decision.

## Try an intake

Run `uvicorn main:app --port 8000` and open [interactive API docs](http://localhost:8000/docs). In another terminal run

```sh
curl -s http://localhost:8000/intake -H 'Content-Type: application/json' -d '{"text":"DEMO-42\nUrgency: emergency"}'
curl -i 'http://localhost:8000/lookup/demo?fail=true'
curl -s http://localhost:8000/metrics
```

The first call returns

```json
{"status":"needs_review","reason":"human_validation_required","fields":{"reference":"DEMO-42","urgency":"urgent"}}
```

Add a second distinct reference and the parser withholds the reference. Conflicting urgency labels produce `unknown`. The parser treats every matching reference as a candidate, including quoted text. Reviewers must check the document.

## Optional model comparison

With Ollama running locally and llama3.2 installed, launch `LLM_ENABLED=1 LLM_MODEL=llama3.2 uvicorn main:app`. The model receives synthetic text at localhost:11434. A mismatch returns `source_mismatch`. A timeout or malformed response returns `extraction_failed`. Both withhold all fields. Agreement can still be wrong. This conservative comparison sacrifices recall on variations that the parser misses.

[Tests](test_platform.py) simulate model agreement, unsupported references, malformed responses and timeout. The [first live draft trial](https://github.com/durgashree03-rgb/intake-platform/actions/runs/50126370753) verified four synthetic drafts for structure and citations. Independent semantic evaluation remains open. Before enabling a model for a pilot, compare both paths on independently labeled examples and report field accuracy, withheld fraction and latency separately.

## Verification and limits

[GitHub Actions](.github/workflows/checks.yml) runs tests and the drill on pushes and pull requests. Deployment is manual. Run this demonstration on loopback only. The failure switch, lack of authentication and process-local metrics make it unsuitable for public hosting.
