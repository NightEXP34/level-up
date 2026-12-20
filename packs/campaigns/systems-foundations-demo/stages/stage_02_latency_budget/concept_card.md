# Concept Card: Latency Budgets & Little's Law

## Latency budgeting

A request's end-to-end latency is the sum of its critical path: the serial
stages it must pass through one at a time, plus, for each parallel fan-out,
only the slowest branch. Parallel work hides latency; serial work accumulates
it.

## Little's Law

For any stable system:

    L = lambda * W

- L: average number of items in the system (in-flight requests, queue depth,
  concurrency needed).
- lambda: arrival/completion rate (requests per second).
- W: average time each item spends in the system (seconds).

Example: to sustain 200 req/s with each request in flight for 0.021 s, you
need L = 200 * 0.021 = 4.2, so 5 concurrent workers (round up).

## Bottleneck analysis

The bottleneck is the stage with the largest contribution to the critical
path. Improving a non-bottleneck stage does not reduce end-to-end latency;
only widening the bottleneck (or moving work off it) helps.

## Serial vs parallel

- Serial: A then B then C. Latency adds: tA + tB + tC.
- Parallel: A, B, C at once. Latency is max(tA, tB, tC), but you pay in
  concurrency (see Little's Law).