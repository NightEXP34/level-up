"""SQLite persistence for progress, mastery, streaks, missions, and run history."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS global_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    streak_days INTEGER NOT NULL DEFAULT 0,
    streak_shields INTEGER NOT NULL DEFAULT 0,
    last_active_date TEXT,
    active_campaign_slug TEXT
);

CREATE TABLE IF NOT EXISTS campaign_progress (
    campaign_slug TEXT PRIMARY KEY,
    xp INTEGER NOT NULL DEFAULT 0,
    level INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stage_status (
    campaign_slug TEXT NOT NULL,
    stage_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'locked',
    best_xp INTEGER NOT NULL DEFAULT 0,
    hints_used INTEGER NOT NULL DEFAULT 0,
    completed_at TEXT,
    PRIMARY KEY (campaign_slug, stage_id)
);

CREATE TABLE IF NOT EXISTS concept_mastery (
    campaign_slug TEXT NOT NULL,
    concept_id TEXT NOT NULL,
    mastery_score REAL NOT NULL DEFAULT 0.0,
    attempts INTEGER NOT NULL DEFAULT 0,
    failures INTEGER NOT NULL DEFAULT 0,
    last_practiced_at TEXT,
    PRIMARY KEY (campaign_slug, concept_id)
);

CREATE TABLE IF NOT EXISTS daily_missions (
    date TEXT NOT NULL,
    campaign_slug TEXT NOT NULL,
    target_concepts_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'pending',
    xp_awarded INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (date, campaign_slug)
);

CREATE TABLE IF NOT EXISTS roguelike_runs (
    run_id TEXT PRIMARY KEY,
    campaign_slug TEXT NOT NULL,
    modifiers_json TEXT NOT NULL DEFAULT '[]',
    floors_cleared INTEGER NOT NULL DEFAULT 0,
    failed_concepts_json TEXT NOT NULL DEFAULT '[]',
    started_at TEXT NOT NULL,
    ended_at TEXT
);
"""


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class GlobalProfile:
    streak_days: int = 0
    streak_shields: int = 0
    last_active_date: str | None = None
    active_campaign_slug: str | None = None


@dataclass
class CampaignProgress:
    campaign_slug: str
    xp: int = 0
    level: int = 1
    updated_at: str = ""


@dataclass
class StageStatus:
    campaign_slug: str
    stage_id: str
    status: str = "locked"
    best_xp: int = 0
    hints_used: int = 0
    completed_at: str | None = None


@dataclass
class ConceptMastery:
    campaign_slug: str
    concept_id: str
    mastery_score: float = 0.0
    attempts: int = 0
    failures: int = 0
    last_practiced_at: str | None = None


@dataclass
class DailyMission:
    date: str
    campaign_slug: str
    target_concepts: list[str]
    status: str = "pending"
    xp_awarded: int = 0


@dataclass
class RoguelikeRun:
    run_id: str
    campaign_slug: str
    modifiers: list[str] = field(default_factory=list)
    floors_cleared: int = 0
    failed_concepts: list[str] = field(default_factory=list)
    started_at: str = ""
    ended_at: str | None = None


