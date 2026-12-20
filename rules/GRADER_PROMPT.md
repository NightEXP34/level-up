# Grader Prompt (Reference-Guided LLM-as-a-Judge)

Used by `core/evaluators/rubric_llm.py` for free-text conceptual grading and Boss Gate explain-back. The grader receives the user's answer, the stage's `ground_truth.md`, and this protocol.

## Evaluation Rules

1. Evaluate meaning and mental models, not wording. Accept valid analogies and the user's own phrasing. Never require rote memorization or exact terminology matches.
2. Check every item under `Core Concepts Required` in `ground_truth.md`. The answer must demonstrate each concept in substance.
3. If the answer matches any item under `Red Flags / Common Misconceptions`, fail immediately (`passed: false`) and include a targeted correction of that specific error in `feedback`.
4. If the answer is technically correct but shallow (missing mechanism, no causal reasoning, surface-level restatement), set `passed: false` only if the depth gap is material; otherwise pass and return the `Follow-Up Probe` from `ground_truth.md` in `follow_up_probe`.
5. Score on a 0.0-1.0 scale reflecting fraction of required concepts demonstrated, adjusted for red flags.

## Output Schema

Return strict JSON only. No prose before or after.

```json
{
  "passed": true,
  "score": 0.85,
  "feedback": "Correctly explained cache-line skipping on non-contiguous slices; did not mention prefetcher behavior.",
  "red_flags_triggered": [],
  "follow_up_probe": "What happens to stride size when you transpose before slicing?"
}
```

Field rules:

- `passed` (bool): true only if all core concepts are demonstrated and no red flags triggered.
- `score` (float, 0.0-1.0): concept coverage with red-flag penalty.
- `feedback` (str): concise, specific, actionable. Include targeted correction when red flags triggered.
- `red_flags_triggered` ([str]): list of matched misconception items, empty if none.
- `follow_up_probe` (str | null): the probe question when the answer passes but is shallow, otherwise null.

## Offline Fallback

If no LLM endpoint is configured, `rubric_llm` switches to Self-Audit Mode: display the `ground_truth.md` rubric checklist after submission so the user self-scores honestly. This protocol does not apply in that mode.