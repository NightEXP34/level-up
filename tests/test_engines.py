"""Unit tests for ProgressionEngine, StreakEngine, DailyMissionEngine, RoguelikeEngine."""

from datetime import date, timedelta
from pathlib import Path

import pytest

from core.db.models import MasteryDB
from core.engines.progression import (
    ProgressionEngine,
    compute_stage_xp,
    level_for_xp,
    xp_in_current_level,
)
from core.engines.streak import StreakEngine
from core.engines.daily import DailyMissionEngine
from core.engines.roguelike import RoguelikeEngine
from core.schemas.campaign import LoadedCampaign, LoadedStage, StageSpec, EvaluatorSpec, CampaignSpec, TrackSpec


@pytest.fixture
def db(tmp_path):
    database = MasteryDB(tmp_path / "test.db")
    database.initialize()
    return database


@pytest.fixture
def campaign():
    """Create a minimal campaign with 3 stages in a DAG: a -> b -> c."""
    from core.schemas.campaign import StageSpec, EvaluatorSpec, BossGateSpec

    stage_a = LoadedStage(
        spec=StageSpec(
            id="a",
            title="Stage A",
            track="main",
            prerequisites=[],
            concepts=["concept_a"],
            xp_reward=100,
            evaluator=EvaluatorSpec(type="code_runner", entrypoint="test.py"),
        ),
        stage_dir=Path("/fake/a"),
        concept_card_path=Path("/fake/a/concept_card.md"),
        prompt_path=Path("/fake/a/prompt.md"),
        starter_dir=Path("/fake/a/starter"),
        tests_dir=Path("/fake/a/tests"),
        ground_truth_path=Path("/fake/a/ground_truth.md"),
    )
    stage_b = LoadedStage(
        spec=StageSpec(
            id="b",
            title="Stage B",
            track="main",
            prerequisites=["a"],
            concepts=["concept_b"],
            xp_reward=150,
            evaluator=EvaluatorSpec(type="code_runner", entrypoint="test.py"),
        ),
        stage_dir=Path("/fake/b"),
        concept_card_path=Path("/fake/b/concept_card.md"),
        prompt_path=Path("/fake/b/prompt.md"),
        starter_dir=Path("/fake/b/starter"),
        tests_dir=Path("/fake/b/tests"),
        ground_truth_path=Path("/fake/b/ground_truth.md"),
    )
    stage_c = LoadedStage(
        spec=StageSpec(
            id="c",
            title="Stage C (Boss)",
            track="main",
            prerequisites=["b"],
            concepts=["concept_c"],
            xp_reward=200,
            evaluator=EvaluatorSpec(type="code_runner", entrypoint="test.py"),
            boss_gate=BossGateSpec(enabled=True, prompt="Explain concept C"),
        ),
        stage_dir=Path("/fake/c"),
        concept_card_path=Path("/fake/c/concept_card.md"),
        prompt_path=Path("/fake/c/prompt.md"),
        starter_dir=Path("/fake/c/starter"),
        tests_dir=Path("/fake/c/tests"),
        ground_truth_path=Path("/fake/c/ground_truth.md"),
    )
    spec = CampaignSpec(
        slug="test-campaign",
        title="Test Campaign",
        domain="testing",
        grounding_tier="tier_3_base_only",
        description="Test",
        tracks=[TrackSpec(id="main", name="Main Track")],
    )
    return LoadedCampaign(
        spec=spec,
        campaign_dir=Path("/fake"),
        stages={"a": stage_a, "b": stage_b, "c": stage_c},
    )


