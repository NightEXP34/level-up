"""Wave 2 tests for RoguelikeEngine: floor progression, modifiers, lives, XP, concept cards, and TUI integration."""

import random
from datetime import date
from pathlib import Path

import pytest

from core.db.models import MasteryDB
from core.engines.roguelike import (
    BUG_HUNT_PROMPT,
    CONCEPT_CARD_XP_PENALTY,
    FLOOR_BASE_XP,
    MODIFIER_XP_BONUS,
    ROGUELIKE_MODIFIERS,
    RoguelikeEngine,
    RoguelikeSession,
    _floor_xp,
)
from core.engines.progression import ProgressionEngine
from core.engines.daily import DailyMissionEngine
from core.engines.streak import StreakEngine
from core.schemas.campaign import (
    CampaignSpec,
    EvaluatorSpec,
    LoadedCampaign,
    LoadedStage,
    StageSpec,
    TrackSpec,
)


@pytest.fixture
def db(tmp_path):
    database = MasteryDB(tmp_path / "test.db")
    database.initialize()
    return database


@pytest.fixture
def campaign():
    """3-stage DAG: a -> b -> c."""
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
            title="Stage C",
            track="main",
            prerequisites=["b"],
            concepts=["concept_c"],
            xp_reward=200,
            evaluator=EvaluatorSpec(type="code_runner", entrypoint="test.py"),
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


class TestEligibleStages:
    def test_only_unlocked_and_completed_stages_returned(self, db, campaign):
        engine = RoguelikeEngine(db)
        # Initially only 'a' is unlocked (no prereqs)
        eligible = engine.eligible_stages(campaign)
        assert len(eligible) == 1
        assert eligible[0].id == "a"

        # Complete 'a', now 'b' unlocks
        prog = ProgressionEngine(db)
        prog.record_attempt(campaign, "a", passed=True, score=0.9)
        eligible = engine.eligible_stages(campaign)
        ids = {s.id for s in eligible}
        assert "a" in ids  # completed
        assert "b" in ids  # unlocked
        assert "c" not in ids  # still locked

    def test_locked_stages_never_appear(self, db, campaign):
        engine = RoguelikeEngine(db)
        eligible = engine.eligible_stages(campaign)
        # b and c are locked initially
        assert all(s.id == "a" for s in eligible)


class TestStartRun:
    def test_rejects_unknown_modifiers(self, db, campaign):
        engine = RoguelikeEngine(db)
        with pytest.raises(ValueError, match="Unknown Roguelike modifier"):
            engine.start_run(campaign, modifiers=["invalid_mod"])

    def test_raises_when_no_unlocked_stages(self, db, campaign):
        # Lock all stages by not syncing (no stage statuses exist yet)
        # Actually sync_campaign_unlocks will unlock 'a'. Let's manually lock it.
        db.upsert_stage_status("test-campaign", "a", status="locked")
        db.upsert_stage_status("test-campaign", "b", status="locked")
        db.upsert_stage_status("test-campaign", "c", status="locked")
        engine = RoguelikeEngine(db)
        # eligible_stages calls sync_campaign_unlocks which will unlock 'a' again
        # So we need to prevent that. Let's use a campaign with no stages.
        empty_campaign = LoadedCampaign(
            spec=CampaignSpec(
                slug="empty",
                title="Empty",
                domain="test",
                grounding_tier="tier_3_base_only",
                description="empty",
                tracks=[TrackSpec(id="t", name="T")],
            ),
            campaign_dir=Path("/fake"),
            stages={},
        )
        with pytest.raises(ValueError, match="No unlocked stages"):
            engine.start_run(empty_campaign)

    def test_start_run_creates_session(self, db, campaign):
        engine = RoguelikeEngine(db)
        rng = random.Random(42)
        session = engine.start_run(campaign, modifiers=[], rng=rng)
        assert session.active is True
        assert session.lives == 3
        assert session.floor_number == 1
        assert session.current_floor is not None
        assert session.current_floor.floor_number == 1


