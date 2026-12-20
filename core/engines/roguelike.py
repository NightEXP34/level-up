"""Roguelike mode: randomized floor runs with modifiers, lives, and XP payout."""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Sequence

from core.db.models import MasteryDB, RoguelikeRun
from core.engines.daily import DailyMissionEngine
from core.engines.progression import ProgressionEngine, level_for_xp
from core.engines.streak import StreakEngine
from core.schemas.campaign import LoadedCampaign, LoadedStage

ROGUELIKE_MODIFIERS = ("no_hint", "bug_hunt", "time_attack")
DEFAULT_LIVES = 3
TIME_ATTACK_FLOOR_SECONDS = 120
MODIFIER_XP_BONUS = 0.25
FLOOR_BASE_XP = 60

CONCEPT_CARD_XP_PENALTY = 15
EMA_ALPHA = 0.35

BUG_HUNT_PROMPT = (
    "Bug Hunt: this stage ships with broken behavior. Diagnose the defect, "
    "explain the root cause, and fix the code until the tests pass. "
    "Chapter hints are disabled for this floor."
)


@dataclass
class RoguelikeFloor:
    floor_number: int
    stage: LoadedStage
    prompt_override: str | None = None
    time_limit_seconds: int | None = None
    hints_allowed: bool = True
    concept_card_locked: bool = True
    concept_card_unlocked: bool = False


@dataclass
class RoguelikeSession:
    run_id: str
    campaign_slug: str
    modifiers: list[str]
    lives: int
    max_lives: int
    floor_number: int
    floors_cleared: int
    xp_earned: int
    failed_concepts: list[str]
    active: bool
    current_floor: RoguelikeFloor | None


@dataclass
class FloorOutcome:
    passed: bool
    timed_out: bool
    lives_remaining: int
    floor_xp: int
    total_xp: int
    run_ended: bool
    flagged_concepts: list[str]
    next_floor: RoguelikeFloor | None


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _floor_xp(floor_number: int, modifiers: Sequence[str]) -> int:
    return round((FLOOR_BASE_XP + floor_number * 15) * (1.0 + MODIFIER_XP_BONUS * len(modifiers)))


