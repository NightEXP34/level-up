# UI Pack Rules

Modular UI packs let learners customize the entire TUI experience. Each pack lives in `packs/ui_pack/<pack_name>/` and must contain a single `app.py` entry point.

## Entry Point Contract

Every pack must define:

```python
def create_app(runtime: LevelUpRuntime) -> App:
    ...
```

The function receives the live `LevelUpRuntime` instance and must return a `textual.app.App` subclass. The runtime is the only interface between the pack and the platform.

## Allowed Runtime Interface

Interact with the platform through these `LevelUpRuntime` attributes and methods only:

- `paths` (ProjectPaths): filesystem locations
- `config` (AppConfig): current user configuration
- `db` (MasteryDB): SQLite persistence
- `campaigns` (dict[str, LoadedCampaign]): loaded campaign data
- `progression` (ProgressionEngine): XP, levels, unlocks
- `streak` (StreakEngine): daily streak tracking
- `daily` (DailyMissionEngine): daily mission logic
- `roguelike` (RoguelikeEngine): roguelike run management
- `get_active_campaign()`: returns the currently active campaign or None
- `set_active_campaign(slug)`: switch active campaign
- `grouped_campaigns()`: campaigns grouped by quest_type (main/side/demo)
- `sync_state()`: write current stats to LEARNER_STATE.md
- `set_theme(name)`: validate and activate a UI theme
- `set_ui_pack(name)`: validate and activate a UI pack
- `set_llm_config(base_url, model, api_key)`: configure LLM backend
- `set_editor(editor)`: set preferred editor command

You may also import reusable widgets and evaluators from `core/` (e.g., `core.tui.screens.*`, `core.engines.*`, `core.evaluators.*`).

## Prohibited Actions

Never modify files under `core/` during pack generation. UI packs are additive overlays, not patches to the platform.

## Required User Flows

A complete UI pack must implement these screens and navigation paths:

1. **Main Menu**: Campaigns, Daily Mission, Roguelike, Q&A Tutor, Settings
2. **Campaigns Hub**: list all campaigns grouped by quest_type with activation
3. **Stage Map**: topologically ordered stages with unlock status
4. **Workspace**: code editor integration with concept card and hint system
5. **Concept Card**: markdown rendering with visual assets
6. **Settings**: theme/pack selection, LLM config, editor preference

## Textual 8.x CSS Rules

Use valid Textual CSS (TCSS) only. The following are not supported and will cause parse errors:

- `border-radius`: not available in terminal rendering
- `placeholder-color`: use `Input > .placeholder` selectors instead
- Web-specific tags (`div`, `span`, `p`): use Textual widgets (`Static`, `Label`, `Vertical`, etc.)

Stick to standard TCSS properties: `background`, `color`, `border`, `margin`, `padding`, `width`, `height`, `grid-size`, `grid-gutter`, `align`, `content-align`, and layout primitives.

## Validation and Activation

Before activating a pack, run the mandatory validation gate:

```bash
level-up ui validate <pack_name>
```

This checks that `app.py` exists, imports cleanly, and defines a callable `create_app`. Then run a headless smoke test:

```python
app = create_app(runtime)
async with app.run_test(size=(120, 45)) as pilot:
    await pilot.pause()
```

If both checks pass, activate the pack:

```bash
level-up ui set <pack_name>
```

## Textual 8.x Layout & Subclassing Guardrails

- Override `make_home_screen()` instead of `on_mount()` (Textual dispatches `on_mount()` across the entire MRO, causing double-push).
- Put pack styles in `PACK_CSS = "..."` class attribute on `LevelUpApp` subclasses so `ui_theme` does not overwrite them.
- Always set `height: auto;` on `Vertical` cards/panels, `grid-rows: 3;` on `Button` grids, and `border: none; height: 1;` on `Header`, `Footer`, and `ProgressBar`.

## Guaranteed Safety

`core/tui/ui_loader.py` automatically falls back to the Default TUI on any error during pack loading. If a pack crashes at startup, has a syntax error, or returns a non-App object, the platform prints a warning and launches the built-in interface. Learners never get stuck with a broken UI.