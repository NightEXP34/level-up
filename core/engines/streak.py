"""Daily streak tracking with shield-based gap forgiveness."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from core.db.models import MasteryDB

SHIELD_EARN_INTERVAL = 5
MAX_SHIELDS = 3


@dataclass
class StreakUpdate:
    streak_days: int
    streak_shields: int
    shield_earned: bool
    shields_consumed: int
    streak_reset: bool
    already_active_today: bool


class StreakEngine:
    def __init__(self, db: MasteryDB):
        self.db = db

    def record_activity(self, today: date | None = None) -> StreakUpdate:
        if today is None:
            today = date.today()
        profile = self.db.get_global_profile()

        if profile.last_active_date == today.isoformat():
            return StreakUpdate(
                streak_days=profile.streak_days,
                streak_shields=profile.streak_shields,
                shield_earned=False,
                shields_consumed=0,
                streak_reset=False,
                already_active_today=True,
            )

        streak_days = profile.streak_days
        shields = profile.streak_shields
        shields_consumed = 0
        streak_reset = False

        if profile.last_active_date is None:
            streak_days = 1
        else:
            gap = (today - date.fromisoformat(profile.last_active_date)).days
            if gap <= 0:
                return StreakUpdate(
                    streak_days=profile.streak_days,
                    streak_shields=profile.streak_shields,
                    shield_earned=False,
                    shields_consumed=0,
                    streak_reset=False,
                    already_active_today=True,
                )
            if gap == 1:
                streak_days += 1
            else:
                missed = gap - 1
                if shields >= missed:
                    shields_consumed = missed
                    shields -= missed
                    streak_days += 1
                else:
                    streak_days = 1
                    streak_reset = True
                    shields_consumed = 0

        shield_earned = False
        if streak_days > 0 and streak_days % SHIELD_EARN_INTERVAL == 0 and shields < MAX_SHIELDS:
            shields += 1
            shield_earned = True

        self.db.update_global_profile(
            streak_days=streak_days,
            streak_shields=shields,
            last_active_date=today.isoformat(),
        )
        return StreakUpdate(
            streak_days=streak_days,
            streak_shields=shields,
            shield_earned=shield_earned,
            shields_consumed=shields_consumed,
            streak_reset=streak_reset,
            already_active_today=False,
        )