class TestFloorProgression:
    def test_escalating_xp_with_modifiers(self, db, campaign):
        # Base XP formula: (FLOOR_BASE_XP + floor_number * 15) * (1 + 0.25 * num_modifiers)
        xp_no_mod = _floor_xp(1, [])
        assert xp_no_mod == round((60 + 15) * 1.0)  # 75

        xp_one_mod = _floor_xp(1, ["no_hint"])
        assert xp_one_mod == round((60 + 15) * 1.25)  # 94

        xp_two_mods = _floor_xp(1, ["no_hint", "bug_hunt"])
        assert xp_two_mods == round((60 + 15) * 1.5)  # 112

        xp_three_mods = _floor_xp(1, ["no_hint", "bug_hunt", "time_attack"])
        assert xp_three_mods == round((60 + 15) * 1.75)  # 131

    def test_floor_xp_escalates_with_floor_number(self, db, campaign):
        xp_f1 = _floor_xp(1, [])
        xp_f2 = _floor_xp(2, [])
        xp_f3 = _floor_xp(3, [])
        assert xp_f2 > xp_f1
        assert xp_f3 > xp_f2

    def test_bug_hunt_prompt_framing(self, db, campaign):
        engine = RoguelikeEngine(db)
        rng = random.Random(99)
        session = engine.start_run(campaign, modifiers=["bug_hunt"], rng=rng)
        floor = session.current_floor
        assert floor.prompt_override == BUG_HUNT_PROMPT
        assert "Bug Hunt" in floor.prompt_override
        assert "root cause" in floor.prompt_override

    def test_time_attack_timeout_loses_life(self, db, campaign):
        engine = RoguelikeEngine(db)
        rng = random.Random(42)
        session = engine.start_run(campaign, modifiers=["time_attack"], rng=rng)
        assert session.current_floor.time_limit_seconds == 120

        # Simulate timeout by passing elapsed_seconds > time_limit
        outcome = engine.record_floor_result(
            campaign, session, passed=True, score=1.0, elapsed_seconds=200, rng=rng
        )
        # Timeout overrides pass to fail
        assert outcome.passed is False
        assert outcome.timed_out is True
        assert outcome.lives_remaining == 2

    def test_no_hint_disables_hints(self, db, campaign):
        engine = RoguelikeEngine(db)
        rng = random.Random(42)
        session = engine.start_run(campaign, modifiers=["no_hint"], rng=rng)
        assert session.current_floor.hints_allowed is False


class TestConceptCard:
    def test_unlock_concept_card_costs_xp(self, db, campaign):
        engine = RoguelikeEngine(db)
        rng = random.Random(42)
        session = engine.start_run(campaign, modifiers=[], rng=rng)
        # Give some XP first
        session.xp_earned = 50

        ok, msg = engine.unlock_concept_card(session)
        assert ok is True
        assert session.current_floor.concept_card_unlocked is True
        assert session.xp_earned == 50 - CONCEPT_CARD_XP_PENALTY  # 35

    def test_concept_card_blocked_with_no_hint(self, db, campaign):
        engine = RoguelikeEngine(db)
        rng = random.Random(42)
        session = engine.start_run(campaign, modifiers=["no_hint"], rng=rng)
        session.xp_earned = 50

        ok, msg = engine.unlock_concept_card(session)
        assert ok is False
        assert "No-Hint" in msg
        assert session.xp_earned == 50  # unchanged

    def test_concept_card_already_unlocked(self, db, campaign):
        engine = RoguelikeEngine(db)
        rng = random.Random(42)
        session = engine.start_run(campaign, modifiers=[], rng=rng)
        session.xp_earned = 50

        engine.unlock_concept_card(session)
        ok, msg = engine.unlock_concept_card(session)
        assert ok is False
        assert "already unlocked" in msg


