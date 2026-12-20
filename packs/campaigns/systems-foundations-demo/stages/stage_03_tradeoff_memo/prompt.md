# Task: Design Decision Memo

You are designing the ingestion path for a platform that handles two workloads
through the same bounded queue component:

1. A live telemetry collector (sensor metrics feeding a real-time dashboard).
2. A financial ledger writer (transaction records that must be persisted).

Write a single-paragraph design decision memo (150-300 words) in
`starter/response.md` that:

- Compares blocking producers vs dropping newest vs dropping oldest for the
  bounded queue.
- States which strategy (or combination) you would choose for the telemetry
  collector and which for the ledger writer, and why.
- Names the trade-off explicitly: what you gain and what you give up with
  each choice (memory bounds, latency predictability, data completeness).

Your response is graded against a rubric by an LLM grader. Be concrete:
explain consequences, not just definitions.