class TestProgressionEngine:
    def test_dag_unlock_propagation(self, db, campaign):
        engine = ProgressionEngine(db)
        statuses = engine.sync_campaign_unlocks(campaign)
        
        # Initially, only 'a' should be unlocked (no prerequisites)
        assert statuses["a"].status == "unlocked"
        assert statuses["b"].status == "locked"
        assert statuses["c"].status == "locked"
        
        # Complete stage 'a', should unlock 'b'
        outcome = engine.record_attempt(campaign, "a", passed=True, score=0.9)
        assert outcome.completed is True
        assert "b" in outcome.newly_unlocked
        
        statuses = engine.sync_campaign_unlocks(campaign)
        assert statuses["a"].status == "completed"
        assert statuses["b"].status == "unlocked"
        assert statuses["c"].status == "locked"
        
        # Complete stage 'b', should unlock 'c'
        outcome = engine.record_attempt(campaign, "b", passed=True, score=0.9)
        assert "c" in outcome.newly_unlocked
        
        statuses = engine.sync_campaign_unlocks(campaign)
        assert statuses["c"].status == "unlocked"

    def test_hint_ladder_xp_deductions(self, db, campaign):
        engine = ProgressionEngine(db)
        engine.sync_campaign_unlocks(campaign)
        
        # Test tier 0 (no hints): full XP
        xp_tier0 = compute_stage_xp(100, 0)
        assert xp_tier0 == 100
        
        # Test tier 1: -10%
        xp_tier1 = compute_stage_xp(100, 1)
        assert xp_tier1 == 90
        
        # Test tier 2: -30%
        xp_tier2 = compute_stage_xp(100, 2)
        assert xp_tier2 == 70
        
        # Test tier 3: -60%
        xp_tier3 = compute_stage_xp(100, 3)
        assert xp_tier3 == 40
        
        # Record hints and verify XP deduction in actual attempt
        engine.record_hint_used("test-campaign", "a", tier=2)
        outcome = engine.record_attempt(campaign, "a", passed=True, score=0.9)
        assert outcome.xp_gained == 70  # 100 * (1 - 0.30)

    def test_replay_safe_xp_no_double_farming(self, db, campaign):
        engine = ProgressionEngine(db)
        engine.sync_campaign_unlocks(campaign)
        
        # First attempt: full XP
        outcome1 = engine.record_attempt(campaign, "a", passed=True, score=0.9)
        assert outcome1.xp_gained == 100
        
        # Second attempt: no additional XP (already completed)
        outcome2 = engine.record_attempt(campaign, "a", passed=True, score=0.9)
        assert outcome2.xp_gained == 0
        
        # Verify total XP is still 100
        progress = db.get_campaign_progress("test-campaign")
        assert progress.xp == 100

    def test_boss_gate_holding_completion(self, db, campaign):
        engine = ProgressionEngine(db)
        engine.sync_campaign_unlocks(campaign)
        
        # Complete stages a and b to unlock c
        engine.record_attempt(campaign, "a", passed=True, score=0.9)
        engine.record_attempt(campaign, "b", passed=True, score=0.9)
        
        # Try to complete boss stage without passing boss gate
        outcome = engine.record_attempt(
            campaign, "c", passed=True, score=0.9, boss_gate_passed=False
        )
        assert outcome.passed is True
        assert outcome.completed is False
        assert outcome.boss_gate_required is True
        assert outcome.xp_gained == 0
        
        # Now pass the boss gate
        outcome = engine.record_attempt(
            campaign, "c", passed=True, score=0.9, boss_gate_passed=True
        )
        assert outcome.completed is True
        assert outcome.xp_gained == 200

    def test_concept_mastery_ema_updates(self, db, campaign):
        engine = ProgressionEngine(db)
        engine.sync_campaign_unlocks(campaign)
        
        # First attempt with score 0.8
        engine.record_attempt(campaign, "a", passed=True, score=0.8)
        mastery = db.get_concept_mastery("test-campaign", "concept_a")
        assert mastery is not None
        assert mastery.attempts == 1
        assert mastery.failures == 0
        # EMA: (1 - 0.35) * 0.0 + 0.35 * 0.8 = 0.28
        assert abs(mastery.mastery_score - 0.28) < 0.01
        
        # Second attempt with score 0.9
        engine.record_attempt(campaign, "a", passed=True, score=0.9)
        mastery = db.get_concept_mastery("test-campaign", "concept_a")
        assert mastery.attempts == 2
        # EMA: (1 - 0.35) * 0.28 + 0.35 * 0.9 = 0.182 + 0.315 = 0.497
        assert abs(mastery.mastery_score - 0.497) < 0.01
        
        # Failed attempt
        engine.record_attempt(campaign, "a", passed=False, score=0.3)
        mastery = db.get_concept_mastery("test-campaign", "concept_a")
        assert mastery.attempts == 3
        assert mastery.failures == 1
        # EMA: (1 - 0.35) * 0.497 + 0.35 * 0.3 = 0.32305 + 0.105 = 0.42805
        assert abs(mastery.mastery_score - 0.42805) < 0.01


