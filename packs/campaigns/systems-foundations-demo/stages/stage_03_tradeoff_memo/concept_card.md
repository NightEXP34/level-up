# Concept Card: Backpressure & Drop-vs-Block

When a producer outruns a consumer, an unbounded queue grows until memory
exhausts. Backpressure is any mechanism that stops the queue from growing
without silently corrupting the system's guarantees.

## The main strategies

- Block the producer: the producer waits until space is available. Memory stays
  bounded and no data is lost, but producer latency grows and upstream callers
  may time out.
- Drop newest: reject incoming items when full. Cheap, bounded memory, but the
  most recent data (often the most relevant) is lost.
- Drop oldest: evict the oldest item to make room. Bounded memory, keeps recent
  data, but silently loses history.
- Load shedding: reject work earlier in the pipeline (at the edge) to protect
  downstream services, often with an explicit error so callers can retry.

## Choosing between them

The decision hinges on what losing data costs:

- Metrics, telemetry, live dashboards: gaps are tolerable; dropping (or
  sampling) keeps latency predictable.
- Financial ledgers, audit logs, orders: losing data is unacceptable; block,
  apply backpressure, or spill to durable storage instead.

There is no free option: you trade memory bounds, latency predictability, and
data completeness against each other.