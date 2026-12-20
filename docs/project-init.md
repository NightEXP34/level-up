# `level-up` — Master Project Specification & Architecture Blueprint

## 1. Project Vision & Core Philosophy

**`level-up`** is a domain-agnostic, model-agnostic, gamified Terminal User Interface (TUI) learning platform and interactive workspace launched globally via the `level-up` CLI command.

### Core Purpose
- **Partner with AI, Not Spectate:** Designed for learners who want to build genuine independent fundamentals, mental models, and *muscle memory* in their target fields while still leveraging AI for orchestration, curriculum generation, and structured feedback.
- **Anti-Procrastination ("Anti-Sloth") Design:** Uses game loops (levels, XP, streaks with shields, boss gates, daily missions, and roguelike review runs) to sustain momentum without turning learning into hollow gamification.
- **Domain-Agnostic by Default:** Not restricted to Computer Science. The architecture supports any discipline—including Computer Science, Machine Learning, Computer Architecture, Accounting, Biology, Pharmacy, Medicine, Aerospace, Languages, and Music.
- **Model-Agnostic & Compute-Efficient:** Works seamlessly across frontier cloud models, hybrid cloud-orchestrator + local-worker setups, or standalone mid-tier local agents. Deterministic verification is prioritized whenever possible, and conceptual LLM grading uses compact, reference-guided rubrics so even lightweight local models can grade accurately at low compute cost.

---

## 2. Consumer Experience & Onboarding Flow

When a user clones the repository and instructs an AI coding agent to initialize/build it, the agent **must** follow `rules/ONBOARDING.md`.

### Step-by-Step Consumer Flow
1. **Clone & Bootstrap:** User clones `level-up` and tells their agent to install and initialize the project.
2. **Core Installation:** The agent installs the `core/` Python package in editable/global mode so the `level-up` command works from any terminal directory.
3. **Learner Profiling ("About Me") — Dual-Path Onboarding:**
   - **Path A — Cross-AI Memory Import (Recommended):**
     The agent presents the ready-to-copy prompt stored in `rules/MEMORY_IMPORT_PROMPT.md` with clear instructions:
     > *"Copy the prompt below and paste it into another AI assistant that already has memory of you (e.g., ChatGPT, Claude, Gemini, Grok). Paste its output back here so I can personalize your learning environment without making you answer everything from scratch."*
     Once the user pastes the output, the agent parses it into `state/LEARNER_STATE.md` and asks **only missing operational questions** (target campaign(s), daily time budget, preferred LLM grading backend/endpoint, and UI preference).
   - **Path B — Direct Interactive Interview:**
     If the user has no prior AI memory (or prefers manual setup), the agent conducts a concise 5–7 question interview covering background, current skill gaps, learning style (e.g., analogies, visual diagrams, hands-on drills), time constraints, and target domains, then writes `state/LEARNER_STATE.md`.
4. **Campaign & UI Generation:**
   - The agent asks whether the user wants the **Default TUI** (fast, reliable, zero risk) or a **Custom Generated UI Theme** in `packs/ui_theme/` (automatically falling back to Default UI on any error).
   - The agent generates one or more modular campaigns inside `packs/campaigns/<campaign_slug>/` following `rules/CURRICULUM_RULES.md`.
   - The agent runs `level-up validate --all` to ensure every schema, asset path, and self-test gate passes before declaring setup complete.
5. **Ready to Play:** The user types `level-up` in their terminal, and the TUI launches immediately.

---

## 3. Repository Architecture

Strict separation between **immutable core engine (`core/`)**, **agent protocol rules (`rules/`)**, **portable private user state (`state/`)**, **optional offline references (`references/`)**, and **modular generated content (`packs/`)**.

