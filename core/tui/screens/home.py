"""Home screen: stats strip, action menu grid, and high-risk disclaimer banner."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.containers import Grid, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, ProgressBar, Static

from core.engines.progression import xp_in_current_level
from core.schemas.campaign import LoadedCampaign


class HomeScreen(Screen):
    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with VerticalScroll(id="home-body"):
            yield Static("", id="risk-banner", classes="status-high-risk")
            with Vertical(id="stats-strip", classes="panel"):
                yield Static("", id="stat-streak")
                yield Static("", id="stat-shields")
                yield Static("", id="stat-campaign")
                yield ProgressBar(total=100, show_eta=False, id="stat-xp-bar")
                yield Static("", id="stat-xp-label")
                yield Static("", id="stat-llm")
            with Grid(id="menu-grid"):
                yield Button("Campaigns", id="btn-campaigns")
                yield Button("Continue Active Quest", id="btn-continue")
                yield Button("Daily Mission", id="btn-daily")
                yield Button("Roguelike Mode", id="btn-roguelike")
                yield Button("Q&A Tutor", id="btn-qa")
                yield Button("Settings", id="btn-settings")
            yield Button("Stage Map", id="btn-stages")
            yield Static("", id="empty-state", classes="panel")
        yield Footer()

    def on_mount(self) -> None:
        self.refresh_stats()

    def on_screen_resume(self) -> None:
        self.refresh_stats()

    def refresh_stats(self) -> None:
        app = self.app
        profile = app.db.get_global_profile()

        self.query_one("#stat-streak", Static).update(
            f"[bold]Streak:[/bold] {profile.streak_days} days"
        )
        self.query_one("#stat-shields", Static).update(
            f"[bold]Shields:[/bold] {profile.streak_shields}/3"
        )

        campaign = app.get_active_campaign()
        campaign_label = self.query_one("#stat-campaign", Static)
        xp_bar = self.query_one("#stat-xp-bar", ProgressBar)
        xp_label = self.query_one("#stat-xp-label", Static)
        empty_state = self.query_one("#empty-state", Static)

        if campaign is None:
            campaign_label.update("[bold]Active Quest:[/bold] none")
            xp_bar.update(total=100, progress=0)
            xp_label.update("")
            empty_state.update(
                "No campaigns installed. Add campaign packs under "
                f"`{app.paths.campaigns_dir}`."
            )
            empty_state.styles.display = "block"
        else:
            progress = app.db.get_campaign_progress(campaign.spec.slug)
            xp = progress.xp if progress else 0
            level = progress.level if progress else 1
            in_level, level_size = xp_in_current_level(xp)
            campaign_label.update(
                f"[bold]Active Quest:[/bold] {campaign.spec.title} "
                f"(Level {level})"
            )
            xp_bar.update(total=level_size, progress=in_level)
            xp_label.update(f"{in_level}/{level_size} XP ({xp} total)")
            empty_state.styles.display = "none"

        self._render_risk_banner(campaign)
        self._render_llm_badge()

    def _render_risk_banner(self, campaign: LoadedCampaign | None) -> None:
        banner = self.query_one("#risk-banner", Static)
        if campaign is not None and campaign.spec.risk_level == "high_risk":
            text = campaign.spec.disclaimer or (
                "This campaign covers a high-risk domain. Verify anything "
                "actionable against primary sources."
            )
            banner.update(f"[bold]High-risk campaign:[/bold] {text}")
            banner.styles.display = "block"
        else:
            banner.styles.display = "none"

    def _render_llm_badge(self) -> None:
        from core.config import is_llm_configured

        badge = self.query_one("#stat-llm", Static)
        if is_llm_configured(self.app.config):
            badge.update("[green]LLM Ready[/green]")
        else:
            badge.update("[dim]Self-Audit Offline[/dim]")

    @on(Button.Pressed, "#btn-continue")
    def continue_leveling(self) -> None:
        campaign = self.app.get_active_campaign()
        if campaign is None:
            self.app.notify("No active campaign. Pick one first.", severity="warning")
            self.app.open_campaigns()
            return
        from core.engines.progression import ProgressionEngine

        engine = ProgressionEngine(self.app.db)
        for stage in campaign.ordered_stages():
            if engine.is_stage_unlocked(campaign, stage.id):
                status = self.app.db.get_stage_status(campaign.spec.slug, stage.id)
                if status is not None and status.status == "unlocked":
                    self.app.open_stage(campaign, stage.id)
                    return
        self.app.open_stage_map()

    @on(Button.Pressed, "#btn-stages")
    def open_stages(self) -> None:
        self.app.open_stage_map()

    @on(Button.Pressed, "#btn-daily")
    def open_daily(self) -> None:
        self.app.open_daily_mission()

    @on(Button.Pressed, "#btn-qa")
    def open_qa(self) -> None:
        self.app.open_qa()

    @on(Button.Pressed, "#btn-campaigns")
    def open_campaigns(self) -> None:
        self.app.open_campaigns()

    @on(Button.Pressed, "#btn-roguelike")
    def open_roguelike(self) -> None:
        self.app.open_roguelike()

    @on(Button.Pressed, "#btn-settings")
    def open_settings(self) -> None:
        self.app.open_settings()