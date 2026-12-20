# Uncertainty Log

Campaign: `systems-foundations-demo`
Grounding tier: `tier_3_base_only` (base knowledge only; no web access or local references were used)

## Why tier_3_base_only is acceptable here

All three stages cover timeless, foundational computer science and systems
principles that do not depend on fast-moving APIs, hardware generations, or
recent publications:

- Ring buffers, modulo indexing, and bounded memory (Stage 1) are stable
  textbook data-structure material.
- Latency budgeting, Little's Law, and bottleneck analysis (Stage 2) are
  standard performance-engineering concepts.
- Backpressure and drop-vs-block trade-offs (Stage 3) are long-standing
  distributed-systems design patterns.

## Known synthetic numbers

The latency figures in Stage 2 (`stage_02_latency_budget`) are illustrative,
synthetic, order-of-magnitude numbers chosen so the arithmetic is clean. They
are for calculation practice only and are not hardware-specific benchmarks.
No real system was measured, and no claim is made that any production
pipeline exhibits these timings.

## Confidence tagging

Every stage declares `confidence: high` in its `stage.yaml`, reflecting that
the graded content is definitional and verifiable against standard references
(e.g., any operating systems or data structures textbook).