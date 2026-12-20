"""Campaign picker screen."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, ListItem, ListView, Static

from core.engines.progression import ProgressionEngine
from core.schemas.campaign import LoadedCampaign


class CampaignsScreen(Screen):
    BINDINGS = [Binding("escape", "back", "Back", show=True)]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with VerticalScroll(id="campaigns-body"):
            yield Static("[bold]Campaigns[/bold]", id="campaigns-title")
            yield ListView(id="campaign-list")
            yield Static("", id="campaigns-empty", classes="panel")
        yield Footer()

    def on_mount(self) -> None:
        self.refresh_list()

    def refresh_list(self) -> None:
        found = list(self.app.campaigns.values())
        active_slug = self.app.db.get_global_profile().active_campaign_slug
        list_view = self.query_one("#campaign-list", ListView)
        empty = self.query_one("#campaigns-empty", Static)

        list_view.clear()
        if not found:
            empty.update(
                "No campaigns found in "
                f"`{self.app.paths.campaigns_dir}`. See "
                f"`{self.app.paths.rules_dir / 'ONBOARDING.md'}`."
            )
            empty.styles.display = "block"
            return
        empty.styles.display = "none"

        for campaign in found:
            slug = campaign.spec.slug
            progress = self.app.db.get_campaign_progress(slug)
            xp = progress.xp if progress else 0
            level = progress.level if progress else 1
            active_tag = " [bold green]ACTIVE[/bold green]" if slug == active_slug else ""
            label = (
                f"[bold]{campaign.spec.title}[/bold]{active_tag}\n"
                f"[dim]{campaign.spec.domain} | {campaign.spec.grounding_tier} | "
                f"{len(campaign.stages)} stages | Level {level}, {xp} XP[/dim]"
            )
            item = ListItem(Label(label), name=slug)
            list_view.append(item)

    @on(ListView.Selected, "#campaign-list")
    def activate_selected(self, event: ListView.Selected) -> None:
        slug = event.item.name
        if not isinstance(slug, str):
            return
        campaign = self.app.campaigns.get(slug)
        if campaign is None:
            return
        self.app.set_active_campaign(slug)
        self.app.sync_state()
        ProgressionEngine(self.app.db).sync_campaign_unlocks(campaign)
        self.app.notify(f"Activated campaign '{campaign.spec.title}'.", severity="information")
        self.app.open_stage_map()

    def action_back(self) -> None:
        self.app.pop_screen()