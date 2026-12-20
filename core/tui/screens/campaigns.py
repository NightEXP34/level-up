"""Campaigns hub screen: categorized quest listing with activation."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Static

from core.engines.progression import ProgressionEngine
from core.schemas.campaign import LoadedCampaign

SECTION_LABELS = {
    "main": "MAIN QUEST (Anchor)",
    "side": "SIDE QUESTS",
    "demo": "DEMO / SANDBOX",
}


class CampaignsScreen(Screen):
    BINDINGS = [Binding("escape", "app.pop_screen", "Back")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with VerticalScroll(id="campaigns-body"):
            yield Static("[bold]Campaigns Hub[/bold]", id="campaigns-title")
            yield Static("", id="campaigns-empty", classes="panel")
            with Vertical(id="campaigns-list"):
                pass
        yield Footer()

    def on_mount(self) -> None:
        self.refresh_list()

    def refresh_list(self) -> None:
        app = self.app
        active_slug = app.db.get_global_profile().active_campaign_slug
        empty = self.query_one("#campaigns-empty", Static)
        container = self.query_one("#campaigns-list", Vertical)
        container.remove_children()

        grouped = self._get_grouped()
        if not any(grouped.values()):
            empty.update(
                "No campaigns found in "
                f"`{app.paths.campaigns_dir}`."
            )
            empty.styles.display = "block"
            return
        empty.styles.display = "none"

        for quest_type in ("main", "side", "demo"):
            campaigns = grouped.get(quest_type, [])
            if not campaigns:
                continue
            container.mount(
                Static(SECTION_LABELS[quest_type], classes="quest-section-header")
            )
            for campaign in campaigns:
                container.mount(self._build_entry(campaign, active_slug))

    def _get_grouped(self) -> dict[str, list[LoadedCampaign]]:
        app = self.app
        if hasattr(app, "runtime") and app.runtime is not None:
            return app.runtime.grouped_campaigns()
        result: dict[str, list[LoadedCampaign]] = {"main": [], "side": [], "demo": []}
        for campaign in app.campaigns.values():
            qt = campaign.spec.quest_type
            result[qt].append(campaign)
        return result

    def _build_entry(self, campaign: LoadedCampaign, active_slug: str | None) -> Vertical:
        app = self.app
        slug = campaign.spec.slug
        progress = app.db.get_campaign_progress(slug)
        xp = progress.xp if progress else 0
        level = progress.level if progress else 1
        statuses = app.db.list_stage_statuses(slug)
        total = len(campaign.stages)
        done = sum(1 for s in statuses if s.status == "completed")

        active_badge = " [bold green][ACTIVE][/bold green]" if slug == active_slug else ""
        lang_tag = f"[dim][{campaign.spec.language}][/dim]"

        info = Static(
            f"[bold]{campaign.spec.title}[/bold]{active_badge} {lang_tag}\n"
            f"[dim]{done}/{total} stages | Level {level} | {xp} XP[/dim]"
        )
        btn = Button("Open", id=f"btn-campaign-{slug}")
        return Vertical(info, btn, classes="campaign-entry")

    @on(Button.Pressed)
    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if not btn_id.startswith("btn-campaign-"):
            return
        slug = btn_id.removeprefix("btn-campaign-")
        campaign = self.app.campaigns.get(slug)
        if campaign is None:
            return
        self.app.set_active_campaign(slug)
        self.app.sync_state()
        ProgressionEngine(self.app.db).sync_campaign_unlocks(campaign)
        self.app.notify(f"Activated '{campaign.spec.title}'.", severity="information")
        self.app.open_stage_map()