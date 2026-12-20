"""Stage map screen: tracks with topologically ordered stages and unlock status."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, ListItem, ListView, Static

from core.engines.progression import ProgressionEngine
from core.schemas.campaign import LoadedCampaign, LoadedStage

STATUS_BADGES = {
    "completed": "[bold green]DONE[/bold green]",
    "unlocked": "[bold cyan]OPEN[/bold cyan]",
    "locked": "[dim]LOCK[/dim]",
}


class StageMapScreen(Screen):
    BINDINGS = [Binding("escape", "back", "Back", show=True)]

    def __init__(self, campaign: LoadedCampaign | None = None) -> None:
        super().__init__()
        self.campaign = campaign

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with VerticalScroll(id="stage-map-body"):
            yield Static("", id="stage-map-title")
            yield Static("", id="stage-map-empty", classes="panel")
            yield ListView(id="stage-list")
        yield Footer()

    def on_mount(self) -> None:
        if self.campaign is None:
            self.campaign = self.app.get_active_campaign()
        self.refresh_map()

    def refresh_map(self) -> None:
        title = self.query_one("#stage-map-title", Static)
        empty = self.query_one("#stage-map-empty", Static)
        list_view = self.query_one("#stage-list", ListView)
        list_view.clear()

        if self.campaign is None:
            title.update("[bold]Stage Map[/bold]")
            empty.update(
                "No active campaign. Pick one from the campaign list first."
            )
            empty.styles.display = "block"
            return
        empty.styles.display = "none"
        title.update(f"[bold]{self.campaign.spec.title}[/bold] [dim]stage map[/dim]")

        engine = ProgressionEngine(self.app.db)
        statuses = {s.stage_id: s for s in self.app.db.list_stage_statuses(self.campaign.spec.slug)}
        ordered = self.campaign.ordered_stages()

        track_names = {track.id: track.name for track in self.campaign.spec.tracks}
        current_track: str | None = None
        for stage in ordered:
            if stage.spec.track != current_track:
                current_track = stage.spec.track
                track_label = track_names.get(current_track, current_track)
                list_view.append(ListItem(Label(f"[bold underline]{track_label}[/bold underline]"), classes="track-header"))
            list_view.append(self._stage_item(stage, statuses.get(stage.id), engine))

    def _stage_item(self, stage: LoadedStage, status, engine: ProgressionEngine) -> ListItem:
        spec = stage.spec
        status_key = status.status if status is not None else "locked"
        badge = STATUS_BADGES.get(status_key, STATUS_BADGES["locked"])
        boss = " [bold red]BOSS[/bold red]" if spec.boss_gate.enabled else ""
        prereqs = ""
        if spec.prerequisites:
            prereqs = f" [dim]requires: {', '.join(spec.prerequisites)}[/dim]"
        label = (
            f"{badge} [bold]{spec.title}[/bold]{boss}\n"
            f"[dim]{spec.evaluator.type} | {spec.xp_reward} XP | "
            f"confidence: {spec.confidence}[/dim]{prereqs}"
        )
        return ListItem(Label(label), name=spec.id)

    @on(ListView.Selected, "#stage-list")
    def open_selected(self, event: ListView.Selected) -> None:
        stage_id = event.item.name
        if not isinstance(stage_id, str) or self.campaign is None:
            return
        stage = self.campaign.stages.get(stage_id)
        if stage is None:
            return
        engine = ProgressionEngine(self.app.db)
        if engine.is_stage_unlocked(self.campaign, stage_id):
            self.app.open_stage(self.campaign, stage_id)
            return
        missing = [
            prereq
            for prereq in stage.spec.prerequisites
            if not engine.is_stage_unlocked(self.campaign, prereq)
        ]
        if missing:
            self.app.notify(
                f"Stage '{stage.spec.title}' is locked. Complete first: {', '.join(missing)}.",
                severity="warning",
            )
        else:
            self.app.notify(f"Stage '{stage.spec.title}' is locked.", severity="warning")

    def action_back(self) -> None:
        self.app.pop_screen()