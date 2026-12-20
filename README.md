# level-up

A gamified terminal learning platform. It runs any discipline (CS, biology, accounting, pharmacy, aerospace, languages) as a campaign of stages with XP, streaks, boss gates, and deterministic verification. Works with cloud LLMs, local models, or no LLM at all.

## Repository Layout

| Path | Purpose |
| --- | --- |
| `core/` | Application engine: CLI, TUI, evaluators, progression, SQLite state. Do not modify during pack generation. |
| `rules/` | Agent protocols: onboarding, curriculum authoring, grading. |
| `state/` | Private user state (profile, `mastery.db`, workspace). Gitignored. |
| `references/` | Optional user-provided PDFs/textbooks for offline grounding. |
| `packs/` | Generated content: campaigns and optional UI themes. Safe to regenerate or share. |
| `docs/` | Project specification. |

## Quickstart

Requires Python 3.11+.

```bash
git clone <this repo> && cd level-up
pip install -e .        # or: uv pip install -e .
level-up doctor         # verify install
level-up                # launch the TUI
```

First-time setup is driven by an AI coding agent following `rules/ONBOARDING.md`. See Consumer Onboarding below.

## CLI Commands

| Command | Description |
| --- | --- |
| `level-up` | Launch the TUI. |
| `level-up validate [--all \| <slug>]` | Validate campaign schemas, asset paths, and self-test gates. |
| `level-up doctor` | Check install, environment, and state health. |
| `level-up config` | Configure the LLM endpoint (local OpenAI-compatible, cloud API, or none). |
| `level-up pack export <slug> [--output <path>]` | Export a campaign cartridge to a zip archive. |
| `level-up pack import <archive> [--force]` | Import a campaign cartridge from a zip archive. |
| `level-up pack list` | List installed campaign cartridges. |
| `level-up theme list` | List available UI themes. |
| `level-up theme validate <name>` | Validate a custom UI theme file. |
| `level-up theme set <name>` | Activate a UI theme. |

## Consumer Onboarding

An AI agent initializes the workspace in five steps (`rules/ONBOARDING.md`):

1. Install the package and verify with `level-up doctor`.
2. Build the learner profile via one of two paths:
   - Path A: paste the prompt in `rules/MEMORY_IMPORT_PROMPT.md` into another AI assistant that has memory of you, then paste its output back.
   - Path B: answer a 5-7 question interview.
3. Choose the Default TUI or a custom theme in `packs/ui_theme/`, and set the LLM endpoint with `level-up config`.
4. Generate campaigns per `rules/CURRICULUM_RULES.md`, then pass `level-up validate --all`.
5. Run `level-up`.

## Campaign Cartridges

Campaigns are designed as multi-month branching curricula (12–20+ stages per Anchor campaign) governed by `rules/CURRICULUM_RULES.md`.

A campaign is a self-contained folder in `packs/campaigns/<slug>/` with zero user state, so it can be zipped and shared:

```text
packs/campaigns/<slug>/
├── campaign.yaml        # metadata, domain, grounding tier, tracks
├── UNCERTAINTY_LOG.md   # required for Tier 3 (base-knowledge-only) campaigns
├── assets/              # diagrams rendered via Mermaid/Graphviz/Matplotlib
└── stages/<stage_id>/
    ├── stage.yaml       # prerequisites, XP, evaluator, hints, boss gate
    ├── concept_card.md
    ├── prompt.md
    ├── starter/         # starter code or answer template
    ├── tests/           # verification scripts or answer keys
    └── ground_truth.md  # rubric for LLM grading and boss gates
```

Three evaluator types cover any discipline:

| Evaluator | Use case | Cost |
| --- | --- | --- |
| `code_runner` | pytest/shell assertions against user code | Zero tokens |
| `structured_check` | Numeric tolerance, keyword sets, table completion | Zero tokens |
| `rubric_llm` | Free-text explanations, graded against `ground_truth.md` | Low tokens; falls back to self-audit with no endpoint |

Stages form a branching DAG via `prerequisites`. Progress, XP, and mastery scores live in `state/mastery.db`; streaks and shields are account-wide.

## Roguelike Mode

Unlocked-stage interleaved runs with 3 lives. Modifiers: `no_hint`, `bug_hunt`, `time_attack`. Weakness feedback from failed runs feeds into Daily Missions automatically.

## Custom UI Themes

Place `.tcss` files in `packs/ui_theme/`. The TUI loads them through `core/tui/theme_loader.py` and falls back to the default theme on any parse or load error. Use `level-up theme list`, `level-up theme validate <name>`, and `level-up theme set <name>` to manage themes.

## Development

```bash
pip install -e ".[dev]"
pytest
```

Tests live in `tests/` and run with `pytest-asyncio` in auto mode.