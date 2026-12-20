"""UI-agnostic runtime facade for level-up."""

from __future__ import annotations

from pathlib import Path

from core.config import (
    AppConfig,
    ProjectPaths,
    ensure_state_dirs,
    get_paths,
    load_config,
    save_config,
)
from core.db.models import MasteryDB
from core.db.state_sync import sync_learner_state
from core.engines.daily import DailyMissionEngine
from core.engines.progression import ProgressionEngine
from core.engines.roguelike import RoguelikeEngine
from core.engines.streak import StreakEngine
from core.schemas.campaign import LoadedCampaign, discover_campaigns
from core.tui.theme_loader import validate_theme_file


class LevelUpRuntime:
    def __init__(
        self,
        paths: ProjectPaths | None = None,
        config: AppConfig | None = None,
    ) -> None:
        self.paths = paths or get_paths()
        ensure_state_dirs(self.paths)
        self.config = config or load_config(self.paths)

        self.db = MasteryDB(self.paths.db_path)
        self.db.initialize()

        self.progression = ProgressionEngine(self.db)
        self.streak = StreakEngine(self.db)
        self.daily = DailyMissionEngine(self.db)
        self.roguelike = RoguelikeEngine(self.db)

        self.campaigns: dict[str, LoadedCampaign] = {
            c.spec.slug: c for c in discover_campaigns(self.paths.campaigns_dir)
        }

        self._ensure_active_campaign()

    def _ensure_active_campaign(self) -> None:
        profile = self.db.get_global_profile()
        active = profile.active_campaign_slug

        if active not in self.campaigns:
            if not self.campaigns:
                return
            main_campaigns = [
                slug for slug, c in self.campaigns.items()
                if c.spec.quest_type == "main"
            ]
            if main_campaigns:
                active = main_campaigns[0]
            else:
                active = next(iter(self.campaigns))
            self.db.update_global_profile(active_campaign_slug=active)

        if active is not None and active in self.campaigns:
            self.progression.sync_campaign_unlocks(self.campaigns[active])

    def reload_campaigns(self) -> dict[str, LoadedCampaign]:
        self.campaigns = {
            c.spec.slug: c for c in discover_campaigns(self.paths.campaigns_dir)
        }
        self._ensure_active_campaign()
        return self.campaigns

    def get_active_campaign(self) -> LoadedCampaign | None:
        slug = self.db.get_global_profile().active_campaign_slug
        if slug is None:
            return None
        return self.campaigns.get(slug)

    def set_active_campaign(self, slug: str) -> LoadedCampaign | None:
        self.db.update_global_profile(active_campaign_slug=slug)
        campaign = self.campaigns.get(slug)
        if campaign is not None:
            self.progression.sync_campaign_unlocks(campaign)
        self.sync_state()
        return campaign

    def grouped_campaigns(self) -> dict[str, list[LoadedCampaign]]:
        result: dict[str, list[LoadedCampaign]] = {"main": [], "side": [], "demo": []}
        for campaign in self.campaigns.values():
            qt = campaign.spec.quest_type
            result[qt].append(campaign)
        return result

    def sync_state(self) -> Path:
        return sync_learner_state(self.db, self.paths.learner_state_path)

    def save_config(self) -> Path:
        return save_config(self.config, self.paths)

    def set_theme(self, theme_name: str) -> tuple[bool, str]:
        if theme_name != "default":
            theme_path = self.paths.ui_theme_dir / f"{theme_name}.tcss"
            valid, error = validate_theme_file(theme_path)
            if not valid:
                return (False, error or "Unknown validation error")
        self.config.ui_theme = theme_name
        self.save_config()
        return (True, "")

    def set_ui_pack(self, pack_name: str) -> tuple[bool, str]:
        if pack_name != "default":
            from core.tui.ui_loader import validate_ui_pack

            pack_dir = self.paths.ui_pack_dir / pack_name
            valid, error = validate_ui_pack(pack_dir)
            if not valid:
                return (False, error or "Unknown validation error")
        self.config.ui_pack = pack_name
        self.save_config()
        return (True, "")

    def set_llm_config(
        self,
        base_url: str | None,
        model: str | None = None,
        api_key: str | None = None,
    ) -> Path:
        if base_url is not None:
            self.config.llm.base_url = base_url
        if model is not None:
            self.config.llm.model = model
        if api_key is not None:
            self.config.llm.api_key = api_key
        return self.save_config()

    def set_editor(self, editor: str | None) -> Path:
        self.config.editor = editor
        return self.save_config()