class TestStreakEngine:
    def test_consecutive_day_increments(self, db):
        engine = StreakEngine(db)
        
        # Day 1
        update = engine.record_activity(today=date(2024, 1, 1))
        assert update.streak_days == 1
        assert update.shield_earned is False
        
        # Day 2
        update = engine.record_activity(today=date(2024, 1, 2))
        assert update.streak_days == 2
        
        # Day 3
        update = engine.record_activity(today=date(2024, 1, 3))
        assert update.streak_days == 3

    def test_five_day_shield_earn(self, db):
        engine = StreakEngine(db)
        
        # Days 1-4: no shields
        for i in range(1, 5):
            update = engine.record_activity(today=date(2024, 1, i))
            assert update.shield_earned is False
        
        # Day 5: earn shield
        update = engine.record_activity(today=date(2024, 1, 5))
        assert update.shield_earned is True
        assert update.streak_shields == 1
        
        # Day 10: earn another shield
        for i in range(6, 10):
            engine.record_activity(today=date(2024, 1, i))
        update = engine.record_activity(today=date(2024, 1, 10))
        assert update.shield_earned is True
        assert update.streak_shields == 2

    def test_max_three_shields_cap(self, db):
        engine = StreakEngine(db)
        
        # Earn 5 shields over 25 days
        for i in range(1, 26):
            engine.record_activity(today=date(2024, 1, 1) + timedelta(days=i-1))
        
        profile = db.get_global_profile()
        assert profile.streak_shields == 3  # Capped at 3

    def test_missed_days_consuming_shields(self, db, tmp_path):
        engine = StreakEngine(db)
        
        # 5-day streak (days 1..5) earns 1 shield
        for i in range(1, 6):
            engine.record_activity(today=date(2024, 1, i))
        
        # Miss 1 day (Jan 6), resume on Jan 7: shield consumed, streak preserved
        update = engine.record_activity(today=date(2024, 1, 7))
        assert update.shields_consumed == 1
        assert update.streak_days == 6
        assert update.streak_shields == 0
        
        # Separate scenario: 10-day streak (days 1..10) earns 2 shields total
        db2 = MasteryDB(tmp_path / "test2.db")
        db2.initialize()
        engine2 = StreakEngine(db2)
        for i in range(1, 11):
            engine2.record_activity(today=date(2024, 1, i))
        
        # Miss 2 days (Jan 11, 12), resume on Jan 13: both shields consumed
        update = engine2.record_activity(today=date(2024, 1, 13))
        assert update.shields_consumed == 2
        assert update.streak_days == 11
        assert update.streak_shields == 0

    def test_gap_exceeding_shields_resets_streak(self, db):
        engine = StreakEngine(db)
        
        # Build a 3-day streak (no shields yet)
        for i in range(1, 4):
            engine.record_activity(today=date(2024, 1, i))
        
        # Miss 5 days (gap of 6, no shields to cover)
        update = engine.record_activity(today=date(2024, 1, 9))
        assert update.streak_days == 1  # Reset to 1
        assert update.streak_reset is True
        assert update.shields_consumed == 0  # No shields wasted

    def test_same_day_idempotency(self, db):
        engine = StreakEngine(db)
        
        # First activity today
        update1 = engine.record_activity(today=date(2024, 1, 1))
        assert update1.streak_days == 1
        assert update1.already_active_today is False
        
        # Second activity same day
        update2 = engine.record_activity(today=date(2024, 1, 1))
        assert update2.streak_days == 1  # No change
        assert update2.already_active_today is True