```text
level-up/
├── docs/
│   └── PROJECT_SPEC.md              # This master specification
├── rules/                           # Mandatory agent protocols (model-agnostic)
│   ├── ONBOARDING.md                # Consumer setup & dual-path interview script
│   ├── MEMORY_IMPORT_PROMPT.md      # Copy-pasteable prompt for external AI memory export
│   ├── CURRICULUM_RULES.md          # 3-Tier Grounding, Self-Test Gate, High-Risk Guardrails, Schemas
│   └── GRADER_PROMPT.md             # Reference-guided LLM-as-a-Judge protocol for local/cloud graders
├── core/                            # Fixed application engine (do not break during pack generation)
│   ├── cli.py                       # Global `level-up` CLI entry point (run, validate, export, doctor)
│   ├── config.py                    # App settings, LLM endpoint config (local OpenAI-compat / cloud API / none)
│   ├── db/
│   │   ├── models.py                # SQLite schema & queries (streaks, shields, XP, mastery ledger, logs)
│   │   └── state_sync.py            # Syncs summary stats & weakness snapshots to state/LEARNER_STATE.md
│   ├── schemas/
│   │   ├── campaign.py              # Pydantic v2 models for campaign.yaml, stage.yaml, task specs
│   │   └── validator.py             # Structural, asset, and Self-Test Gate validator
│   ├── evaluators/
│   │   ├── base.py                  # Abstract Evaluator interface
│   │   ├── code_runner.py           # Deterministic script/unit-test/benchmark runner
│   │   ├── structured_check.py      # Deterministic non-code checker (numeric tolerance, tables, matching)
│   │   └── rubric_llm.py            # Reference-guided LLM grader using ground_truth.md
│   ├── engines/
│   │   ├── progression.py           # Branching DAG unlock logic, XP, Hint Ladder deductions, Boss Gate
│   │   ├── streak.py                # Global streak, low-friction daily trigger, Streak Shield auto-earn/consume
│   │   ├── daily.py                 # Daily Mission loader/selector targeting low-mastery concepts
│   │   └── roguelike.py             # [Wave 2] Interleaved run engine (floors, lives, modifiers)
│   ├── media/
│   │   └── image_viewer.py          # Terminal image protocol detector + fallback + OS external pop-out
│   └── tui/
│       ├── app.py                   # Default Textual TUI application
│       ├── theme_loader.py          # Safely loads packs/ui_theme/ with fallback to default theme
│       └── screens/                 # Home, Campaign Selector, Stage Map, Workspace/IDE, Concept Card, Daily, Q&A
├── state/                           # Private portable memory (MUST be in .gitignore)
│   ├── LEARNER_STATE.md             # Portable Markdown profile readable by any external/harness agent
│   ├── mastery.db                   # SQLite database for progress, mastery scores, streaks, run history
│   └── workspace/                   # User's active working solutions & scratchpad per campaign/stage
├── references/                      # Optional user-provided PDFs/textbooks/papers for Tier 2 Grounding
├── packs/                           # Modular generated content (safe to regenerate or share)
│   ├── ui_theme/                    # Optional custom TUI CSS/theme overrides
│   └── campaigns/
│       └── <campaign_slug>/         # Self-contained, portable "Cartridge"
│           ├── campaign.yaml        # Campaign metadata, domain, grounding tier, DAG structure
│           ├── UNCERTAINTY_LOG.md   # Explicit confidence & verification log (mandatory for Tier 3)
│           ├── assets/              # Visual diagrams (PNG/SVG rendered via Mermaid/Graphviz/Matplotlib)
│           └── stages/
│               └── <stage_id>/
│                   ├── stage.yaml           # Stage metadata, prerequisites, XP, evaluator type, hints, boss gate
│                   ├── concept_card.md      # Concise mental model + visual asset references
│                   ├── prompt.md            # Task instructions
│                   ├── starter/             # Starter code or structured answer template
│                   ├── tests/               # Verification scripts or structured answer keys
│                   └── ground_truth.md      # Rubric for rubric_llm & Boss Gate explain-back
├── pyproject.toml                   # Packaging & console script entry (`level-up = "core.cli:main"`)
├── .gitignore                       # Ignores `state/`, `__pycache__/`, `.venv/`, temp artifacts
└── README.md
```

---

## 4. Recommended Tech Stack

