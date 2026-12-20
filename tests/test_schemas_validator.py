import pytest
from pathlib import Path
from core.schemas.validator import validate_campaign


def test_validate_campaign_ok():
    """Test that a valid campaign passes validation."""
    campaign_path = Path("packs/campaigns/systems-foundations-demo")
    result = validate_campaign(campaign_path, run_starter_check=True)
    assert result.ok is True
    assert len(result.errors) == 0


def test_missing_uncertainty_log(tmp_path):
    """Test that tier_3_base_only requires UNCERTAINTY_LOG.md."""
    # Create a minimal campaign structure without UNCERTAINTY_LOG.md
    campaign_dir = tmp_path / "test-campaign"
    campaign_dir.mkdir()
    
    # Create campaign.yaml with tier_3_base_only
    campaign_yaml = campaign_dir / "campaign.yaml"
    campaign_yaml.write_text("""
slug: test-campaign
title: Test Campaign
domain: test
grounding_tier: tier_3_base_only
description: Test campaign
tracks:
  - id: main
    name: Main Track
""")
    
    # Create stages directory with one stage
    stages_dir = campaign_dir / "stages"
    stages_dir.mkdir()
    stage_dir = stages_dir / "stage1"
    stage_dir.mkdir()
    
    # Create stage.yaml
    stage_yaml = stage_dir / "stage.yaml"
    stage_yaml.write_text("""
id: stage1
title: Test Stage
track: main
evaluator:
  type: code_runner
  entrypoint: test.py
""")
    
    # Create required files
    (stage_dir / "concept_card.md").write_text("# Concept")
    (stage_dir / "prompt.md").write_text("# Prompt")
    (stage_dir / "starter").mkdir()
    (stage_dir / "test.py").write_text("print('test')")
    
    result = validate_campaign(campaign_dir)
    assert result.ok is False
    assert any("UNCERTAINTY_LOG.md" in error.message for error in result.errors)


def test_missing_disclaimer_high_risk(tmp_path):
    """Test that high_risk + tier_3_base_only requires disclaimer."""
    campaign_dir = tmp_path / "test-campaign"
    campaign_dir.mkdir()
    
    campaign_yaml = campaign_dir / "campaign.yaml"
    campaign_yaml.write_text("""
slug: test-campaign
title: Test Campaign
domain: test
risk_level: high_risk
grounding_tier: tier_3_base_only
description: Test campaign
tracks:
  - id: main
    name: Main Track
""")
    
    stages_dir = campaign_dir / "stages"
    stages_dir.mkdir()
    stage_dir = stages_dir / "stage1"
    stage_dir.mkdir()
    
    stage_yaml = stage_dir / "stage.yaml"
    stage_yaml.write_text("""
id: stage1
title: Test Stage
track: main
evaluator:
  type: code_runner
  entrypoint: test.py
""")
    
    (stage_dir / "concept_card.md").write_text("# Concept")
    (stage_dir / "prompt.md").write_text("# Prompt")
    (stage_dir / "starter").mkdir()
    (stage_dir / "test.py").write_text("print('test')")
    (campaign_dir / "UNCERTAINTY_LOG.md").write_text("# Uncertainty")
    
    result = validate_campaign(campaign_dir)
    assert result.ok is False
    assert any("disclaimer" in error.message.lower() for error in result.errors)


def test_missing_visual_asset(tmp_path):
    """Test that missing visual assets are caught."""
    campaign_dir = tmp_path / "test-campaign"
    campaign_dir.mkdir()
    
    campaign_yaml = campaign_dir / "campaign.yaml"
    campaign_yaml.write_text("""
slug: test-campaign
title: Test Campaign
domain: test
grounding_tier: tier_3_base_only
description: Test campaign
tracks:
  - id: main
    name: Main Track
""")
    
    stages_dir = campaign_dir / "stages"
    stages_dir.mkdir()
    stage_dir = stages_dir / "stage1"
    stage_dir.mkdir()
    
    stage_yaml = stage_dir / "stage.yaml"
    stage_yaml.write_text("""
id: stage1
title: Test Stage
track: main
evaluator:
  type: code_runner
  entrypoint: test.py
visual_assets:
  - path: assets/missing.png
    caption: Missing asset
""")
    
    (stage_dir / "concept_card.md").write_text("# Concept")
    (stage_dir / "prompt.md").write_text("# Prompt")
    (stage_dir / "starter").mkdir()
    (stage_dir / "test.py").write_text("print('test')")
    (campaign_dir / "UNCERTAINTY_LOG.md").write_text("# Uncertainty")
    
    result = validate_campaign(campaign_dir)
    assert result.ok is False
    assert any("asset" in error.message.lower() for error in result.errors)


def test_path_traversal(tmp_path):
    """Test that path traversal attempts are rejected."""
    campaign_dir = tmp_path / "test-campaign"
    campaign_dir.mkdir()
    
    campaign_yaml = campaign_dir / "campaign.yaml"
    campaign_yaml.write_text("""
slug: test-campaign
title: Test Campaign
domain: test
grounding_tier: tier_3_base_only
description: Test campaign
tracks:
  - id: main
    name: Main Track
""")
    
    stages_dir = campaign_dir / "stages"
    stages_dir.mkdir()
    stage_dir = stages_dir / "stage1"
    stage_dir.mkdir()
    
    stage_yaml = stage_dir / "stage.yaml"
    stage_yaml.write_text("""
id: stage1
title: Test Stage
track: main
evaluator:
  type: code_runner
  entrypoint: ../outside.py
visual_assets:
  - path: ../outside.png
    caption: Traversal attempt
""")
    
    (stage_dir / "concept_card.md").write_text("# Concept")
    (stage_dir / "prompt.md").write_text("# Prompt")
    (stage_dir / "starter").mkdir()
    (campaign_dir / "UNCERTAINTY_LOG.md").write_text("# Uncertainty")
    
    result = validate_campaign(campaign_dir)
    assert result.ok is False
    assert any("escapes" in error.message.lower() for error in result.errors)


