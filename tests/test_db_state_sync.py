import pytest
from pathlib import Path
from core.db.models import MasteryDB
from core.db.state_sync import sync_learner_state, AUTO_SYNC_START, AUTO_SYNC_END
from core.config import load_config, save_config, AppConfig, LLMConfig, is_llm_configured
import os


def test_mastery_db_initialize_creates_tables(tmp_path):
    """Test that MasteryDB.initialize() creates all 6 tables."""
    db_path = tmp_path / "test.db"
    db = MasteryDB(db_path)
    db.initialize()
    
    # Check that all 6 tables exist
    with db._connect() as conn:
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        table_names = {row[0] for row in tables}
    
    expected_tables = {
        "global_profile",
        "campaign_progress",
        "stage_status",
        "concept_mastery",
        "daily_missions",
        "roguelike_runs",
    }
    assert expected_tables.issubset(table_names)


def test_sync_learner_state_preserves_custom_text(tmp_path):
    """Test that sync_learner_state preserves custom profile text outside AUTO-SYNC markers."""
    db_path = tmp_path / "test.db"
    db = MasteryDB(db_path)
    db.initialize()
    
    # Update some stats
    db.update_global_profile(streak_days=5, streak_shields=2)
    db.upsert_campaign_progress("test-campaign", xp=1000, level=3)
    db.upsert_concept_mastery("test-campaign", "concept1", 0.3, attempts=5, failures=3)
    db.upsert_concept_mastery("test-campaign", "concept2", 0.4, attempts=4, failures=2)
    
    # Create learner state file with custom text
    state_path = tmp_path / "LEARNER_STATE.md"
    custom_content = """# Learner State

## Custom Profile
This is custom text that should be preserved.
It should not be modified by sync.

<!-- AUTO-SYNC:START -->
## Auto-Synced Stats
- Streak: 0 days
<!-- AUTO-SYNC:END -->

## More Custom Text
This should also be preserved.
"""
    state_path.write_text(custom_content)
    
    # Sync
    sync_learner_state(db, state_path, active_campaigns=["test-campaign"])
    
    # Read back
    result = state_path.read_text()
    
    # Check that custom text is preserved
    assert "This is custom text that should be preserved." in result
    assert "It should not be modified by sync." in result
    assert "This should also be preserved." in result
    
    # Check that sync block was updated
    assert "Streak: 5 days" in result
    assert "Streak Shields: 2" in result
    assert "test-campaign: Level 3, 1000 XP" in result


def test_sync_learner_state_updates_stats(tmp_path):
    """Test that sync_learner_state updates streak, shields, campaign XP/level, and top 5 weakest concepts."""
    db_path = tmp_path / "test.db"
    db = MasteryDB(db_path)
    db.initialize()
    
    # Update stats
    db.update_global_profile(streak_days=10, streak_shields=3)
    db.upsert_campaign_progress("campaign1", xp=500, level=2)
    db.upsert_campaign_progress("campaign2", xp=1200, level=4)
    
    # Add some concepts with varying mastery
    db.upsert_concept_mastery("campaign1", "weak1", 0.2, attempts=5, failures=4)
    db.upsert_concept_mastery("campaign1", "weak2", 0.3, attempts=4, failures=3)
    db.upsert_concept_mastery("campaign1", "medium", 0.6, attempts=3, failures=1)
    db.upsert_concept_mastery("campaign2", "weak3", 0.25, attempts=6, failures=5)
    db.upsert_concept_mastery("campaign2", "strong", 0.9, attempts=2, failures=0)
    
    state_path = tmp_path / "LEARNER_STATE.md"
    
    # Sync
    sync_learner_state(db, state_path, active_campaigns=["campaign1", "campaign2"])
    
    result = state_path.read_text()
    
    # Check streak and shields
    assert "Streak: 10 days" in result
    assert "Streak Shields: 3" in result
    
    # Check campaign progress
    assert "campaign1: Level 2, 500 XP" in result
    assert "campaign2: Level 4, 1200 XP" in result
    
    # Check top 5 weakest concepts (should be ordered by mastery_score ASC)
    assert "weak1" in result
    assert "weak2" in result
    assert "weak3" in result
    # medium and strong should not be in top 5 weakest if there are better ones
    # But since we only have 5 concepts total, they might all appear


def test_load_config(tmp_path, monkeypatch):
    """Test load_config with environment variable overrides."""
    # Create a temporary config file
    config_path = tmp_path / "config.yaml"
    config_path.write_text("""
llm:
  base_url: http://localhost:8080
  model: test-model
editor: vim
""")
    
    # Mock the paths to use our temp directory
    from core.config import ProjectPaths
    paths = ProjectPaths(
        root=tmp_path,
        core_dir=tmp_path / "core",
        rules_dir=tmp_path / "rules",
        state_dir=tmp_path / "state",
        db_path=tmp_path / "state" / "mastery.db",
        learner_state_path=tmp_path / "state" / "LEARNER_STATE.md",
        workspace_dir=tmp_path / "state" / "workspace",
        config_path=config_path,
        packs_dir=tmp_path / "packs",
        campaigns_dir=tmp_path / "packs" / "campaigns",
        ui_theme_dir=tmp_path / "packs" / "ui_theme",
        references_dir=tmp_path / "references",
    )
    
    # Load config without env overrides
    config = load_config(paths)
    assert config.llm.base_url == "http://localhost:8080"
    assert config.llm.model == "test-model"
    assert config.editor == "vim"
    
    # Test with environment variable overrides
    monkeypatch.setenv("LEVEL_UP_LLM_BASE_URL", "http://override:9090")
    monkeypatch.setenv("LEVEL_UP_LLM_MODEL", "override-model")
    
    config = load_config(paths)
    assert config.llm.base_url == "http://override:9090"
    assert config.llm.model == "override-model"


def test_save_config(tmp_path):
    """Test save_config writes configuration to file."""
    from core.config import ProjectPaths
    
    config_path = tmp_path / "config.yaml"
    paths = ProjectPaths(
        root=tmp_path,
        core_dir=tmp_path / "core",
        rules_dir=tmp_path / "rules",
        state_dir=tmp_path / "state",
        db_path=tmp_path / "state" / "mastery.db",
        learner_state_path=tmp_path / "state" / "LEARNER_STATE.md",
        workspace_dir=tmp_path / "state" / "workspace",
        config_path=config_path,
        packs_dir=tmp_path / "packs",
        campaigns_dir=tmp_path / "packs" / "campaigns",
        ui_theme_dir=tmp_path / "packs" / "ui_theme",
        references_dir=tmp_path / "references",
    )
    
    config = AppConfig(
        llm=LLMConfig(base_url="http://test:8080", model="test-model"),
        editor="nano",
        ui_theme="dark",
    )
    
    save_config(config, paths)
    
    assert config_path.exists()
    content = config_path.read_text()
    assert "http://test:8080" in content
    assert "test-model" in content
    assert "nano" in content


def test_is_llm_configured():
    """Test is_llm_configured checks for base_url presence."""
    # Test with base_url set
    config = AppConfig(llm=LLMConfig(base_url="http://localhost:8080"))
    assert is_llm_configured(config) is True
    
    # Test with base_url not set
    config = AppConfig(llm=LLMConfig())
    assert is_llm_configured(config) is False
    
    # Test with empty base_url
    config = AppConfig(llm=LLMConfig(base_url=""))
    assert is_llm_configured(config) is False
    
    # Test with whitespace-only base_url
    config = AppConfig(llm=LLMConfig(base_url="   "))
    assert is_llm_configured(config) is False