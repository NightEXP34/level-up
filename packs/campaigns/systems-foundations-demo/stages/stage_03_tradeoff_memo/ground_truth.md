# Ground Truth: Backpressure Trade-Off Memo

## Core Concepts Required

The memo must demonstrate, in the learner's own words:

- Blocking producers: keeps memory bounded and loses no data, but propagates
  slowness upstream; producer latency grows and upstream callers may time out
  or retry-storm.
- Dropping (newest or oldest): keeps latency flat and memory bounded, but
  loses data. Dropping newest keeps the most recent data; dropping oldest
  keeps history but loses the tail. Either way, silent loss is a correctness
  concern.
- A reasoned split between the two workloads: telemetry tolerates gaps, so
  dropping, sampling, or shedding is acceptable; a financial ledger cannot
  lose records, so blocking (or spilling to durable storage with backpressure)
  is required.
- An explicit trade-off statement: memory bounds and latency predictability
  versus data completeness. Accepting valid analogies and alternative
  phrasings is fine; rote recitation of the strategy names is not required.

## Red Flags / Common Misconceptions

- Claiming one strategy is universally best ("always block" or "always drop")
  without tying the choice to the workload's data-loss tolerance.
- Claiming dropping is safe for the financial ledger because "we can
  reconstruct the data later" without naming a concrete reconstruction source.
- Claiming blocking is free: it shifts cost to producer latency and upstream
  timeouts, and can cascade failures.
- Confusing drop-newest with drop-oldest semantics.
- Suggesting an unbounded queue as a solution ("just make the queue bigger"),
  which only defers the memory exhaustion problem.

## Follow-Up Probe

If the answer is correct but shallow, ask: "If the telemetry collector starts
dropping 40% of samples during a spike, how would you detect that, and would
you prefer to shed load at the edge instead? Why?" (Expected: mention of drop
rate metrics/alerting and edge shedding to protect downstream capacity.)