class MasteryDB:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            conn.execute(
                "INSERT OR IGNORE INTO global_profile (id, streak_days, streak_shields) "
                "VALUES (1, 0, 0)"
            )

    # --- global_profile ---

    def get_global_profile(self) -> GlobalProfile:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM global_profile WHERE id = 1"
            ).fetchone()
        if row is None:
            return GlobalProfile()
        return GlobalProfile(
            streak_days=row["streak_days"],
            streak_shields=row["streak_shields"],
            last_active_date=row["last_active_date"],
            active_campaign_slug=row["active_campaign_slug"],
        )

    def update_global_profile(
        self,
        streak_days: int | None = None,
        streak_shields: int | None = None,
        last_active_date: str | None = None,
        active_campaign_slug: str | None = None,
    ) -> GlobalProfile:
        fields: list[str] = []
        values: list[Any] = []
        for column, value in (
            ("streak_days", streak_days),
            ("streak_shields", streak_shields),
            ("last_active_date", last_active_date),
            ("active_campaign_slug", active_campaign_slug),
        ):
            if value is not None:
                fields.append(f"{column} = ?")
                values.append(value)
        with self._connect() as conn:
            if fields:
                values.append(1)
                conn.execute(
                    f"UPDATE global_profile SET {', '.join(fields)} WHERE id = ?", values
                )
        return self.get_global_profile()

    # --- campaign_progress ---

    def get_campaign_progress(self, campaign_slug: str) -> CampaignProgress | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM campaign_progress WHERE campaign_slug = ?", (campaign_slug,)
            ).fetchone()
        if row is None:
            return None
        return CampaignProgress(
            campaign_slug=row["campaign_slug"],
            xp=row["xp"],
            level=row["level"],
            updated_at=row["updated_at"],
        )

    def list_campaign_progress(self) -> list[CampaignProgress]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM campaign_progress ORDER BY campaign_slug"
            ).fetchall()
        return [
            CampaignProgress(
                campaign_slug=r["campaign_slug"],
                xp=r["xp"],
                level=r["level"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def upsert_campaign_progress(
        self, campaign_slug: str, xp: int = 0, level: int = 1
    ) -> CampaignProgress:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO campaign_progress (campaign_slug, xp, level, updated_at) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(campaign_slug) DO UPDATE SET "
                "xp = excluded.xp, level = excluded.level, updated_at = excluded.updated_at",
                (campaign_slug, xp, level, _utcnow()),
            )
        return self.get_campaign_progress(campaign_slug)  # type: ignore[return-value]

    # --- stage_status ---

    def get_stage_status(self, campaign_slug: str, stage_id: str) -> StageStatus | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM stage_status WHERE campaign_slug = ? AND stage_id = ?",
                (campaign_slug, stage_id),
            ).fetchone()
        if row is None:
            return None
        return StageStatus(
            campaign_slug=row["campaign_slug"],
            stage_id=row["stage_id"],
            status=row["status"],
            best_xp=row["best_xp"],
            hints_used=row["hints_used"],
            completed_at=row["completed_at"],
        )

    def list_stage_statuses(self, campaign_slug: str) -> list[StageStatus]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM stage_status WHERE campaign_slug = ? ORDER BY stage_id",
                (campaign_slug,),
            ).fetchall()
        return [
            StageStatus(
                campaign_slug=r["campaign_slug"],
                stage_id=r["stage_id"],
                status=r["status"],
                best_xp=r["best_xp"],
                hints_used=r["hints_used"],
                completed_at=r["completed_at"],
            )
            for r in rows
        ]

    def upsert_stage_status(
        self,
        campaign_slug: str,
        stage_id: str,
        status: str = "locked",
        best_xp: int = 0,
        hints_used: int = 0,
        completed_at: str | None = None,
    ) -> StageStatus:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO stage_status "
                "(campaign_slug, stage_id, status, best_xp, hints_used, completed_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(campaign_slug, stage_id) DO UPDATE SET "
                "status = excluded.status, best_xp = excluded.best_xp, "
                "hints_used = excluded.hints_used, completed_at = excluded.completed_at",
                (campaign_slug, stage_id, status, best_xp, hints_used, completed_at),
            )
        return self.get_stage_status(campaign_slug, stage_id)  # type: ignore[return-value]

    # --- concept_mastery ---

    def get_concept_mastery(
        self, campaign_slug: str, concept_id: str
    ) -> ConceptMastery | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM concept_mastery WHERE campaign_slug = ? AND concept_id = ?",
                (campaign_slug, concept_id),
            ).fetchone()
        if row is None:
            return None
        return ConceptMastery(
            campaign_slug=row["campaign_slug"],
            concept_id=row["concept_id"],
            mastery_score=row["mastery_score"],
            attempts=row["attempts"],
            failures=row["failures"],
            last_practiced_at=row["last_practiced_at"],
        )

    def list_concept_mastery(self, campaign_slug: str | None = None) -> list[ConceptMastery]:
        query = "SELECT * FROM concept_mastery"
        params: tuple[Any, ...] = ()
        if campaign_slug is not None:
            query += " WHERE campaign_slug = ?"
            params = (campaign_slug,)
        query += " ORDER BY campaign_slug, concept_id"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            ConceptMastery(
                campaign_slug=r["campaign_slug"],
                concept_id=r["concept_id"],
                mastery_score=r["mastery_score"],
                attempts=r["attempts"],
                failures=r["failures"],
                last_practiced_at=r["last_practiced_at"],
            )
            for r in rows
        ]

    def upsert_concept_mastery(
        self,
        campaign_slug: str,
        concept_id: str,
        mastery_score: float,
        attempts: int = 0,
        failures: int = 0,
        last_practiced_at: str | None = None,
    ) -> ConceptMastery:
        if last_practiced_at is None:
            last_practiced_at = _utcnow()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO concept_mastery "
                "(campaign_slug, concept_id, mastery_score, attempts, failures, last_practiced_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(campaign_slug, concept_id) DO UPDATE SET "
                "mastery_score = excluded.mastery_score, attempts = excluded.attempts, "
                "failures = excluded.failures, last_practiced_at = excluded.last_practiced_at",
                (campaign_slug, concept_id, mastery_score, attempts, failures, last_practiced_at),
            )
        return self.get_concept_mastery(campaign_slug, concept_id)  # type: ignore[return-value]

    def get_weakest_concepts(
        self,
        campaign_slug: str | None = None,
        limit: int = 5,
        max_score: float = 1.0,
    ) -> list[ConceptMastery]:
        query = (
            "SELECT * FROM concept_mastery WHERE mastery_score <= ?"
        )
        params: list[Any] = [max_score]
        if campaign_slug is not None:
            query += " AND campaign_slug = ?"
            params.append(campaign_slug)
        query += " ORDER BY mastery_score ASC, failures DESC, concept_id ASC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
        return [
            ConceptMastery(
                campaign_slug=r["campaign_slug"],
                concept_id=r["concept_id"],
                mastery_score=r["mastery_score"],
                attempts=r["attempts"],
                failures=r["failures"],
                last_practiced_at=r["last_practiced_at"],
            )
            for r in rows
        ]

    # --- daily_missions ---

    def get_daily_mission(self, date_str: str, campaign_slug: str) -> DailyMission | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM daily_missions WHERE date = ? AND campaign_slug = ?",
                (date_str, campaign_slug),
            ).fetchone()
        if row is None:
            return None
        return DailyMission(
            date=row["date"],
            campaign_slug=row["campaign_slug"],
            target_concepts=json.loads(row["target_concepts_json"]),
            status=row["status"],
            xp_awarded=row["xp_awarded"],
        )

    def upsert_daily_mission(
        self,
        date_str: str,
        campaign_slug: str,
        target_concepts: list[str],
        status: str = "pending",
        xp_awarded: int = 0,
    ) -> DailyMission:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO daily_missions "
                "(date, campaign_slug, target_concepts_json, status, xp_awarded) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(date, campaign_slug) DO UPDATE SET "
                "target_concepts_json = excluded.target_concepts_json, "
                "status = excluded.status, xp_awarded = excluded.xp_awarded",
                (
                    date_str,
                    campaign_slug,
                    json.dumps(target_concepts),
                    status,
                    xp_awarded,
                ),
            )
        return self.get_daily_mission(date_str, campaign_slug)  # type: ignore[return-value]

    # --- roguelike_runs ---

    def record_roguelike_run(
        self,
        run_id: str,
        campaign_slug: str,
        modifiers: list[str],
        floors_cleared: int = 0,
        failed_concepts: list[str] | None = None,
        started_at: str | None = None,
        ended_at: str | None = None,
    ) -> RoguelikeRun:
        if started_at is None:
            started_at = _utcnow()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO roguelike_runs "
                "(run_id, campaign_slug, modifiers_json, floors_cleared, "
                " failed_concepts_json, started_at, ended_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(run_id) DO UPDATE SET "
                "floors_cleared = excluded.floors_cleared, "
                "failed_concepts_json = excluded.failed_concepts_json, "
                "ended_at = excluded.ended_at",
                (
                    run_id,
                    campaign_slug,
                    json.dumps(modifiers),
                    floors_cleared,
                    json.dumps(failed_concepts or []),
                    started_at,
                    ended_at,
                ),
            )
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM roguelike_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        return RoguelikeRun(
            run_id=row["run_id"],
            campaign_slug=row["campaign_slug"],
            modifiers=json.loads(row["modifiers_json"]),
            floors_cleared=row["floors_cleared"],
            failed_concepts=json.loads(row["failed_concepts_json"]),
            started_at=row["started_at"],
            ended_at=row["ended_at"],
        )

    def list_roguelike_runs(self, campaign_slug: str | None = None) -> list[RoguelikeRun]:
        query = "SELECT * FROM roguelike_runs"
        params: tuple[Any, ...] = ()
        if campaign_slug is not None:
            query += " WHERE campaign_slug = ?"
            params = (campaign_slug,)
        query += " ORDER BY started_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            RoguelikeRun(
                run_id=r["run_id"],
                campaign_slug=r["campaign_slug"],
                modifiers=json.loads(r["modifiers_json"]),
                floors_cleared=r["floors_cleared"],
                failed_concepts=json.loads(r["failed_concepts_json"]),
                started_at=r["started_at"],
                ended_at=r["ended_at"],
            )
            for r in rows
        ]