class TestLifeDepletion:
    def test_three_life_depletion_ends_run(self, db, campaign):
        engine = RoguelikeEngine(db)
        rng = random.Random(42)
        session = engine.start_run(campaign, modifiers=[], rng=rng)

        # Fail 3 times to deplete lives
        for i in range(3):
            outcome = engine.record_floor_result(
                campaign, session, passed=False, score=0.0, rng=rng
            )

        # After 3rd failure, run should end
        assert outcome.run_ended is True
        assert outcome.lives_remaining == 0
        assert session.active is False

        # Verify ended_at is recorded in roguelike_runs
        runs = db.list_roguelike_runs("test-campaign")
        assert len(runs) >= 1
        ended_run = [r for r in runs if r.run_id == session.run_id]
        assert len(ended_run) == 1
        assert ended_run[0].ended_at is not None

    def test_xp_awarded_once_on_run_end(self, db, campaign):
        engine = RoguelikeEngine(db)
        rng = random.Random(42)
        session = engine.start_run(campaign, modifiers=[], rng=rng)

        # Pass one floor to earn XP
        engine.record_floor_result(campaign, session, passed=True, score=1.0, rng=rng)
        xp_before = session.xp_earned
        assert xp_before > 0

        # Fail 3 times to end run
        for i in range(3):
            engine.record_floor_result(campaign, session, passed=False, score=0.0, rng=rng)

        # XP should be awarded to campaign_progress
        progress = db.get_campaign_progress("test-campaign")
        assert progress is not None
        assert progress.xp == xp_before

        # StreakEngine should have been triggered
        profile = db.get_global_profile()
        assert profile.streak_days >= 1

    def test_failed_concepts_flagged_in_mastery(self, db, campaign):
        engine = RoguelikeEngine(db)
        rng = random.Random(42)
        session = engine.start_run(campaign, modifiers=[], rng=rng)

        # Fail a floor - should flag concepts
        outcome = engine.record_floor_result(
            campaign, session, passed=False, score=0.0, rng=rng
        )
        assert len(outcome.flagged_concepts) > 0

        # Check concept_mastery has score < 0.7 for flagged concepts
        for concept_id in outcome.flagged_concepts:
            mastery = db.get_concept_mastery("test-campaign", concept_id)
            assert mastery is not None
            assert mastery.mastery_score < 0.7

    def test_daily_mission_surfaces_failed_concepts(self, db, campaign):
        engine = RoguelikeEngine(db)
        rng = random.Random(42)
        session = engine.start_run(campaign, modifiers=[], rng=rng)

        # Fail a floor to flag concepts
        engine.record_floor_result(campaign, session, passed=False, score=0.0, rng=rng)

        # DailyMissionEngine should surface the weak concepts
        daily = DailyMissionEngine(db)
        plan = daily.get_or_create_today(campaign, today=date(2024, 1, 1))
        weak_ids = [m.concept_id for m in plan.weak_concepts]
        # The flagged concept should appear
        assert len(weak_ids) > 0


class TestRoguelikeTUI:
    @pytest.mark.asyncio
    async def test_roguelike_screen_integration(self, tmp_path):
        """Async Textual test: open RoguelikeScreen, start run, concept card, abandon."""
        import shutil
        from core.config import get_paths
        from core.tui.app import LevelUpApp

        # Copy campaign to tmp_path
        campaign_src = Path("packs/campaigns/systems-foundations-demo")
        if not campaign_src.is_dir():
            pytest.skip("Demo campaign not available")

        campaign_dst = tmp_path / "packs" / "campaigns" / "systems-foundations-demo"
        campaign_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(campaign_src, campaign_dst)

        (tmp_path / "core").mkdir(exist_ok=True)
        (tmp_path / "rules").mkdir(exist_ok=True)
        (tmp_path / "state").mkdir(exist_ok=True)

        paths = get_paths(root=tmp_path)
        app = LevelUpApp(paths=paths)

        async with app.run_test(size=(120, 45)) as pilot:
            await pilot.pause()

            # Open RoguelikeScreen
            app.open_roguelike()
            await pilot.pause()

            from core.tui.screens.roguelike import RoguelikeScreen
            assert app.screen.__class__.__name__ == "RoguelikeScreen"

            # Start a run via button
            btn = app.screen.query_one("#btn-start-run")
            btn.press()
            await pilot.pause()

            # Verify run started - session should exist
            rl_screen = app.screen
            assert rl_screen.session is not None
            assert rl_screen.session.active is True

            # Press 'c' to unlock concept card
            rl_screen.action_toggle_concept()
            await pilot.pause()
            # Concept card should be unlocked (no no_hint modifier)
            assert rl_screen.session.current_floor.concept_card_unlocked is True

            # Abandon run cleanly
            rl_screen.action_leave_or_abandon()
            await pilot.pause()
            # Should pop back to previous screen
            assert app.screen.__class__.__name__ != "RoguelikeScreen"