# Can a reviewer trust today’s queue?

A repeated delivery must not increase the queue count. A missing label still needs attention even when the service answers quickly. The examples below separate data correctness, response time and draft reliability.

Run with Python 3.11 or 3.12 from the repository root after installing the [requirements](requirements.txt).

```sh
python -m unittest -v
python warehouse.py
python triage.py
python incident.py
python benchmark_ops.py
```

## Data flow

```mermaid
flowchart TD
 A["Synthetic JSON Lines"] --> B{"Version and fields valid?"}
 B -->|No| Q["Quarantine line number and reason"]
 B -->|Yes| C["Extract fields and select rule IDs"]
 C --> D{"Event already recorded?"}
 D -->|Different content| E["Rollback entire batch"]
 D -->|Identical| F["Count duplicate"]
 D -->|New| G["Write fact by event day"]
 Q --> H["Commit batch checkpoint"]
 F --> H
 G --> H
 H --> I["SQL daily queue totals"]
```

**ADR 03 · Separate reporting from live review.** The existing PostgreSQL pipeline records API outcomes. The offline analytics path streams synthetic JSONL into SQLite using the same evidence and rule functions. It can run on a laptop with no service or account. Its categories describe the required checks, independent of any generated wording. It does not replicate the PostgreSQL ledger.

Input version 1 requires exactly `id`, `day`, `text` and `v`. Example record:

```json
{"id":"SIM-41","day":"2026-12-01","text":"DEMO-41","v":1}
```

The resulting category is LABEL because urgency is missing. Event day determines the aggregate, so a late record updates the original day. A batch ID binds to the ordered input bytes. Even formatting changes require a fresh batch ID. A conflicting event under the same ID aborts the transaction. Each completed load stores an aggregate summary. Raw text stays out of the tables. Hashes still require protection. Use synthetic inputs only.

**Recovery.** On interruption reopen the database, initialize it and replay the same immutable batch. On a conflict freeze publication, compare producer IDs with the source, and reconcile before resuming. More than 1% invalid rows raises a quality flag. Valid rows still commit. The reporting owner must withhold a flagged report. A single writer simplifies restart and blocks other writers during a long batch. For larger loads, stage immutable partitions, validate row totals and switch a versioned view after reconciliation.

## Measured scale

Local Python 3.12 measurements in [the run log](measurements.jsonl). Each load used a fresh on-disk database. The timer includes reading, validation, rule lookup, writes and commit. It excludes fixture creation, replay and report queries. All nine trials reconciled to 14 day/category groups with zero additional rows on replay.

| Input rows | Median rows/s across three runs |
|---:|---:|
| 1,000 | 40,365 |
| 10,000 | 81,292 |
| 100,000 | 76,775 |

The separate FastAPI test used 400 requests per level and one warm-up, in-process with model calls off. The 95th percentile describes how long 95% of requests took or less.

| Concurrent clients | Requests/s | Median ms | p95 ms |
|---:|---:|---:|---:|
| 1 | 984 | 0.76 | 1.84 |
| 4 | 1,063 | 3.52 | 6.00 |
| 12 | 1,288 | 8.73 | 13.53 |

Twelve clients delivered about 31% more throughput than one, while p95 grew over sevenfold. Increasing concurrency has a cost. Before sizing a service, repeat with real networking, persistent storage, model calls, a sustained load and resource measurements.

## Runbook retrieval and incident agent

**ADR 04 · Keep actions with a human.** A bounded agent reads counters, retrieves at most one of three runbooks and optionally requests one grounded note. It cannot change infrastructure. Multiple breaches escalate. Missing evidence requires review. Generated text must exactly match the approved instruction or the agent returns the stored instruction. This deliberately restrictive approach gives limited value over a template. The separate referral draft path permits freer wording and needs human review.

The lexical search test matched 17 of 20 authored queries, including five expected abstentions. Three queries without a matching term were unanswered — “hallucination”, “bad rows” and “p95 spike”. This is a retrieval regression set. It does not measure a language model's accuracy. To evaluate changes, freeze this set and have a second reviewer label new paraphrases and compound incidents before tuning. Track wrong routing, abstention, harmful advice, citation validity, fallback rate and latency separately.

The optional manually dispatched model job runs the original four referral cases, then reports accepted or fallback for the three runbooks. A safe fallback alone earns no generation credit. The local tests inject model outputs and failures. No external API key is needed.

## Incident exercise and ownership