class RoguelikeEngine:
    def __init__(self, db: MasteryDB):
        self.db = db

    def is_available(self) -> bool:
        return True

    def status_message(self) -> str:
        return (
            "Roguelike Mode is live: randomized floor runs with lives, "
            "modifiers (no_hint, bug_hunt, time_attack), and bonus XP."
        )

    def list_runs(self, campaign_slug: str | None = None) -> list[RoguelikeRun]:
        return self.db.list_roguelike_runs(campaign_slug)

    def eligible_stages(self, campaign: LoadedCampaign) -> list[LoadedStage]:
        statuses = ProgressionEngine(self.db).sync_campaign_unlocks(campaign)
        return [
            stage
            for stage in campaign.ordered_stages()
            if statuses.get(stage.id) is not None
            and statuses[stage.id].status in ("unlocked", "completed")
        ]

    def start_run(
        self,
        campaign: LoadedCampaign,
        modifiers: Sequence[str] = (),
        max_lives: int = DEFAULT_LIVES,
        rng: random.Random | None = None,
    ) -> RoguelikeSession:
        unknown = [m for m in modifiers if m not in ROGUELIKE_MODIFIERS]
        if unknown:
            raise ValueError(f"Unknown Roguelike modifier(s): {', '.join(unknown)}")

        eligible = self.eligible_stages(campaign)
        if not eligible:
            raise ValueError("No unlocked stages available for Roguelike run.")

        rng = rng or random.Random()
        modifiers = list(modifiers)
        run_id = uuid.uuid4().hex[:12]

        self.db.record_roguelike_run(
            run_id=run_id,
            campaign_slug=campaign.spec.slug,
            modifiers=modifiers,
            floors_cleared=0,
            failed_concepts=[],
            started_at=_utcnow(),
            ended_at=None,
        )

        first_stage = self._pick_stage(campaign, eligible, exclude_id=None, rng=rng)
        floor = self._build_floor(
            floor_number=1,
            stage=first_stage,
            modifiers=modifiers,
            campaign=campaign,
            rng=rng,
        )

        return RoguelikeSession(
            run_id=run_id,
            campaign_slug=campaign.spec.slug,
            modifiers=modifiers,
            lives=max_lives,
            max_lives=max_lives,
            floor_number=1,
            floors_cleared=0,
            xp_earned=0,
            failed_concepts=[],
            active=True,
            current_floor=floor,
        )

    def unlock_concept_card(self, session: RoguelikeSession) -> tuple[bool, str]:
        if "no_hint" in session.modifiers:
            return (
                False,
                "Concept Card cannot be unlocked while No-Hint modifier is active.",
            )
        if session.current_floor is None:
            return (False, "No active floor to unlock a Concept Card for.")
        if session.current_floor.concept_card_unlocked:
            return (False, "Concept Card is already unlocked for this floor.")

        session.current_floor.concept_card_unlocked = True
        session.xp_earned = max(0, session.xp_earned - CONCEPT_CARD_XP_PENALTY)
        return (True, "Concept Card unlocked for this floor (-15 XP penalty).")

    def record_floor_result(
        self,
        campaign: LoadedCampaign,
        session: RoguelikeSession,
        passed: bool,
        score: float = 1.0,
        elapsed_seconds: float | None = None,
        rng: random.Random | None = None,
    ) -> FloorOutcome:
        if session.current_floor is None:
            raise ValueError("Session has no active floor.")
        floor = session.current_floor
        rng = rng or random.Random()
        slug = campaign.spec.slug

        timed_out = (
            elapsed_seconds is not None
            and floor.time_limit_seconds is not None
            and elapsed_seconds > floor.time_limit_seconds
        )
        if timed_out:
            passed = False

        if passed:
            session.floors_cleared += 1
            floor_xp = _floor_xp(floor.floor_number, session.modifiers)
            session.xp_earned += floor_xp
            self._update_mastery_on_pass(campaign, floor)
            session.floor_number += 1
            eligible = self.eligible_stages(campaign)
            next_stage = self._pick_stage(
                campaign, eligible, exclude_id=floor.stage.id, rng=rng
            )
            next_floor = self._build_floor(
                floor_number=session.floor_number,
                stage=next_stage,
                modifiers=session.modifiers,
                campaign=campaign,
                rng=rng,
            )
            session.current_floor = next_floor
            self._persist_run(session)
            return FloorOutcome(
                passed=True,
                timed_out=False,
                lives_remaining=session.lives,
                floor_xp=floor_xp,
                total_xp=session.xp_earned,
                run_ended=False,
                flagged_concepts=[],
                next_floor=next_floor,
            )

        session.lives = max(0, session.lives - 1)
        flagged = self._flag_failed_concepts(campaign, session, floor)

        if session.lives == 0:
            self.finish_run(campaign, session)
            return FloorOutcome(
                passed=False,
                timed_out=timed_out,
                lives_remaining=0,
                floor_xp=0,
                total_xp=session.xp_earned,
                run_ended=True,
                flagged_concepts=flagged,
                next_floor=None,
            )

        eligible = self.eligible_stages(campaign)
        next_stage = self._pick_stage(
            campaign, eligible, exclude_id=floor.stage.id, rng=rng
        )
        next_floor = self._build_floor(
            floor_number=session.floor_number,
            stage=next_stage,
            modifiers=session.modifiers,
            campaign=campaign,
            rng=rng,
        )
        session.current_floor = next_floor
        self._persist_run(session)
        return FloorOutcome(
            passed=False,
            timed_out=timed_out,
            lives_remaining=session.lives,
            floor_xp=0,
            total_xp=session.xp_earned,
            run_ended=False,
            flagged_concepts=flagged,
            next_floor=next_floor,
        )

    def finish_run(
        self,
        campaign: LoadedCampaign,
        session: RoguelikeSession,
        today: date | None = None,
    ) -> RoguelikeRun:
        slug = campaign.spec.slug
        session.active = False
        session.current_floor = None

        run = self.db.record_roguelike_run(
            run_id=session.run_id,
            campaign_slug=slug,
            modifiers=session.modifiers,
            floors_cleared=session.floors_cleared,
            failed_concepts=session.failed_concepts,
            ended_at=_utcnow(),
        )

        if session.xp_earned > 0:
            progress = self.db.get_campaign_progress(slug)
            total_xp = (progress.xp if progress else 0) + session.xp_earned
            self.db.upsert_campaign_progress(slug, xp=total_xp, level=level_for_xp(total_xp))
            StreakEngine(self.db).record_activity(today=today)
            session.xp_earned = 0

        return run

    # --- internals ---

    def _build_floor(
        self,
        floor_number: int,
        stage: LoadedStage,
        modifiers: Sequence[str],
        campaign: LoadedCampaign,
        rng: random.Random,
    ) -> RoguelikeFloor:
        prompt_override = None
        if "bug_hunt" in modifiers:
            prompt_override = BUG_HUNT_PROMPT
        time_limit = (
            TIME_ATTACK_FLOOR_SECONDS if "time_attack" in modifiers else None
        )
        return RoguelikeFloor(
            floor_number=floor_number,
            stage=stage,
            prompt_override=prompt_override,
            time_limit_seconds=time_limit,
            hints_allowed="no_hint" not in modifiers,
            concept_card_locked=True,
            concept_card_unlocked=False,
        )

    def _pick_stage(
        self,
        campaign: LoadedCampaign,
        eligible: list[LoadedStage],
        exclude_id: str | None,
        rng: random.Random,
    ) -> LoadedStage:
        pool = [s for s in eligible if s.id != exclude_id] if exclude_id else list(eligible)
        if not pool:
            pool = list(eligible)
        if len(pool) == 1:
            return pool[0]

        slug = campaign.spec.slug
        mastery = {
            m.concept_id: m.mastery_score
            for m in self.db.list_concept_mastery(slug)
        }
        weights: list[float] = []
        for stage in pool:
            scores = [mastery.get(cid) for cid in stage.spec.concepts]
            known = [s for s in scores if s is not None]
            avg = sum(known) / len(known) if known else 0.5
            weights.append(max(0.05, 1.05 - avg))
        return rng.choices(pool, weights=weights, k=1)[0]

    def _update_mastery_on_pass(
        self, campaign: LoadedCampaign, floor: RoguelikeFloor
    ) -> None:
        slug = campaign.spec.slug
        target = min(max(0.75, 1.0), 1.0)
        for concept_id in floor.stage.spec.concepts:
            existing = self.db.get_concept_mastery(slug, concept_id)
            old_score = existing.mastery_score if existing else 0.0
            new_score = (1.0 - EMA_ALPHA) * old_score + EMA_ALPHA * target
            self.db.upsert_concept_mastery(
                slug,
                concept_id,
                mastery_score=new_score,
                attempts=(existing.attempts if existing else 0) + 1,
                failures=(existing.failures if existing else 0),
                last_practiced_at=_utcnow(),
            )

    def _flag_failed_concepts(
        self, campaign: LoadedCampaign, session: RoguelikeSession, floor: RoguelikeFloor
    ) -> list[str]:
        slug = campaign.spec.slug
        flagged: list[str] = []
        for concept_id in floor.stage.spec.concepts:
            if concept_id not in session.failed_concepts:
                session.failed_concepts.append(concept_id)
            existing = self.db.get_concept_mastery(slug, concept_id)
            old_score = existing.mastery_score if existing else 0.0
            self.db.upsert_concept_mastery(
                slug,
                concept_id,
                mastery_score=min(old_score * 0.6, 0.45),
                attempts=(existing.attempts if existing else 0) + 1,
                failures=(existing.failures if existing else 0) + 1,
                last_practiced_at=_utcnow(),
            )
            flagged.append(concept_id)
        return flagged

    def _persist_run(self, session: RoguelikeSession) -> None:
        self.db.record_roguelike_run(
            run_id=session.run_id,
            campaign_slug=session.campaign_slug,
            modifiers=session.modifiers,
            floors_cleared=session.floors_cleared,
            failed_concepts=session.failed_concepts,
            ended_at=None,
        )