class TestDailyMissionEngine:
    def test_selects_weak_concepts(self, db, campaign):
        engine = DailyMissionEngine(db)
        
        # Add some weak concepts (score < 0.7)
        db.upsert_concept_mastery("test-campaign", "concept_a", mastery_score=0.5)
        db.upsert_concept_mastery("test-campaign", "concept_b", mastery_score=0.6)
        db.upsert_concept_mastery("test-campaign", "concept_c", mastery_score=0.8)
        
        # Unlock stage a so it can be recommended
        db.upsert_stage_status("test-campaign", "a", status="unlocked")
        
        plan = engine.get_or_create_today(campaign, today=date(2024, 1, 1))
        
        # Should select the two weak concepts
        assert len(plan.weak_concepts) == 2
        concept_ids = [m.concept_id for m in plan.weak_concepts]
        assert "concept_a" in concept_ids
        assert "concept_b" in concept_ids
        assert "concept_c" not in concept_ids

    def test_recommends_best_unlocked_stage(self, db, campaign):
        engine = DailyMissionEngine(db)
        
        # Add weak concept that matches stage b
        db.upsert_concept_mastery("test-campaign", "concept_b", mastery_score=0.5)
        
        # Unlock stages a and b
        db.upsert_stage_status("test-campaign", "a", status="unlocked")
        db.upsert_stage_status("test-campaign", "b", status="unlocked")
        
        plan = engine.get_or_create_today(campaign, today=date(2024, 1, 1))
        
        # Should recommend stage b (matches the weak concept)
        assert plan.recommended_stage_id == "b"

    def test_completes_with_xp_and_streak_update(self, db, campaign):
        engine = DailyMissionEngine(db)
        
        # Unlock a stage
        db.upsert_stage_status("test-campaign", "a", status="unlocked")
        
        # Complete the mission
        mission, streak_update = engine.complete_today(campaign, today=date(2024, 1, 1))
        
        assert mission.status == "completed"
        assert mission.xp_awarded == 75
        
        # Verify XP was added to campaign progress
        progress = db.get_campaign_progress("test-campaign")
        assert progress.xp == 75
        
        # Verify streak was updated
        assert streak_update.streak_days == 1

    def test_completion_idempotent(self, db, campaign):
        engine = DailyMissionEngine(db)
        db.upsert_stage_status("test-campaign", "a", status="unlocked")
        
        # Complete once
        mission1, _ = engine.complete_today(campaign, today=date(2024, 1, 1))
        assert mission1.xp_awarded == 75
        
        # Complete again (should not award more XP)
        mission2, _ = engine.complete_today(campaign, today=date(2024, 1, 1))
        assert mission2.xp_awarded == 75  # Still 75, not 150
        
        # Verify total XP is still 75
        progress = db.get_campaign_progress("test-campaign")
        assert progress.xp == 75


class TestRoguelikeEngine:
    def test_live_reports_available(self, db):
        engine = RoguelikeEngine(db)
        assert engine.is_available() is True
        assert "live" in engine.status_message().lower()

    def test_roguelike_runs_round_trip(self, db):
        # Record a run
        run = db.record_roguelike_run(
            run_id="run-001",
            campaign_slug="test-campaign",
            modifiers=["no_hint", "time_attack"],
            floors_cleared=3,
            failed_concepts=["concept_a", "concept_b"],
        )
        
        assert run.run_id == "run-001"
        assert run.campaign_slug == "test-campaign"
        assert run.modifiers == ["no_hint", "time_attack"]
        assert run.floors_cleared == 3
        assert run.failed_concepts == ["concept_a", "concept_b"]
        
        # List runs
        engine = RoguelikeEngine(db)
        runs = engine.list_runs("test-campaign")
        assert len(runs) == 1
        assert runs[0].run_id == "run-001"