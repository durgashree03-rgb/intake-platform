# From a synthetic fax to a review queue

A referral arrives twice. The reference is readable, but the urgency is missing. The reviewer needs a specific question to ask. The delivery lead needs a count of unique referrals needing follow-up. Neither needs a duplicate row.

```mermaid
flowchart TD
  A[Synthetic JSON batch] --> B[ETL client]
  B -->|HTTP POST| C[Review API]
  C --> D[Shared extraction module]
  D --> E[Retrieve applicable rules]
  E --> F{Draft generation enabled?}
  F -->|Yes| G[Local model and citation checks]
  F -->|No or fallback| H[Rule text]
  G --> I[Human review response]
  H --> I
  I --> J[Validate outcome and event ID]
  J --> K[PostgreSQL transaction]
  K --> L[UTC daily totals]
```

## Reproduce locally

Use a new disposable PostgreSQL database named intake_lab with local authentication. Run from the repository root after installing the README requirements.

```sh
python -m pip install 'psycopg[binary]>=3.2,<4'
createdb intake_lab
export DATABASE_URL=postgresql:///intake_lab
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f schema.sql
uvicorn review:app --host 127.0.0.1 --port 8001
```

In a second terminal with the same virtual environment and database setting run

```sh
export DATABASE_URL=postgresql:///intake_lab
python pipeline.py referrals.json
python pipeline.py referrals.json
psql "$DATABASE_URL" -c 'SELECT * FROM daily_review ORDER BY reason'
TEST_DATABASE_URL="$DATABASE_URL" python -m unittest -v test_review
```

Four input rows represent three unique events. Expect three inserts then zero. There are two missing-field events and one complete event. Only the synthetic event ID, reason and load timestamp are retained. The time dimension is ingestion day. Immutable event IDs are supplied by the producer. If the same ID yields a different reason, the entire batch fails. Two different documents with the same ID and reason are indistinguishable. In a production contract require immutable producer IDs and a source version.

## ADR 001 · A bounded assistant

The API chooses rules by missing field. Four rules are small enough to retrieve by key. A vector index would add a service and approximate matches. With Ollama running locally, start the review API with `DRAFT_ENABLED=1` to generate a reminder from only the retrieved rule text. Keep `LLM_ENABLED=0` for rules-based extraction. Enabling extraction separately sends synthetic text to the local extraction model. This is a constrained retrieval and generation workflow with no autonomous actions. Exact citations cannot guarantee a truthful note. A human must check the draft. No treatment, approval or denial is produced by the workflow.

## ADR 002 · Keep the transaction short

Complete the HTTP work before taking database locks. Sort keys to reduce deadlock risk. The primary key arbitrates concurrent inserts. A conflicting replay raises an exception inside the transaction, so earlier writes in that batch roll back. The command reads a bounded demo file into memory. Partition larger inputs by source batch and persist a checkpoint only after commit.

## Operate and release

| Signal or risk | Owner | Response and exit condition |
| --- | --- | --- |
| More than 10% fallback after 10 model attempts | Model lead | Check /quality, disable DRAFT_ENABLED and rerun synthetic examples. Review notes manually before re-enabling. |
| Availability or latency budget exhausted | SRE | Hold rollout, follow [incident steps](PLAYBOOK.md) and confirm a new sample. |
| Conflicting event outcomes | Data lead | Stop the import, reconcile producer IDs and replay once. Verify totals. |
| Raw text in operational data | Security owner | Block release. Inspect logs and columns. Restrict access before resuming. |

Counters are process-local and reset on restart. The alert is a JSON flag, with no external pager. The original intake service returns request IDs and logs unexpected failures. The review API exposes aggregate counts. Avoid request-body logging.

**Pilot plan** · First run CI and the duplicate replay. Next run an isolated synthetic shadow trial with draft generation off, then enable a small reviewed sample. The delivery lead records fallback rate, reviewer corrections and batch totals before expanding. On regression, stop the worker, disable generation, restore the last passing build and retain the ledger. Use a database backup before any future destructive migration. Recovery requires reconciling daily totals and replaying the last acknowledged batch.

**Example stakeholder update** · We held the import because one event ID changed meaning. The database rolled back the batch. The data lead is validating the source IDs. We will report reconciled totals before resuming.
