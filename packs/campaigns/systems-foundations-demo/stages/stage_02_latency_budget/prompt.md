# Task: Latency Budget for a Request Pipeline

A request pipeline processes each request through five stages:

| Stage     | Type     | Latency per stage |
|-----------|----------|-------------------|
| parse     | serial   | 2 ms              |
| auth      | serial   | 3 ms              |
| fanout    | parallel | 3 workers, each 10 ms (all run concurrently) |
| aggregate | serial   | 5 ms              |
| respond   | serial   | 1 ms              |

The system must sustain 200 requests per second.

Note: these are illustrative synthetic numbers for calculation practice, not
hardware benchmarks.

## Your job

Fill in `starter/answer.yaml` with:

1. `total_latency_ms`: total critical-path latency for one request, in ms.
   (Serial stages add up; the parallel fanout segment contributes only its
   slowest worker.)
2. `little_law_concurrency`: the minimum whole number of concurrent request
   slots needed to sustain 200 req/s, using Little's Law (L = lambda * W,
   rounded up).
3. `bottleneck_stage`: the name of the single stage that dominates the
   critical path (one word, lowercase).
4. `lifecycle_order`: the five stage names listed in the order a request
   passes through them.
5. `stage_latencies_ms`: a mapping of each stage name to its per-stage
   latency in ms as given in the table.

The structured checker in `tests/answer_key.yaml` grades your submission.