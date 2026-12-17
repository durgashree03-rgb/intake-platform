# Release decision and incident drill

## Decision record

Keep intake and observability in one process for a reproducible local demo. A lock protects counters and the bounded window. The service copies the window before calculating the gate to avoid holding the lock during analysis. Multiple workers would each report a partial view. Move measurement to a shared metrics backend before scaling out.

Retry only simulated idempotent reads after a timeout. Delays of 10 and 20 ms keep the exercise short. A network client would also need per-attempt deadlines, a total deadline and jitter. Avoid automatically replaying writes that could create duplicate work.

## Proposed pilot criteria

The delivery lead and service owner agree on a sample objective of 99% successful and fast requests. Count a 5xx or a response slower than 500 ms once, even when both apply. Exclude health checks, metrics and 4xx responses. The last 1,000 eligible responses form the window. Wait for 100 before making a recommendation. The remaining allowance equals floor(window size / 100) minus bad requests.

The lifetime success rate counts all non-5xx responses, including client errors. Use the window for release decisions. An HTTP 200 with missing fields can still represent a poor extraction experience. The model owner must independently review mismatches and field quality before enabling model mode.

## Incident exercise

1. The on-call engineer captures the request ID, window size, remaining allowance and last known good revision. Keep document text out of incident notes.
2. The delivery lead pauses rollout when the budget turns negative. The service owner checks whether failures follow the dependency, a latency spike or the release. Reproduce with the isolated drill.
3. If a model change caused the regression, disable model mode and restart with the prior configuration. For an application regression, restore the last verified build. A restart clears local evidence, so preserve the snapshot first.
4. The on-call engineer validates healthy lookups, a synthetic intake and a fresh representative window. The release owner resumes only after the gate permits it and the quality review passes. The team records the cause and assigns a regression test.

**Example stakeholder update**

We paused the simulated release after two failed lookups in 101 requests. The service owner is checking dependency timeouts. We will reassess after the recovery sample and intake review.
