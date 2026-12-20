"""Top-level Textual application for level-up."""

from __future__ import annotations

from typing import TYPE_CHECKING

from core.config import AppConfig, ProjectPaths, ensure_state_dirs, get_paths, load_config, save_config
from core.db.models import MasteryDB
from core.db.state_sync import sync_learner_state
from core.engines.progression import ProgressionEngine
from core.schemas.campaign import LoadedCampaign, discover_campaigns
from core.tui.screens.campaigns import CampaignsScreen
from core.tui.screens.daily import DailyMissionScreen
from core.tui.screens.home import HomeScreen
from core.tui.screens.qa import QAScreen
from core.tui.screens.roguelike import RoguelikeScreen
from core.tui.screens.settings import SettingsScreen
from core.tui.screens.stage_map import StageMapScreen
from core.tui.screens.workspace import WorkspaceScreen
from core.tui.theme_loader import DEFAULT_CSS, load_theme_css
from textual.app import App
from textual.screen import Screen

if TYPE_CHECKING:
    from core.runtime import LevelUpRuntime


class LevelUpApp(App):
    TITLE = "level-up"
    CSS = DEFAULT_CSS
    PACK_CSS: str = ""
    BINDINGS = [("q", "quit", "Quit")]

    def __init__(
        self,
        paths: ProjectPaths | None = None,
        config: AppConfig | None = None,
        runtime: "LevelUpRuntime | None" = None,
    ) -> None:
        self.paths = paths or get_paths()
        ensure_state_dirs(self.paths)
        self.config = config or load_config(self.paths)
        self.runtime = runtime
        self.db = MasteryDB(self.paths.db_path)
        self.db.initialize()
        self.campaigns: dict[str, LoadedCampaign] = {
            c.spec.slug: c for c in discover_campaigns(self.paths.campaigns_dir)
        }
        css, self.theme_warning = load_theme_css(self.paths.ui_theme_dir, self.config.ui_theme)
        final_css = css + ("\n" + self.PACK_CSS if self.PACK_CSS else "")
        self.CSS = final_css
        super().__init__()

        profile = self.db.get_global_profile()
        active = profile.active_campaign_slug
        if active not in self.campaigns:
            active = next(iter(self.campaigns), None)
            if active is not None:
                self.db.update_global_profile(active_campaign_slug=active)
        if active is not None:
            ProgressionEngine(self.db).sync_campaign_unlocks(self.campaigns[active])

    def get_active_campaign(self) -> LoadedCampaign | None:
        slug = self.db.get_global_profile().active_campaign_slug
        if slug is None:
            return None
        return self.campaigns.get(slug)

    def set_active_campaign(self, slug: str) -> None:
        self.db.update_global_profile(active_campaign_slug=slug)
        campaign = self.campaigns.get(slug)
        if campaign is not None:
            ProgressionEngine(self.db).sync_campaign_unlocks(campaign)
        self.sync_state()

    def open_stage(self, campaign: LoadedCampaign, stage_id: str) -> None:
        self.push_screen(WorkspaceScreen(campaign, stage_id))

    def open_stage_map(self) -> None:
        self.push_screen(StageMapScreen())

    def open_daily_mission(self) -> None:
        self.push_screen(DailyMissionScreen())

    def open_qa(self, stage_id: str | None = None) -> None:
        self.push_screen(QAScreen(stage_id=stage_id))

    def open_campaigns(self) -> None:
        self.push_screen(CampaignsScreen())

    def open_roguelike(self) -> None:
        self.push_screen(RoguelikeScreen())

    def open_settings(self) -> None:
        self.push_screen(SettingsScreen())

    def apply_theme(self, theme_name: str) -> None:
        css, warning = load_theme_css(self.paths.ui_theme_dir, theme_name)
        self.config.ui_theme = theme_name
        save_config(self.config, self.paths)
        final_css = css + ("\n" + self.PACK_CSS if self.PACK_CSS else "")
        self.stylesheet.source.clear()
        self.stylesheet.add_source(final_css, read_from=f"theme:{theme_name}")
        self.stylesheet.parse()
        self.refresh_css()
        if warning:
            self.notify(warning, severity="warning")
        else:
            self.notify(f"Theme set to '{theme_name}'.", severity="information")

    def sync_state(self) -> None:
        sync_learner_state(self.db, self.paths.learner_state_path)

    def make_home_screen(self) -> Screen:
        return HomeScreen()

    def on_mount(self) -> None:
        self.push_screen(self.make_home_screen())
        if self.theme_warning:
            self.notify(self.theme_warning, severity="warning")