Keep dependencies lean, cross-platform (Linux/macOS/WSL), and easy for both local and cloud agents to maintain:
- **Language:** Python 3.11+
- **TUI Framework:** `textual` + `rich` (modern terminal UI, built-in code/text editors, layout splits, CSS theming)
- **Terminal Image Rendering:** `textual-image` (or auto-detecting Kitty/Sixel/iTerm2 + Unicode half-block fallback) + `pillow`
- **CLI Framework:** `typer`
- **Schema Validation:** `pydantic>=2.0` + `pyyaml`
- **Persistence:** Built-in `sqlite3` (zero external DB server needed)
- **LLM Client (for `rubric_llm`, Daily Missions, Q&A):** `httpx` or official `openai`-compatible client (supports local Ollama/llama.cpp/vLLM servers such as `Qwen4-35B-A3B` and cloud routers like OpenRouter/Gemini/Anthropic via unified env/config)
- **Testing & Code Runner:** `pytest` + isolated subprocess execution with strict timeouts
- **Diagram Generation (for curriculum authoring):** Optional helper hooks for Mermaid CLI / Graphviz / Matplotlib -> PNG/SVG

---

## 5. Core Features & Mechanics

### 5.1 Modular Multi-Campaign System ("Cartridges")
- Users can install or generate **one or many independent campaigns** (e.g., User A runs only `ml-computer-architecture`; User B runs `compsci`, `molecular-biology`, and `aerospace-propulsion` simultaneously).
- **Branching Skill Tree (DAG):** Within each campaign, stages declare `prerequisites: [...]`. Early stages cover fundamentals, then branch into specialized tracks (e.g., Fundamentals -> Branch A: Machine Learning / Branch B: Computer Vision / Branch C: Systems & Hardware).
- **State Isolation:**
  - **Global (Account-wide):** Daily Streak counter, Streak Shields, total active days.
  - **Per-Campaign:** Level, XP, unlocked stages, per-concept Mastery Ledger (`0.0` to `1.0`).
- **Portability:** Because `packs/campaigns/<slug>/` contains zero user state, any campaign folder can be zipped/shared or imported as a standalone cartridge.

### 5.2 Portable Learner Memory (`state/LEARNER_STATE.md`)
- External harnesses and local workers often lack persistent cross-session memory.
- `state/LEARNER_STATE.md` serves as the **single source of truth** inside the cloned repository, automatically kept concise and updated with:
  1. Learner profile & background (from Memory Import or Onboarding Interview)
  2. Learning style & preferred analogies/visual preferences
  3. Active campaigns, current levels, and Anchor vs. Side-Quest priority
  4. Top 5 weakest concepts (auto-synced from `mastery.db`) so any agent generating a Daily Mission or answering Q&A immediately adapts to real gaps.

### 5.3 Domain-Agnostic Verification Engine (3 Evaluator Plugins)
Every task declares an evaluator type so non-CS disciplines work natively without wasting LLM tokens:

1. **`code_runner` (Deterministic — Zero Token Cost):**
   - Runs `pytest`, shell scripts, or custom performance/correctness assertions against the user's file in `state/workspace/` inside a timeout-guarded subprocess.
   - Supports coding, data analysis, ML tensor/batching drills, systems/debugging scripts.
2. **`structured_check` (Deterministic — Zero Token Cost):**
   - Evaluates structured non-code submissions (JSON/YAML/form inputs inside the TUI):
     - Numerical calculations with configurable tolerance margins (e.g., pharmacy dosage, accounting balance sheets, aerospace thrust/drag calculations).
     - Exact/case-insensitive keyword sets, ordered steps, classification matching, or table completion.
