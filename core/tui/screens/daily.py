"""Daily mission screen: weak-concept targets, status, and micro-drill completion."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static

from core.engines.daily import DailyMissionEngine, DailyMissionPlan


class DailyMissionScreen(Screen):
    BINDINGS = [Binding("escape", "app.pop_screen", "Back")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with VerticalScroll(id="daily-body"):
            yield Static("", id="daily-title")
            yield Static("", id="daily-empty", classes="panel")
            yield Static("", id="daily-status")
            yield Static("", id="daily-concepts")
            yield Static("", id="daily-stage")
            with Vertical(id="daily-actions"):
                yield Button("Launch Recommended Stage", id="btn-launch-daily")
                yield Button("Mark Micro-Drill Complete (+75 XP)", id="btn-complete-daily")
        yield Footer()

    def on_mount(self) -> None:
        self.refresh_mission()

    def refresh_mission(self) -> None:
        title = self.query_one("#daily-title", Static)
        empty = self.query_one("#daily-empty", Static)
        status = self.query_one("#daily-status", Static)
        concepts = self.query_one("#daily-concepts", Static)
        stage = self.query_one("#daily-stage", Static)
        launch_btn = self.query_one("#btn-launch-daily", Button)
        complete_btn = self.query_one("#btn-complete-daily", Button)

        campaign = self.app.get_active_campaign()
        if campaign is None:
            title.update("[bold]Daily Mission[/bold]")
            empty.update(
                "No active campaign. Pick one from the campaign list first, "
                "then come back for today's mission."
            )
            empty.styles.display = "block"
            status.update("")
            concepts.update("")
            stage.update("")
            launch_btn.disabled = True
            complete_btn.disabled = True
            return

        empty.styles.display = "none"
        launch_btn.disabled = False
        complete_btn.disabled = False
        title.update(f"[bold]Daily Mission[/bold] [dim]{campaign.spec.title}[/dim]")

        plan = DailyMissionEngine(self.app.db).get_or_create_today(campaign)
        self._render_plan(plan, status, concepts, stage)

    def _render_plan(
        self,
        plan: DailyMissionPlan,
        status: Static,
        concepts: Static,
        stage: Static,
    ) -> None:
        mission = plan.mission
        if mission.status == "completed":
            status.update(
                f"[bold green]DONE[/bold green] "
                f"Mission complete for {mission.date} (+{mission.xp_awarded} XP awarded)"
            )
            self.query_one("#btn-complete-daily", Button).disabled = True
        else:
            status.update(
                f"[bold yellow]PENDING[/bold yellow] "
                f"Mission for {mission.date} is still pending"
            )

        if plan.weak_concepts:
            lines = ["[bold]Target weak concepts:[/bold]"]
            for mastery in plan.weak_concepts:
                lines.append(
                    f"  [bold red]WEAK[/bold red] "
                    f"{mastery.concept_id} (mastery {mastery.mastery_score:.2f})"
                )
            concepts.update("\n".join(lines))
        else:
            concepts.update("[dim]No weak concepts tracked yet.[/dim]")

        if plan.recommended_stage_id is None:
            stage.update("[dim]No recommended stage available.[/dim]")
        else:
            loaded = None
            campaign = self.app.get_active_campaign()
            if campaign is not None:
                loaded = campaign.stages.get(plan.recommended_stage_id)
            if loaded is not None:
                stage.update(
                    f"[bold]Recommended stage:[/bold] {loaded.spec.title} "
                    f"[dim]({loaded.spec.id})[/dim]"
                )
            else:
                stage.update(
                    f"[bold]Recommended stage:[/bold] {plan.recommended_stage_id}"
                )

    @on(Button.Pressed, "#btn-launch-daily")
    def launch_recommended(self) -> None:
        campaign = self.app.get_active_campaign()
        if campaign is None:
            self.app.notify("No active campaign.", severity="warning")
            return
        plan = DailyMissionEngine(self.app.db).get_or_create_today(campaign)
        if plan.recommended_stage_id is None:
            self.app.notify("No recommended stage for today's mission.", severity="warning")
            return
        self.app.open_stage(campaign, plan.recommended_stage_id)

    @on(Button.Pressed, "#btn-complete-daily")
    def complete_mission(self) -> None:
        campaign = self.app.get_active_campaign()
        if campaign is None:
            self.app.notify("No active campaign.", severity="warning")
            return
        engine = DailyMissionEngine(self.app.db)
        mission, streak_update = engine.complete_today(campaign)
        self.app.sync_state()
        self.refresh_mission()

        message = f"Micro-drill complete: +75 XP. Streak: {streak_update.streak_days} days."
        if streak_update.shield_earned:
            message += " Shield earned!"
        if streak_update.shields_consumed:
            message += (
                f" {streak_update.shields_consumed} shield(s) used to cover missed days."
            )
        if streak_update.streak_reset:
            message += " Streak reset to day 1."
        self.app.notify(message, severity="information")