"""Roguelike Mode screen: setup view with modifiers and run view with floors."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Checkbox, Footer, Header, Markdown, Static, TextArea

from core.engines.roguelike import (
    ROGUELIKE_MODIFIERS,
    FloorOutcome,
    RoguelikeEngine,
    RoguelikeSession,
)
from core.evaluators import get_evaluator
from core.schemas.campaign import LoadedCampaign
from core.tui.screens.concept_card import ConceptCardPanel
from core.tui.screens.workspace import SelfAuditModal

MODIFIER_LABELS = {
    "no_hint": "No-Hint",
    "bug_hunt": "Bug Hunt",
    "time_attack": "Time Attack",
}


class RoguelikeScreen(Screen):
    BINDINGS = [
        Binding("ctrl+r", "submit_floor", "Submit"),
        Binding("c", "toggle_concept", "Concept"),
        Binding("h", "open_hints", "Hints"),
        Binding("escape", "leave_or_abandon", "Back"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.session: RoguelikeSession | None = None
        self.campaign: LoadedCampaign | None = None
        self.floor_workspace: Path | None = None
        self.primary_file: Path | None = None
        self.floor_started_at: float = 0.0
        self._timer_active = False

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with VerticalScroll(id="rl-setup"):
            yield Static("", id="rl-setup-title")
            yield Static("", id="rl-setup-info")
            with Vertical(id="rl-modifiers"):
                yield Checkbox("No-Hint (+25% XP)", id="mod-no-hint")
                yield Checkbox("Bug Hunt (+25% XP)", id="mod-bug-hunt")
                yield Checkbox("Time Attack 120s/floor (+25% XP)", id="mod-time-attack")
            yield Button("Start Roguelike Run", id="btn-start-run")
            yield Static("", id="rl-run-history")
        with Vertical(id="rl-run"):
            yield Static("", id="rl-hud", markup=True)
            yield Markdown("", id="rl-prompt")
            with Vertical(id="rl-concept-host"):
                pass
            yield TextArea(id="rl-editor")
            yield Static("", id="rl-feedback", markup=True)
            with Horizontal(id="rl-actions"):
                yield Button("Submit (ctrl+r)", id="btn-rl-submit")
                yield Button("Hints (h)", id="btn-rl-hints")
                yield Button("Concept (c)", id="btn-rl-concept")
                yield Button("Abandon Run", id="btn-rl-abandon")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#rl-run", Vertical).styles.display = "none"
        self._refresh_setup()

    def _refresh_setup(self) -> None:
        app = self.app
        title = self.query_one("#rl-setup-title", Static)
        info = self.query_one("#rl-setup-info", Static)
        history = self.query_one("#rl-run-history", Static)
        start_btn = self.query_one("#btn-start-run", Button)

        campaign = app.get_active_campaign()
        self.campaign = campaign
        engine = RoguelikeEngine(app.db)

        if campaign is None:
            title.update("[bold]Roguelike Mode[/bold]")
            info.update(
                "[yellow]No active campaign. Pick one from the campaign list first.[/yellow]"
            )
            start_btn.disabled = True
            history.update("")
            return

        eligible = engine.eligible_stages(campaign)
        title.update(f"[bold]Roguelike Mode[/bold] [dim]{campaign.spec.title}[/dim]")
        info.update(
            f"[bold]Eligible unlocked stages:[/bold] {len(eligible)}\n"
            "[dim]Randomized floors, 3 lives, bonus XP per modifier. "
            "Failed concepts feed your next Daily Mission.[/dim]"
        )
        start_btn.disabled = len(eligible) == 0

        runs = engine.list_runs(campaign.spec.slug)
        if not runs:
            history.update("[dim]No runs recorded yet.[/dim]")
            return
        lines = ["[bold]Recent runs:[/bold]"]
        for run in runs[:5]:
            status = "active" if run.ended_at is None else "ended"
            mods = ", ".join(run.modifiers) or "none"
            lines.append(
                f"  [cyan]{run.run_id}[/cyan] {status} | "
                f"floors cleared: {run.floors_cleared} | modifiers: {mods}"
            )
        history.update("\n".join(lines))

    @on(Button.Pressed, "#btn-start-run")
    def _btn_start(self) -> None:
        self.action_start_run()

    @on(Button.Pressed, "#btn-rl-submit")
    def _btn_submit(self) -> None:
        self.action_submit_floor()

    @on(Button.Pressed, "#btn-rl-hints")
    def _btn_hints(self) -> None:
        self.action_open_hints()

    @on(Button.Pressed, "#btn-rl-concept")
    def _btn_concept(self) -> None:
        self.action_toggle_concept()

    @on(Button.Pressed, "#btn-rl-abandon")
    def _btn_abandon(self) -> None:
        self.action_leave_or_abandon()

    def action_start_run(self) -> None:
        campaign = self.campaign
        if campaign is None:
            self.app.notify("No active campaign.", severity="warning")
            return
        modifiers = []
        if self.query_one("#mod-no-hint", Checkbox).value:
            modifiers.append("no_hint")
        if self.query_one("#mod-bug-hunt", Checkbox).value:
            modifiers.append("bug_hunt")
        if self.query_one("#mod-time-attack", Checkbox).value:
            modifiers.append("time_attack")

        engine = RoguelikeEngine(self.app.db)
        try:
            self.session = engine.start_run(campaign, modifiers=modifiers)
        except ValueError as exc:
            self.app.notify(str(exc), severity="error")
            return

        self.query_one("#rl-setup", VerticalScroll).styles.display = "none"
        self.query_one("#rl-run", Vertical).styles.display = "block"
        self._enter_floor()

    def _enter_floor(self) -> None:
        session = self.session
        if session is None or session.current_floor is None:
            return
        floor = session.current_floor
        self.floor_started_at = time.monotonic()
        self._ensure_floor_workspace()
        self._load_prompt()
        self._load_buffer()
        self._rebuild_concept_host()
        self.query_one("#rl-feedback", Static).update("")
        self._refresh_hud()
        self._sync_timer()

    def _sync_timer(self) -> None:
        session = self.session
        time_attack = session is not None and "time_attack" in session.modifiers
        if time_attack and not self._timer_active:
            self.set_interval(1.0, self._refresh_hud)
            self._timer_active = True
        elif not time_attack and self._timer_active:
            self._timer_active = False

    def _refresh_hud(self) -> None:
        session = self.session
        hud = self.query_one("#rl-hud", Static)
        if session is None or session.current_floor is None:
            return
        floor = session.current_floor
        hearts = "[red]" + "\u2665" * session.lives + "[/red]" + \
            "[dim]" + "\u2661" * (session.max_lives - session.lives) + "[/dim]"
        mods = ", ".join(MODIFIER_LABELS.get(m, m) for m in session.modifiers) or "none"
        if floor.time_limit_seconds is not None:
            elapsed = int(time.monotonic() - self.floor_started_at)
            remaining = max(0, floor.time_limit_seconds - elapsed)
            timer = f"{remaining}s"
        else:
            timer = "--"
        hud.update(
            f"[bold]Floor {floor.floor_number}[/bold] | "
            f"Lives: {hearts} | "
            f"XP: {session.xp_earned} | "
            f"Modifiers: {mods} | "
            f"Timer: {timer}"
        )

    def _load_prompt(self) -> None:
        session = self.session
        if session is None or session.current_floor is None:
            return
        floor = session.current_floor
        text = ""
        if floor.stage.prompt_path.is_file():
            text = floor.stage.prompt_path.read_text(encoding="utf-8", errors="replace")
        if floor.prompt_override:
            text = f"{floor.prompt_override}\n\n{text}"
        self.query_one("#rl-prompt", Markdown).update(text or "*(no prompt available)*")

    def _ensure_floor_workspace(self) -> None:
        session = self.session
        if session is None or session.current_floor is None:
            return
        floor = session.current_floor
        workspace = (
            self.app.paths.workspace_dir
            / "_roguelike"
            / session.run_id
            / f"floor_{floor.floor_number}"
        )
        workspace.mkdir(parents=True, exist_ok=True)

        existing = [p for p in workspace.iterdir() if p.name != ".aiexclude"]
        if not existing and floor.stage.starter_dir.is_dir():
            for item in floor.stage.starter_dir.iterdir():
                target = workspace / item.name
                if item.is_dir():
                    shutil.copytree(item, target, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, target)

        aiexclude = workspace / ".aiexclude"
        if not aiexclude.exists():
            aiexclude.write_text("*\n", encoding="utf-8")

        candidates = sorted(
            p
            for p in workspace.iterdir()
            if p.is_file() and not p.name.startswith(".")
        )
        if candidates:
            self.primary_file = candidates[0]
        else:
            self.primary_file = workspace / "response.md"
            self.primary_file.write_text("", encoding="utf-8")
        self.floor_workspace = workspace

    def _load_buffer(self) -> None:
        editor = self.query_one("#rl-editor", TextArea)
        if self.primary_file and self.primary_file.is_file():
            editor.load_text(
                self.primary_file.read_text(encoding="utf-8", errors="replace")
            )
        else:
            editor.load_text("")

    def _save_buffer(self) -> None:
        if self.primary_file is None:
            return
        text = self.query_one("#rl-editor", TextArea).text
        self.primary_file.write_text(text, encoding="utf-8")

    def _rebuild_concept_host(self) -> None:
        session = self.session
        host = self.query_one("#rl-concept-host", Vertical)
        for child in list(host.children):
            child.remove()
        host.styles.display = "none"
        if session is None or session.current_floor is None:
            return
        floor = session.current_floor
        if floor.concept_card_unlocked:
            host.mount(
                ConceptCardPanel(floor.stage, self.campaign.campaign_dir)
            )
            host.styles.display = "block"

    def action_toggle_concept(self) -> None:
        session = self.session
        if session is None or session.current_floor is None:
            return
        host = self.query_one("#rl-concept-host", Vertical)
        if session.current_floor.concept_card_unlocked:
            host.styles.display = "none" if host.styles.display == "block" else "block"
            return

        engine = RoguelikeEngine(self.app.db)
        ok, message = engine.unlock_concept_card(session)
        if not ok:
            self.app.notify(message, severity="warning")
            return
        self._rebuild_concept_host()
        self._refresh_hud()
        self.app.notify(message, severity="information")

    def action_open_hints(self) -> None:
        session = self.session
        if session is None or session.current_floor is None:
            return
        floor = session.current_floor
        if not floor.hints_allowed:
            self.app.notify(
                "Hints are disabled while the No-Hint modifier is active.",
                severity="warning",
            )
            return
        hint = getattr(floor.stage.spec.hints, "tier_1", "") or ""
        feedback = self.query_one("#rl-feedback", Static)
        feedback.update(
            f"[yellow]Hint Tier 1:[/yellow] {hint or '(no hint text authored)'}"
        )

    def action_leave_or_abandon(self) -> None:
        session = self.session
        if session is not None and session.active:
            engine = RoguelikeEngine(self.app.db)
            engine.finish_run(self.campaign, session)
            self.session = None
            self.app.sync_state()
            self.app.notify("Run abandoned.", severity="information")
        self.app.pop_screen()

    def action_submit_floor(self) -> None:
        session = self.session
        if session is None or session.current_floor is None:
            return
        self._save_buffer()
        text = self.query_one("#rl-editor", TextArea).text
        self.query_one("#rl-feedback", Static).update(
            "[dim]Evaluating floor...[/dim]"
        )
        self._run_evaluation(text)

    @work(exclusive=True, thread=True)
    def _run_evaluation(self, text: str) -> None:
        session = self.session
        if session is None or session.current_floor is None:
            return
        floor = session.current_floor
        try:
            evaluator = get_evaluator(floor.stage.spec, self.app.config)
            result = evaluator.evaluate(
                floor.stage.stage_dir,
                floor.stage.spec,
                workspace_dir=self.floor_workspace,
                submission_text=text,
            )
        except Exception as exc:
            self.app.call_from_thread(
                self._set_feedback, f"[red]Evaluation error: {exc}[/red]"
            )
            return

        if result.self_audit_required:
            self.app.call_from_thread(
                self._push_audit, result.rubric_text or "", result.feedback
            )
            return
        self.app.call_from_thread(self._finish_evaluation, result)

    def _push_audit(self, rubric_text: str, feedback: str) -> None:
        self.app.push_screen(
            SelfAuditModal(rubric_text, feedback),
            self._on_self_audit,
        )

    def _on_self_audit(self, passed: bool | None) -> None:
        if passed is None:
            self._set_feedback("[dim]Self-audit cancelled.[/dim]")
            return
        self._record_result(passed, 1.0 if passed else 0.0)
        self._set_feedback(
            "[green]Self-audit: pass recorded.[/green]"
            if passed
            else "[red]Self-audit: needs more work.[/red]"
        )

    def _finish_evaluation(self, result) -> None:
        color = "green" if result.passed else "red"
        parts = [
            f"[{color}]{'PASS' if result.passed else 'FAIL'} "
            f"(score {result.score:.2f})[/{color}]"
        ]
        if result.feedback:
            parts.append(result.feedback)
        self._set_feedback("\n\n".join(parts))
        self._record_result(result.passed, result.score)

    def _record_result(self, passed: bool, score: float) -> None:
        session = self.session
        if session is None or session.current_floor is None:
            return
        elapsed = time.monotonic() - self.floor_started_at
        engine = RoguelikeEngine(self.app.db)
        outcome = engine.record_floor_result(
            self.campaign, session, passed, score, elapsed_seconds=elapsed
        )
        self._refresh_hud()

        if outcome.run_ended:
            self._show_run_summary(outcome)
            self.app.sync_state()
            return

        if outcome.passed:
            self._set_feedback(
                self.query_one("#rl-feedback", Static).render().plain
                + f"\n\n[green]Floor cleared. +{outcome.floor_xp} XP "
                f"(total {outcome.total_xp}).[/green]"
            )
        else:
            flagged = ", ".join(outcome.flagged_concepts) or "none"
            self._set_feedback(
                self.query_one("#rl-feedback", Static).render().plain
                + f"\n\n[red]Floor failed. Lives left: {outcome.lives_remaining}. "
                f"Flagged concepts: {flagged}[/red]"
            )
        self._enter_floor()

    def _show_run_summary(self, outcome: FloorOutcome) -> None:
        session = self.session
        xp_awarded = outcome.total_xp
        floors_cleared = session.floors_cleared if session else 0
        flagged = ", ".join(outcome.flagged_concepts) or "none"
        self._set_feedback(
            "[bold cyan]Run over.[/bold cyan]\n"
            f"Floors cleared: {floors_cleared}\n"
            f"XP awarded: {xp_awarded}\n"
            f"Flagged weak concepts for next Daily Mission: {flagged}"
        )
        self.session = None

    def _set_feedback(self, text: str) -> None:
        self.query_one("#rl-feedback", Static).update(text)