def test_cyclic_dag(tmp_path):
    """Test that cyclic dependencies are detected."""
    campaign_dir = tmp_path / "test-campaign"
    campaign_dir.mkdir()
    
    campaign_yaml = campaign_dir / "campaign.yaml"
    campaign_yaml.write_text("""
slug: test-campaign
title: Test Campaign
domain: test
grounding_tier: tier_3_base_only
description: Test campaign
tracks:
  - id: main
    name: Main Track
""")
    
    stages_dir = campaign_dir / "stages"
    stages_dir.mkdir()
    
    # Create stage a that depends on b
    stage_a = stages_dir / "a"
    stage_a.mkdir()
    stage_a_yaml = stage_a / "stage.yaml"
    stage_a_yaml.write_text("""
id: a
title: Stage A
track: main
prerequisites:
  - b
evaluator:
  type: code_runner
  entrypoint: test.py
""")
    (stage_a / "concept_card.md").write_text("# Concept")
    (stage_a / "prompt.md").write_text("# Prompt")
    (stage_a / "starter").mkdir()
    (stage_a / "test.py").write_text("print('test')")
    
    # Create stage b that depends on a (cycle)
    stage_b = stages_dir / "b"
    stage_b.mkdir()
    stage_b_yaml = stage_b / "stage.yaml"
    stage_b_yaml.write_text("""
id: b
title: Stage B
track: main
prerequisites:
  - a
evaluator:
  type: code_runner
  entrypoint: test.py
""")
    (stage_b / "concept_card.md").write_text("# Concept")
    (stage_b / "prompt.md").write_text("# Prompt")
    (stage_b / "starter").mkdir()
    (stage_b / "test.py").write_text("print('test')")
    
    (campaign_dir / "UNCERTAINTY_LOG.md").write_text("# Uncertainty")
    
    result = validate_campaign(campaign_dir)
    assert result.ok is False
    assert any("cycle" in error.message.lower() for error in result.errors)


def test_unknown_prerequisite(tmp_path):
    """Test that unknown prerequisites are caught."""
    campaign_dir = tmp_path / "test-campaign"
    campaign_dir.mkdir()
    
    campaign_yaml = campaign_dir / "campaign.yaml"
    campaign_yaml.write_text("""
slug: test-campaign
title: Test Campaign
domain: test
grounding_tier: tier_3_base_only
description: Test campaign
tracks:
  - id: main
    name: Main Track
""")
    
    stages_dir = campaign_dir / "stages"
    stages_dir.mkdir()
    stage_dir = stages_dir / "stage1"
    stage_dir.mkdir()
    
    stage_yaml = stage_dir / "stage.yaml"
    stage_yaml.write_text("""
id: stage1
title: Test Stage
track: main
prerequisites:
  - nonexistent
evaluator:
  type: code_runner
  entrypoint: test.py
""")
    
    (stage_dir / "concept_card.md").write_text("# Concept")
    (stage_dir / "prompt.md").write_text("# Prompt")
    (stage_dir / "starter").mkdir()
    (stage_dir / "test.py").write_text("print('test')")
    (campaign_dir / "UNCERTAINTY_LOG.md").write_text("# Uncertainty")
    
    result = validate_campaign(campaign_dir)
    assert result.ok is False
    assert any("prerequisite" in error.message.lower() for error in result.errors)


def test_starter_code_passes_check(tmp_path):
    """Test that starter code that passes run_starter_check is flagged."""
    campaign_dir = tmp_path / "test-campaign"
    campaign_dir.mkdir()
    
    campaign_yaml = campaign_dir / "campaign.yaml"
    campaign_yaml.write_text("""
slug: test-campaign
title: Test Campaign
domain: test
grounding_tier: tier_3_base_only
description: Test campaign
tracks:
  - id: main
    name: Main Track
""")
    
    stages_dir = campaign_dir / "stages"
    stages_dir.mkdir()
    stage_dir = stages_dir / "stage1"
    stage_dir.mkdir()
    
    stage_yaml = stage_dir / "stage.yaml"
    stage_yaml.write_text("""
id: stage1
title: Test Stage
track: main
evaluator:
  type: code_runner
  entrypoint: tests/test_solution.py
""")
    
    (stage_dir / "concept_card.md").write_text("# Concept")
    (stage_dir / "prompt.md").write_text("# Prompt")
    
    # Create starter directory with code that will pass
    starter_dir = stage_dir / "starter"
    starter_dir.mkdir()
    (starter_dir / "solution.py").write_text("print('success')")
    
    # Create tests directory
    tests_dir = stage_dir / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_solution.py").write_text("""
def test_success():
    assert True
""")
    
    (campaign_dir / "UNCERTAINTY_LOG.md").write_text("# Uncertainty")
    
    result = validate_campaign(campaign_dir, run_starter_check=True)
    assert result.ok is False
    assert any("self-test gate failed" in error.message.lower() for error in result.errors)