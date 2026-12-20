"""Daily mission planning and completion."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from core.db.models import ConceptMastery, DailyMission, MasteryDB
from core.engines.streak import StreakEngine, StreakUpdate
from core.engines.progression import level_for_xp
from core.schemas.campaign import LoadedCampaign


@dataclass
class DailyMissionPlan:
    mission: DailyMission
    recommended_stage_id: str | None
    weak_concepts: list[ConceptMastery]


class DailyMissionEngine:
    def __init__(self, db: MasteryDB):
        self.db = db

    def get_or_create_today(
        self,
        campaign: LoadedCampaign,
        today: date | None = None,
        mastery_threshold: float = 0.7,
        max_concepts: int = 3,
    ) -> DailyMissionPlan:
        if today is None:
            today = date.today()
        slug = campaign.spec.slug
        date_str = today.isoformat()

        mission = self.db.get_daily_mission(date_str, slug)
        if mission is not None:
            return self._build_plan(campaign, mission)

        weak = self.db.get_weakest_concepts(
            campaign_slug=slug, limit=max_concepts, max_score=mastery_threshold
        )
        if not weak:
            fallback_stage = self._first_unlocked_stage(campaign)
            if fallback_stage is None:
                ordered = campaign.ordered_stages()
                fallback_stage = ordered[0] if ordered else None
            if fallback_stage is not None:
                weak = [
                    ConceptMastery(campaign_slug=slug, concept_id=cid)
                    for cid in fallback_stage.spec.concepts
                ]

        target_ids = [m.concept_id for m in weak]
        mission = self.db.upsert_daily_mission(
            date_str, slug, target_ids, status="pending", xp_awarded=0
        )
        return self._build_plan(campaign, mission)

    def complete_today(
        self,
        campaign: LoadedCampaign,
        xp_reward: int = 75,
        today: date | None = None,
    ) -> tuple[DailyMission, StreakUpdate]:
        if today is None:
            today = date.today()
        slug = campaign.spec.slug
        plan = self.get_or_create_today(campaign, today=today)
        mission = plan.mission

        streak_update = StreakEngine(self.db).record_activity(today=today)

        if mission.status != "completed":
            mission = self.db.upsert_daily_mission(
                mission.date,
                slug,
                mission.target_concepts,
                status="completed",
                xp_awarded=mission.xp_awarded + xp_reward,
            )
            progress = self.db.get_campaign_progress(slug)
            total_xp = (progress.xp if progress else 0) + xp_reward
            self.db.upsert_campaign_progress(
                slug, xp=total_xp, level=level_for_xp(total_xp)
            )
        return mission, streak_update

    def _build_plan(
        self, campaign: LoadedCampaign, mission: DailyMission
    ) -> DailyMissionPlan:
        slug = campaign.spec.slug
        weak = [
            m
            for m in self.db.list_concept_mastery(slug)
            if m.concept_id in mission.target_concepts
        ]
        return DailyMissionPlan(
            mission=mission,
            recommended_stage_id=self._recommend_stage(campaign, mission.target_concepts),
            weak_concepts=weak,
        )

    def _first_unlocked_stage(self, campaign: LoadedCampaign):
        for stage in campaign.ordered_stages():
            status = self.db.get_stage_status(campaign.spec.slug, stage.id)
            if status is not None and status.status in ("unlocked", "completed"):
                return stage
        return None

    def _recommend_stage(
        self, campaign: LoadedCampaign, target_concepts: list[str]
    ) -> str | None:
        targets = set(target_concepts)
        best_id: str | None = None
        best_overlap = 0
        for stage in campaign.ordered_stages():
            status = self.db.get_stage_status(campaign.spec.slug, stage.id)
            if status is None or status.status not in ("unlocked", "completed"):
                continue
            overlap = len(targets & set(stage.spec.concepts))
            if overlap > best_overlap:
                best_overlap = overlap
                best_id = stage.id
        if best_id is not None:
            return best_id
        first = self._first_unlocked_stage(campaign)
        return first.id if first is not None else None