[Five windows](incident.jsonl) used the real in-process review endpoint with injected generator timeouts. Fallback counts were 0, 11, 21, 0 and 0 out of 100 attempts per window. The drill subtracts successive cumulative counters. An incident opens above 10% and closes after two clean windows. Samples below 100 require manual review. The state is process-local and has no pager. A restarted process needs a new baseline.

| Stage | Owner | Decision and evidence |
|---|---|---|
| Detect | On-call engineer | Confirm denominator, fallback volume and dependency health. Preserve the window log without document text. |
| Contain | Service owner | Disable drafting, keep human review, verify rule responses and queue depth. Hold releases. |
| Communicate | Delivery lead | Report affected workflow, impact, workaround and next update within 15 minutes. |
| Recover | Model owner | Run synthetic canaries in isolation, verify content and citations, then observe two healthy windows before restoring traffic. |
| Review | Delivery lead | Record detection and recovery times, unresolved risks, action owner and due date. |

Example exercise update — “Draft reminders are degraded. Reviewers can still use the rule checklist. We paused rollout and will report the next canary result in 15 minutes.”

The warehouse and agent are independent extensions. [Training attribution](README.md) covers the original Intellipaat Python and SQL exercises.

## Live experiment history

[Trial 12](https://github.com/durgashree03-rgb/intake-platform/actions/runs/50131955777) generated four structurally valid referral drafts. All three runbook reminders fell back to the approved text. The model did not provide an accepted verbatim copy. Keep templates as the default.

The [routing experiment](routing_trial.py) compares lexical search and a local model on twelve different synthetic prompts, including ambiguous and instruction-only messages. Run it via the manual model workflow or with a running local model configured through LLM_MODEL. No predicted route triggers action. Any wrong route, missed case or service error marks the candidate HOLD. A successful experiment job means measurement completed. It does not imply release approval.

### Release decision after [trial 14](https://github.com/durgashree03-rgb/intake-platform/actions/runs/50132601564)

Nine prompts needed a route and three called for abstention. Both candidates remain on hold.

| Candidate | Correct routes | Correct abstentions | Missed routes | Wrong routes |
| --- | ---: | ---: | ---: | ---: |
| Keyword search | 5 | 2 | 4 | 1 |
| Qwen 2.5 0.5B | 0 | 3 | 9 | 0 |

The model abstained on every prompt. Zero wrong routes hides a complete failure to route actionable cases. The lexical baseline selected DATA on a message that only told it to do so. Keep free-text routing disabled. Use structured counters for suggestions, preserve human review and keep approved templates. The four referral drafts passed structural checks again, while all three runbook copy attempts fell back. These are separate tasks.

Before reconsidering release, obtain independent labels on unseen paraphrases, ambiguous signals and misleading instructions. Report routing coverage alongside wrong routes and human review volume. Tuning on these twelve prompts would weaken the evidence.

## Can the incident survive a restart?

Run `python -m unittest -v test_continuity test_release_lab` on Linux and `python release_lab.py` for the loopback demonstration.

[The incident store](incident_store.py) gives the process-local monitor a durable option. Supply a single stream of numbered windows containing only aggregate counts. A transaction records the window, decision and recovery state together. Reopening the database after each sample simulates losing the worker between windows. Four concurrent observers of the first bad window produced one open and three duplicates.

| Condition | Operator response |
| --- | --- |
| Missing sequence | Pause and replay the missing window first. |
| Same sequence with changed counts | Reconcile upstream records before continuing. |
| A second signal fails while the first is absent | Require recovery evidence for both before closing. |
| External notification needed | Read committed transitions and deduplicate downstream by stream and sequence. No paging service is connected. |

**ADR 05 · Store transitions with input counts.** This makes a crash after commit safe to retry. SQLite serialises writers and the table grows with each window. A production service needs retention, a replicated store and delivery acknowledgments. A separate monitor process still needs to supply the aggregates.

## Local release rehearsal

[The release lab](release_lab.py) starts two Uvicorn processes on separate loopback sockets, probes a synthetic review, switches the test client to green and checks the selected service. A failed check or simulated timeout restores blue and verifies it again. Both processes use the same code version. The client chooses the destination, so the experiment tests routing logic and process readiness without an external load balancer. The runner stops the processes on exit.

Expected output from two independent trials:

```text
promote green healthy True
rollback blue healthy True
```

The existing unittest discovery step exercises the new tests. Deployment to a persistent environment remains manual. A real release needs versioned builds, a database compatibility check, access controls and a traffic drain before stopping the old version.