3. **`rubric_llm` (Reference-Guided LLM-as-a-Judge — Low Token Cost):**
   - Evaluates free-text conceptual explanations, case diagnoses, mechanism walkthroughs, or architectural trade-offs.
   - Reads the stage's `ground_truth.md` and `rules/GRADER_PROMPT.md` so even small/mid-tier local models grade reliably.
   - **Mandatory `ground_truth.md` Structure:**
     - `Core Concepts Required`: Meaning-based criteria (accepts valid analogies and user's own phrasing; never requires rote memorization).
     - `Red Flags / Common Misconceptions`: Specific factual errors that trigger an immediate fail + targeted correction.
     - `Follow-Up Probe`: 1 concise question the grader asks if the user's answer is technically right but too shallow.
   - **Offline/No-LLM Fallback:** If no local or cloud LLM endpoint is configured, `rubric_llm` gracefully switches to **Self-Audit Mode** (displays `ground_truth.md` rubric checklist after submission so the user self-scores honestly).

### 5.4 Visual-First TUI & Image Rendering
- Many learners build mental models far faster when theory is paired with diagrams.
- **Concept Card Panel:** Every stage includes a toggleable **Concept Card** displaying concise mental-model text alongside visual assets from `assets/`.
- **Multi-Protocol Image Rendering:**
  1. Auto-detect terminal capability: **Kitty Graphics Protocol**, **Sixel**, or **iTerm2 inline images**.
  2. Graceful fallback to **Unicode half-block color rendering** on basic terminals.
  3. **Hotkey `[v]` (External Pop-out Viewer):** Instantly opens the full-resolution image in the OS default viewer (`xdg-open` / `open` / `start`) for dense visuals (anatomical diagrams, GPU memory hierarchies, biochemical pathways, circuit schematics).
- **Visual Authoring Rule:** Agents generating campaigns should prefer **programmatic diagrams** (Mermaid, Graphviz, Matplotlib, SVG->PNG) over freeform AI image generation to guarantee accurate labels and legible text.

### 5.5 Anti-Cheating & Active-Recall Mechanics
- **Hint Ladder (3 Tiers):**
  - *Tier 1:* Conceptual nudge / guiding question (`-10% XP`).
  - *Tier 2:* Pseudocode, formula reminder, or exact documentation section (`-30% XP`).
  - *Tier 3:* Partial solution skeleton (`-60% XP`).
- **Concept Card Lock:** Accessible freely during normal study, automatically **locked** during Boss Gates and Roguelike runs (unlockable only by spending XP via Hint Ladder).
- **Boss Gate ("Explain-Back"):** At the end of a chapter/module, passing a deterministic `code_runner` or `structured_check` task triggers a mandatory 2–4 sentence conceptual defense graded by `rubric_llm` to prevent passing purely via trial-and-error.
- **Bare-Metal Workspace Guardrail:** Generated practice workspaces include configuration hints (e.g., `.aiexclude` / editor settings guidance) encouraging learners to disable inline AI code completion during hands-on drills.

### 5.6 Anti-Sloth Progression: Streak, Daily Mission, & Roguelike Mode
- **Streak + Streak Shield:**
  - Any completed stage task, Daily Mission, or 10-minute micro-drill satisfies the daily streak (low activation energy to defeat procrastination).
  - User automatically earns **1 Streak Shield** every **5 consecutive active days** (max 3 stored). Missing a day consumes a shield instead of resetting the streak to 0.
- **Daily Mission:**
  - Pulls weak concepts from `mastery.db` (`score < 0.7`) and generates or selects a focused 10–20 minute challenge scaled to the user's current level.
- **Roguelike Mode *(Wave 2 implementation; DB schema ready in Wave 1)*:**
  - *Interleaved Practice* & *Spaced Repetition* disguised as a dungeon run.
  - Draws randomized challenges exclusively from **already-unlocked stages** so the learner faces unlabeled problems without chapter hints.
  - Run mechanics: **3 Lives**, escalating **Floors**, and optional engineering modifiers (**No-Hint**, **Bug Hunt** [fix a broken snippet/case], **Time Attack**).
  - Any concept that causes a life loss is automatically flagged in `mastery.db` to resurface in the next Daily Mission.
- **Context-Aware Q&A Mode:**
  - Built-in TUI tab where the user can ask conceptual questions using their configured LLM backend. Reads `LEARNER_STATE.md` and current stage context, instructed to teach via analogies and Socratic hints rather than spoiling active task solutions.

---

## 6. Agent Governance Rules (`rules/`)

The building agent must create four well-structured Markdown protocol files inside `rules/`.

### 6.1 `rules/CURRICULUM_RULES.md` — 3-Tier Grounding & Quality Gates
Any model (frontier cloud or mid-tier local) generating or updating a campaign **must** comply with these rules:

1. **3-Tier Grounding Protocol:**
   - **Tier 1 — Web-Grounded *(Recommended)*:** Uses Base Knowledge + Web MCP / web fetch. Mandatory for fast-evolving APIs, modern hardware specs, recent papers, and clinical/regulatory domains. Must record source URLs and library/spec versions in `campaign.yaml` or `ground_truth.md`.
   - **Tier 2 — Local-Docs Grounded *(Offline High-Accuracy)*:** Uses Base Knowledge + user files placed in `references/` (PDFs, textbooks, lecture slides, datasheets). Must cite local filenames/sections.
   - **Tier 3 — Base Knowledge Only *(Fallback with Mandatory Transparency)*:** Permitted when neither Web MCP nor `references/` is available.
     - Must create/update `UNCERTAINTY_LOG.md` inside the campaign folder.
     - Must tag every stage with `confidence: high | medium | low`.
     - Must explicitly flag version-sensitive claims, unverified numbers, compiler flags, or uncertain facts using `[NEEDS_VERIFICATION]` and explain *why* they may be unreliable. **Zero silent fabrication allowed.**
2. **High-Risk Domain Guardrail:**
   - For Medicine, Pharmacy, Clinical Care, Legal, or Safety-Critical Engineering campaigns: **Tier 1 or Tier 2 is strongly required**. If forced into Tier 3, the agent must refuse to fabricate exact dosages/clinical protocols, mark them `[NEEDS_VERIFICATION]`, and inject an explicit educational disclaimer into `campaign.yaml` and the TUI banner.
3. **Mandatory Self-Test Gate (Anti-Broken-Task Rule):**
   - For every generated `code_runner` or `structured_check` stage, the agent must:
     1. Run verification against the unmodified `starter/` -> confirm **FAIL**.
     2. Write a temporary reference solution in an isolated temp directory and run verification -> confirm **PASS**.
     3. Delete the temporary reference solution (never leak solutions into `starter/`).
     4. Run `level-up validate <campaign_slug>` -> confirm **0 errors**.

### 6.2 `rules/MEMORY_IMPORT_PROMPT.md` — Ready-to-Copy Prompt Template
Include this exact copy-pasteable prompt inside `rules/MEMORY_IMPORT_PROMPT.md` so the onboarding agent can display it verbatim to consumers:

```markdown
You are helping me export my learning profile so I can import it into my personal learning workspace (`level-up`). Summarize what you know about me from our past conversations and your stored memory.

Rules:
- Avoid first-person ("I", "my") and second-person ("you", "your") pronouns; refer to me neutrally as "the user".
- Only include verified facts from our history; do not guess or invent details.
- Output ONLY the structured summary below with no intro or outro filler.

Sections:
1. Background & Current Stage: Education, profession, or current academic/career phase.
2. Focus Fields & Goals: Primary fields of study/work, target career goals, and secondary interests/hobbies.
3. Strengths & Learning Style: How the user learns fastest (e.g., analogies, visual diagrams, hands-on drills, theory-first) and proven strengths.
4. Known Skill Gaps & Challenges: Technical/domain weaknesses, study habits, time-management struggles, or blockers the user wants to fix.
5. Tools, Environment & Preferences: Relevant hardware/software workflows, preferred language/tone, and explicit rules the user asked you to follow.
```

---

## 7. Data Contracts (YAML & SQLite Schemas)

All generated packs must validate against `core/schemas/campaign.py`.

### `campaign.yaml` (Example Contract)
```yaml
slug: "ml-computer-architecture"
title: "ML & Computer Architecture Foundations"
domain: "computer_science"          # e.g., computer_science, biology, accounting, pharmacy, aerospace
risk_level: "standard"              # standard | high_risk (triggers educational disclaimer banner)
grounding_tier: "tier_1_web"        # tier_1_web | tier_2_local_docs | tier_3_base_only
version: "1.0.0"
description: "Hands-on fundamentals bridging Python, systems architecture, and ML hardware utilization."
tracks:
  - id: "core"
    name: "Core Fundamentals"
  - id: "ml_hw"
    name: "ML & Hardware Utilization"
  - id: "cv_systems"
    name: "Computer Vision Systems"
```

### `stage.yaml` (Example Contract)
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
  tier_1: "Compare how adjacent elements along axis 0 vs axis 1 sit in linear RAM."
  tier_2: "Inspect `tensor.stride()` and `tensor.is_contiguous()` before reshaping."
  tier_3: "Call `.contiguous()` before `.view()`, or use `.reshape()` when safe."
boss_gate:
  enabled: true
  prompt: "In 2-4 sentences, explain why non-contiguous slicing hurts cache locality during matrix ops."
  ground_truth: "ground_truth.md"
```

### `state/mastery.db` (Core Tables)
- `global_profile`: `streak_days`, `streak_shields`, `last_active_date`, `active_campaign_slug`
- `campaign_progress`: `campaign_slug`, `xp`, `level`, `updated_at`
- `stage_status`: `campaign_slug`, `stage_id`, `status` (`locked | unlocked | completed`), `best_xp`, `hints_used`, `completed_at`
- `concept_mastery`: `campaign_slug`, `concept_id`, `mastery_score` (`0.0–1.0`), `attempts`, `failures`, `last_practiced_at`
- `daily_missions`: `date`, `campaign_slug`, `target_concepts_json`, `status`, `xp_awarded`
- `roguelike_runs`: `run_id`, `campaign_slug`, `modifiers_json`, `floors_cleared`, `failed_concepts_json`, `started_at`, `ended_at` *(prepared in Wave 1 for Wave 2)*

---

## 8. Implementation Roadmap (Execution Plan for Build Agent)

Build cleanly in two waves so the platform becomes usable quickly without over-engineering.

### Wave 1 — Complete Functional MVP (Build First)
1. **Project Scaffolding & CLI:** `pyproject.toml` exposing global `level-up` CLI (`level-up`, `level-up validate`, `level-up doctor`, `level-up config`), `.gitignore` protecting `state/`.
2. **Governance Docs:** Author complete `rules/ONBOARDING.md`, `rules/MEMORY_IMPORT_PROMPT.md`, `rules/CURRICULUM_RULES.md`, and `rules/GRADER_PROMPT.md`.
3. **Core Data & Validation:** Implement Pydantic schemas (`core/schemas/`), SQLite DB initialization + migrations (`core/db/`), `LEARNER_STATE.md` syncer, and `level-up validate`.
4. **All 3 Evaluators:** Implement `code_runner`, `structured_check`, and `rubric_llm` (with OpenAI-compatible local/cloud endpoint support + offline Self-Audit fallback).
5. **Progression & Anti-Sloth Engine:** DAG stage unlocking, XP/Leveling, Hint Ladder deductions, Boss Gate explain-back flow, Streak + Streak Shield logic, and Daily Mission selector.
6. **Default Visual TUI:** Textual app with:
   - Home Dashboard (Global Streak/Shields, Active Campaign, Continue Leveling, Daily Mission, Q&A, Switch Campaign, Roguelike placeholder/teaser)
   - Campaign Switcher & Branching Stage Map
   - Interactive Workspace / IDE view (embedded editor + external editor launch option `$EDITOR`, Run/Submit button, Hint Ladder modal)
   - Toggleable Concept Card with multi-protocol inline image rendering + `[v]` External Pop-out Viewer.
7. **Starter Demo Cartridge + Tests:** Include one minimal, validated sample campaign (showing all 3 evaluator types + 1 programmatically generated diagram) plus automated `pytest` unit tests for `core/`.

### Wave 2 — Expansion (After Wave 1 Passes All Tests & Real Usage)
1. **Roguelike Mode:** Full playable dungeon loop over unlocked stages with 3 lives, floor scaling, modifiers (`No-Hint`, `Bug Hunt`, `Time Attack`), and automatic Weakness Ledger feedback.
2. **Custom UI Theme Pack Support:** Onboarding workflow + CSS/theme sandbox inside `packs/ui_theme/` with automatic fallback.
3. **Cartridge Import/Export CLI:** `level-up pack export <slug>` and `level-up pack import <archive>` for sharing campaigns across users.

---

## 9. Agent Execution Acceptance Criteria (Wave 1 Done Definition)

The build agent must verify all of the following before completing Wave 1:
- [ ] Running `level-up --help` and `level-up doctor` succeeds cleanly from outside the repo directory.
- [ ] `pytest` passes all unit tests covering schemas, DB state, streak shields, DAG unlocking, and all 3 evaluators (including mocked LLM + offline fallback).
- [ ] `level-up validate --all` passes with zero errors on the included sample campaign.
- [ ] Image rendering gracefully degrades without crashing in non-Kitty/non-Sixel terminals, and hotkey `[v]` triggers external viewer safely.
- [ ] `state/` is properly gitignored and `rules/ONBOARDING.md` + `rules/MEMORY_IMPORT_PROMPT.md` are ready for immediate first-time consumer onboarding.

