# Curriculum Authoring Rules

Any model (frontier cloud or mid-tier local) generating or updating a campaign must comply with these rules. Zero silent fabrication is allowed anywhere in this document's scope.

## 1. 3-Tier Grounding Protocol

Declare the tier in `campaign.yaml` (`grounding_tier`).

### Tier 1: Web-Grounded (Recommended)

Base Knowledge + Web MCP / web fetch. Mandatory for fast-evolving APIs, modern hardware specs, recent papers, and clinical/regulatory domains. Record source URLs and library/spec versions in `campaign.yaml` or `ground_truth.md`.

### Tier 2: Local-Docs Grounded (Offline High-Accuracy)

Base Knowledge + user files placed in `references/` (PDFs, textbooks, lecture slides, datasheets). Cite local filenames and sections in the campaign content.

### Tier 3: Base Knowledge Only (Fallback with Mandatory Transparency)

Permitted only when neither Web MCP nor `references/` is available. Then:

- Create/update `UNCERTAINTY_LOG.md` inside the campaign folder.
- Tag every stage with `confidence: high | medium | low` in `stage.yaml`.
- Flag every version-sensitive claim, unverified number, compiler flag, or uncertain fact with `[NEEDS_VERIFICATION]` and explain why it may be unreliable.

## 2. High-Risk Domain Guardrail

For Medicine, Pharmacy, Clinical Care, Legal, or Safety-Critical Engineering campaigns, Tier 1 or Tier 2 is strongly required. If forced into Tier 3:

- Refuse to fabricate exact dosages, clinical protocols, legal advice, or safety margins.
- Mark such content `[NEEDS_VERIFICATION]`.
- Set `risk_level: "high_risk"` in `campaign.yaml` and inject an explicit educational disclaimer that also appears in the TUI banner.

## 3. Mandatory Self-Test Gate (Anti-Broken-Task Rule)

For every generated `code_runner` or `structured_check` stage:

1. Run verification against the unmodified `starter/` and confirm it **FAILS**.
2. Write a temporary reference solution in an isolated temp directory and run verification; confirm it **PASSES**.
3. Delete the temporary reference solution. Never leak solutions into `starter/`.
4. Run `level-up validate <campaign_slug>` and confirm it exits 0.

A stage that cannot pass this gate must not ship.

## 4. Visual Authoring Rule

Prefer programmatic diagrams over freeform AI image generation: Mermaid, Graphviz, Matplotlib, or SVG->PNG rendering. Programmatic output guarantees accurate labels and legible text. Place rendered assets in the campaign's `assets/` directory and reference them from `stage.yaml` `visual_assets`.

## 5. Bare-Metal Workspace Guardrail

Generated practice workspaces must include configuration hints (e.g., `.aiexclude` files or editor settings guidance) that encourage learners to disable inline AI code completion during hands-on drills.

## 6. Curriculum Depth & Anti-Shallow-Pack Standards

### No Shallow Stubs

Never generate a 3–4 stage "toy" campaign for a real learner unless the user explicitly asks for a mini sprint or demo. Real campaigns must be structured as multi-month learning arcs aligned to the user's `state/LEARNER_STATE.md`.

### Minimum Scope Benchmarks

- **Anchor / Main Quest Campaign:** 12–20+ stages across 4–5 progressive tracks (fundamentals -> core mechanics -> systems/hardware/applied mastery -> trade-offs & capstone; designed for 2–4 months at 30–60 min/day).
- **Side-Quest Campaign:** 10–15+ stages across 3–4 progressive tracks starting from genuine entry-level basics (e.g., `print`/variables/control flow for bare-metal coding) up to independent fluency and debugging.

### Per-Stage Depth Requirements

- `concept_card.md`: Must teach a real mental model — intuition, concrete analogy, mechanism, edge-case/pitfall, and cost/trade-off summary (never thin 3-bullet summaries).
- `prompt.md`: Explicit task spec with exact signatures/schemas, concrete examples, edge cases, and constraints.
- `starter/`: Clean bare-metal scaffolding (or realistic broken code for bug-hunt stages); never leaks solutions.
- `tests/`: Must cover happy paths, boundary conditions, empty/invalid inputs, and core invariants (not a single trivial assertion).
- `ground_truth.md`: Substantive, domain-accurate `Core Concepts Required`, `Red Flags / Common Misconceptions`, and `Follow-Up Probe`.
- **Visuals:** Every visually/structurally dense track must include at least one programmatic diagram (`assets/*.png`) with legible, non-overlapping labels.

### Chunked Authoring Workflow

Author multi-month campaigns in cohesive track-by-track batches (3–4 stages per batch), validating each batch incrementally, and finish with `level-up validate --all --self-test`.

## 7. Absolute-Zero Scaffolding Rule

When a learner starts from zero in programming, early stages (Act 0-1) must use plain top-level scripts verified via `stdout` or module-level variables. Never force `def`, type annotations, `raise NotImplementedError`, or `class` before those concepts are taught in the curriculum. The first stages should feel like guided discovery, not formal software engineering.

## 8. Required File Structures

All packs must validate against `core/schemas/campaign.py`.

### `campaign.yaml`

```yaml
slug: "ml-computer-architecture"
title: "ML & Computer Architecture Foundations"
domain: "computer_science"          # computer_science, biology, accounting, pharmacy, aerospace, ...
risk_level: "standard"              # standard | high_risk
grounding_tier: "tier_1_web"        # tier_1_web | tier_2_local_docs | tier_3_base_only
quest_type: "main"                  # main | side | demo
language: "en"                      # ISO 639-1 code; personal campaigns use learner's preferred language from state/LEARNER_STATE.md
ui_pack: null                       # optional: name of UI pack in packs/ui_pack/ (null = default)
version: "1.0.0"
description: "Hands-on fundamentals bridging Python, systems architecture, and ML hardware utilization."
tracks:
  - id: "core"
    name: "Core Fundamentals"
```

Personal generated campaigns should use the learner's preferred language from `state/LEARNER_STATE.md` (while public repo docs and engine code stay in English).

### `stage.yaml`

```yaml
id: "stage_01_memory_layout"
title: "Contiguous Memory & Tensor Strides"
track: "core"
prerequisites: []                   # List of stage IDs required to unlock
concepts: ["memory_layout", "tensor_strides", "cache_locality"]
difficulty: 2                       # 1 to 5
xp_reward: 150
confidence: "high"                  # high | medium | low
evaluator:
  type: "code_runner"               # code_runner | structured_check | rubric_llm
  entrypoint: "tests/test_stage.py"
  timeout_seconds: 15
visual_assets:
  - path: "assets/stride_layout.png"
    caption: "Row-major memory layout vs strided tensor view"
hints:
  tier_1: "Conceptual nudge (-10% XP)"
  tier_2: "Pseudocode or doc pointer (-30% XP)"
  tier_3: "Partial solution skeleton (-60% XP)"
boss_gate:
  enabled: true
  prompt: "In 2-4 sentences, explain why non-contiguous slicing hurts cache locality."
  ground_truth: "ground_truth.md"
```

### `ground_truth.md`

Required sections (used by `rubric_llm` and Boss Gate explain-back, per `rules/GRADER_PROMPT.md`):

- `Core Concepts Required`: meaning-based criteria; accepts valid analogies and the user's own phrasing; never requires rote memorization.
- `Red Flags / Common Misconceptions`: specific factual errors that trigger immediate fail plus targeted correction.
- `Follow-Up Probe`: one concise question the grader asks when the answer is technically correct but too shallow.