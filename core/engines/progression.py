"""XP, levels, stage unlocks, and concept mastery tracking."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from core.db.models import MasteryDB, StageStatus
from core.schemas.campaign import LoadedCampaign

HINT_PENALTIES = {0: 0.0, 1: 0.10, 2: 0.30, 3: 0.60}
XP_PER_LEVEL = 500

EMA_ALPHA = 0.35


def level_for_xp(xp: int) -> int:
    return 1 + max(0, xp) // XP_PER_LEVEL


def xp_in_current_level(xp: int) -> tuple[int, int]:
    return (max(0, xp) % XP_PER_LEVEL, XP_PER_LEVEL)


def compute_stage_xp(base_xp: int, max_hint_tier: int) -> int:
    tier = max(0, min(3, max_hint_tier))
    return round(base_xp * (1.0 - HINT_PENALTIES[tier]))


@dataclass
class AttemptOutcome:
    passed: bool
    completed: bool
    boss_gate_required: bool
    xp_gained: int
    total_xp: int
    level: int
    newly_unlocked: list[str] = field(default_factory=list)


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ProgressionEngine:
    def __init__(self, db: MasteryDB):
        self.db = db

    def sync_campaign_unlocks(self, campaign: LoadedCampaign) -> dict[str, StageStatus]:
        slug = campaign.spec.slug
        statuses: dict[str, StageStatus] = {}
        for stage_id in campaign.stages:
            existing = self.db.get_stage_status(slug, stage_id)
            if existing is None:
                existing = self.db.upsert_stage_status(slug, stage_id, status="locked")
            statuses[stage_id] = existing

        for stage_id, stage in campaign.stages.items():
            current = statuses[stage_id]
            if current.status == "completed":
                continue
            prereqs_met = all(
                statuses.get(p) is not None and statuses[p].status == "completed"
                for p in stage.spec.prerequisites
                if p in campaign.stages
            )
            new_status = "unlocked" if prereqs_met else "locked"
            if new_status != current.status:
                updated = self.db.upsert_stage_status(
                    slug,
                    stage_id,
                    status=new_status,
                    best_xp=current.best_xp,
                    hints_used=current.hints_used,
                    completed_at=current.completed_at,
                )
                statuses[stage_id] = updated
        return statuses

    def is_stage_unlocked(self, campaign: LoadedCampaign, stage_id: str) -> bool:
        status = self.db.get_stage_status(campaign.spec.slug, stage_id)
        return status is not None and status.status in ("unlocked", "completed")

    def record_hint_used(self, campaign_slug: str, stage_id: str, tier: int) -> int:
        tier = max(1, min(3, tier))
        existing = self.db.get_stage_status(campaign_slug, stage_id)
        if existing is None:
            existing = self.db.upsert_stage_status(campaign_slug, stage_id, status="locked")
        hints_used = max(existing.hints_used, tier)
        self.db.upsert_stage_status(
            campaign_slug,
            stage_id,
            status=existing.status,
            best_xp=existing.best_xp,
            hints_used=hints_used,
            completed_at=existing.completed_at,
        )
        return hints_used

    def record_attempt(
        self,
        campaign: LoadedCampaign,
        stage_id: str,
        passed: bool,
        score: float,
        hints_used: int | None = None,
        boss_gate_passed: bool = True,
    ) -> AttemptOutcome:
        slug = campaign.spec.slug
        stage = campaign.stages[stage_id]

        target = max(score, 0.75) if passed else min(score, 0.35)
        for concept_id in stage.spec.concepts:
            existing = self.db.get_concept_mastery(slug, concept_id)
            old_score = existing.mastery_score if existing else 0.0
            new_score = (1.0 - EMA_ALPHA) * old_score + EMA_ALPHA * target
            self.db.upsert_concept_mastery(
                slug,
                concept_id,
                mastery_score=new_score,
                attempts=(existing.attempts if existing else 0) + 1,
                failures=(existing.failures if existing else 0) + (0 if passed else 1),
                last_practiced_at=_utcnow(),
            )

        progress = self.db.get_campaign_progress(slug)
        total_xp = progress.xp if progress else 0
        level = progress.level if progress else 1

        if passed and stage.spec.boss_gate.enabled and not boss_gate_passed:
            return AttemptOutcome(
                passed=True,
                completed=False,
                boss_gate_required=True,
                xp_gained=0,
                total_xp=total_xp,
                level=level,
                newly_unlocked=[],
            )

        if not passed:
            return AttemptOutcome(
                passed=False,
                completed=False,
                boss_gate_required=False,
                xp_gained=0,
                total_xp=total_xp,
                level=level,
                newly_unlocked=[],
            )

        stage_status = self.db.get_stage_status(slug, stage_id)
        if stage_status is None:
            stage_status = self.db.upsert_stage_status(slug, stage_id, status="locked")
        effective_hints = stage_status.hints_used
        if hints_used is not None:
            effective_hints = max(effective_hints, max(0, min(3, hints_used)))

        awarded_xp = compute_stage_xp(stage.spec.xp_reward, effective_hints)
        xp_delta = max(0, awarded_xp - stage_status.best_xp)

        self.db.upsert_stage_status(
            slug,
            stage_id,
            status="completed",
            best_xp=max(stage_status.best_xp, awarded_xp),
            hints_used=effective_hints,
            completed_at=stage_status.completed_at or _utcnow(),
        )

        total_xp += xp_delta
        level = level_for_xp(total_xp)
        self.db.upsert_campaign_progress(slug, xp=total_xp, level=level)

        statuses_before = {
            s.stage_id: s.status for s in self.db.list_stage_statuses(slug)
        }
        statuses_after = self.sync_campaign_unlocks(campaign)
        newly_unlocked = [
            sid
            for sid, status in statuses_after.items()
            if status.status == "unlocked" and statuses_before.get(sid) == "locked"
        ]

        return AttemptOutcome(
            passed=True,
            completed=True,
            boss_gate_required=False,
            xp_gained=xp_delta,
            total_xp=total_xp,
            level=level,
            newly_unlocked=newly_unlocked,
        )