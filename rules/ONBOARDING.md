# Onboarding Protocol

Model-agnostic protocol for any AI coding agent initializing `level-up` for a consumer. Follow the steps in order. Do not skip the validation gate in Step 4.

## Step 1: Core Installation

Install the `core/` package so the `level-up` command works from any directory:

```bash
# Preferred (uv):
uv pip install -e .

# Fallback (pip):
pip install -e .
```

Verify:

```bash
level-up doctor
```

If `doctor` fails, fix the environment before continuing. Do not proceed to profiling with a broken install.

## Step 2: Dual-Path Learner Profiling

Ask the user which path they prefer.

### Path A: Cross-AI Memory Import (Recommended)

1. Display the prompt in `rules/MEMORY_IMPORT_PROMPT.md` verbatim, with this instruction:

   > "Copy the prompt below and paste it into another AI assistant that already has memory of you (e.g., ChatGPT, Claude, Gemini, Grok). Paste its output back here so I can personalize your learning environment without making you answer everything from scratch."

2. Parse the pasted output into `state/LEARNER_STATE.md` using the template below.
3. Ask only the missing operational questions: target campaign(s), daily time budget, preferred LLM grading backend/endpoint, and UI preference.

### Path B: Direct Interactive Interview

If the user has no prior AI memory or prefers manual setup, run a concise 5-7 question interview covering:

1. Background and current academic/career stage.
2. Target domains and goals.
3. Current skill gaps.
4. Learning style (analogies, visual diagrams, hands-on drills, theory-first).
5. Daily time budget.
6. Preferred LLM grading backend (local endpoint, cloud API, or none).
7. UI preference (Default TUI or custom theme).

Then write `state/LEARNER_STATE.md`.

### `state/LEARNER_STATE.md` Template

Use this exact structure. The `<!-- AUTO-SYNC:START -->` / `<!-- AUTO-SYNC:END -->` block is maintained by `core/db/state_sync.py`; never place profile content inside it, and never delete the markers.

```markdown
# Learner State

## Profile
<!-- Filled from Memory Import or Direct Interview. Do not edit inside AUTO-SYNC markers. -->
- Background:
- Focus fields & goals:
- Strengths:
- Known gaps:
- Tools & environment:

## Learning Preferences
- Style:
- Preferred analogies/visuals:
- Daily time budget:

## Active Campaigns
- Campaign:
- Current level:
- Priority (Anchor / Side-Quest):

<!-- AUTO-SYNC:START -->
## Auto-Synced Stats (managed by core/db/state_sync.py)
- Streak: 0 days
- Shields: 0
- Top 5 weakest concepts: (none yet)
<!-- AUTO-SYNC:END -->
```

## Step 3: UI Preference & LLM Endpoint

1. Ask whether the user wants the **Default TUI** (fast, reliable, zero risk) or a **Custom Generated UI Theme** written to `packs/ui_theme/`. Custom themes load through `core/tui/theme_loader.py` and fall back to the Default UI automatically on any error.
2. Optionally generate a **Modular UI Pack** in `packs/ui_pack/<pack_name>/` following `rules/UI_PACK_RULES.md`. UI packs replace the entire TUI interface while still using the platform runtime. Manage them with:

```bash
level-up ui list
level-up ui validate <pack_name>
level-up ui set <pack_name>
```

3. Configure the LLM endpoint for grading and Q&A:

```bash
level-up config
```

Supported backends: local OpenAI-compatible server (Ollama, llama.cpp, vLLM), cloud API (OpenRouter, Gemini, Anthropic), or none. With no endpoint configured, `rubric_llm` falls back to Self-Audit Mode.
4. List available themes with `level-up theme list`, validate a specific theme with `level-up theme validate <name>`, and activate it with `level-up theme set <name>`.

## Step 4: Campaign Generation

1. Propose a complete multi-month track & stage blueprint (12–20+ stages for Anchor campaigns, 10–15+ stages for Side-Quest campaigns, starting from true foundations per `state/LEARNER_STATE.md`) and confirm scope with the user BEFORE generating any files. Do not stop at a 3–4 stage stub unless the user explicitly requests a mini sprint.
2. Generate one or more campaigns inside `packs/campaigns/<campaign_slug>/` following `rules/CURRICULUM_RULES.md` exactly (grounding tier, self-test gate, visual authoring rules, and anti-shallow-pack standards).
3. Run the mandatory validation gate:

```bash
level-up validate --all --self-test
```

Setup is not complete until this exits with zero errors.

## Step 5: Launch

Tell the user to run:

```bash
level-up
```

The TUI launches immediately. Done.