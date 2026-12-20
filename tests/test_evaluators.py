import pytest
import json
import httpx
from pathlib import Path
from core.evaluators.code_runner import CodeRunnerEvaluator
from core.evaluators.structured_check import StructuredCheckEvaluator
from core.evaluators.rubric_llm import RubricLLMEvaluator
from core.schemas.campaign import StageSpec, EvaluatorSpec
from core.config import AppConfig, LLMConfig
from core.llm_client import OpenAICompatClient


def test_code_runner_pass(tmp_path):
    """Test CodeRunnerEvaluator with passing code."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    starter_dir = stage_dir / "starter"
    starter_dir.mkdir()
    tests_dir = stage_dir / "tests"
    tests_dir.mkdir()
    
    # Create a simple passing script
    (starter_dir / "solution.py").write_text("print('success')")
    (tests_dir / "test_solution.py").write_text("""
def test_success():
    assert True
""")
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="code_runner", entrypoint="solution.py")
    )
    
    evaluator = CodeRunnerEvaluator()
    result = evaluator.evaluate(stage_dir, spec)
    
    assert result.passed is True
    assert result.score == 1.0


def test_code_runner_fail(tmp_path):
    """Test CodeRunnerEvaluator with failing code."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    starter_dir = stage_dir / "starter"
    starter_dir.mkdir()
    tests_dir = stage_dir / "tests"
    tests_dir.mkdir()
    
    # Create a failing script
    (starter_dir / "solution.py").write_text("raise ValueError('fail')")
    (tests_dir / "test_solution.py").write_text("""
def test_fail():
    assert False
""")
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="code_runner", entrypoint="solution.py")
    )
    
    evaluator = CodeRunnerEvaluator()
    result = evaluator.evaluate(stage_dir, spec)
    
    assert result.passed is False
    assert result.score == 0.0


def test_code_runner_timeout(tmp_path):
    """Test CodeRunnerEvaluator timeout handling."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    starter_dir = stage_dir / "starter"
    starter_dir.mkdir()
    
    # Create a script that will timeout
    (starter_dir / "slow.py").write_text("import time; time.sleep(10)")
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(
            type="code_runner", 
            entrypoint="slow.py",
            timeout_seconds=1
        )
    )
    
    evaluator = CodeRunnerEvaluator()
    result = evaluator.evaluate(stage_dir, spec)
    
    assert result.passed is False
    assert result.score == 0.0
    assert "timed out" in result.feedback.lower()


def test_code_runner_non_mutation(tmp_path):
    """Test that CodeRunnerEvaluator does not mutate the workspace directory."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    starter_dir = stage_dir / "starter"
    starter_dir.mkdir()
    
    # Create a script that tries to write to the workspace
    (starter_dir / "writer.py").write_text("""
import os
workspace = os.environ.get('LEVEL_UP_WORKSPACE', '.')
with open(os.path.join(workspace, 'output.txt'), 'w') as f:
    f.write('modified')
""")
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="code_runner", entrypoint="writer.py")
    )
    
    evaluator = CodeRunnerEvaluator()
    result = evaluator.evaluate(stage_dir, spec)
    
    # Check that original workspace was not modified
    assert not (starter_dir / "output.txt").exists()


def test_structured_check_numeric_tolerance(tmp_path):
    """Test StructuredCheckEvaluator with numeric absolute and relative tolerance."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    
    # Create answer key
    key_path = stage_dir / "key.yaml"
    key_path.write_text("""
checks:
  - type: numeric
    field: value1
    expected: 10.0
    tolerance: 0.5
  - type: numeric
    field: value2
    expected: 100.0
    rel_tolerance: 0.1
""")
    
    # Create submission
    submission = {
        "value1": 10.3,
        "value2": 105.0
    }
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="structured_check", entrypoint="key.yaml")
    )
    
    evaluator = StructuredCheckEvaluator()
    result = evaluator.evaluate(
        stage_dir, 
        spec,
        submission_text=json.dumps(submission)
    )
    
    assert result.passed is True
    assert result.score == 1.0


def test_structured_check_exact(tmp_path):
    """Test StructuredCheckEvaluator with exact match."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    
    key_path = stage_dir / "key.yaml"
    key_path.write_text("""
checks:
  - type: exact
    field: name
    expected: "John Doe"
""")
    
    submission = {"name": "John Doe"}
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="structured_check", entrypoint="key.yaml")
    )
    
    evaluator = StructuredCheckEvaluator()
    result = evaluator.evaluate(
        stage_dir,
        spec,
        submission_text=json.dumps(submission)
    )
    
    assert result.passed is True


def test_structured_check_keywords(tmp_path):
    """Test StructuredCheckEvaluator with keywords_all and keywords_any."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    
    key_path = stage_dir / "key.yaml"
    key_path.write_text("""
checks:
  - type: keywords
    field: description
    keywords_all:
      - python
      - code
  - type: keywords
    field: tags
    keywords_any:
      - beginner
      - advanced
""")
    
    submission = {
        "description": "This is a python code example",
        "tags": "beginner tutorial"
    }
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="structured_check", entrypoint="key.yaml")
    )
    
    evaluator = StructuredCheckEvaluator()
    result = evaluator.evaluate(
        stage_dir,
        spec,
        submission_text=json.dumps(submission)
    )
    
    assert result.passed is True


def test_structured_check_ordered_steps(tmp_path):
    """Test StructuredCheckEvaluator with ordered_steps."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    
    key_path = stage_dir / "key.yaml"
    key_path.write_text("""
checks:
  - type: ordered_steps
    field: steps
    expected:
      - "Step 1"
      - "Step 2"
      - "Step 3"
""")
    
    submission = {"steps": ["Step 1", "Step 2", "Step 3"]}
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="structured_check", entrypoint="key.yaml")
    )
    
    evaluator = StructuredCheckEvaluator()
    result = evaluator.evaluate(
        stage_dir,
        spec,
        submission_text=json.dumps(submission)
    )
    
    assert result.passed is True


def test_structured_check_mapping(tmp_path):
    """Test StructuredCheckEvaluator with mapping."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    
    key_path = stage_dir / "key.yaml"
    key_path.write_text("""
checks:
  - type: mapping
    field: config
    expected:
      setting1: value1
      setting2: value2
""")
    
    submission = {
        "config": {
            "setting1": "value1",
            "setting2": "value2"
        }
    }
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="structured_check", entrypoint="key.yaml")
    )
    
    evaluator = StructuredCheckEvaluator()
    result = evaluator.evaluate(
        stage_dir,
        spec,
        submission_text=json.dumps(submission)
    )
    
    assert result.passed is True


def test_structured_check_partial_score(tmp_path):
    """Test StructuredCheckEvaluator partial score on failure."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    
    key_path = stage_dir / "key.yaml"
    key_path.write_text("""
checks:
  - type: exact
    field: correct
    expected: "yes"
  - type: exact
    field: wrong
    expected: "correct"
""")
    
    submission = {"correct": "yes", "wrong": "incorrect"}
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="structured_check", entrypoint="key.yaml")
    )
    
    evaluator = StructuredCheckEvaluator()
    result = evaluator.evaluate(
        stage_dir,
        spec,
        submission_text=json.dumps(submission)
    )
    
    assert result.passed is False
    assert result.score == 0.5  # 1 out of 2 checks passed


def test_rubric_llm_mocked_pass(tmp_path):
    """Test RubricLLMEvaluator with mocked HTTP response (plain JSON pass)."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    starter_dir = stage_dir / "starter"
    starter_dir.mkdir()
    
    # Create response file
    (starter_dir / "response.md").write_text("This is my answer.")
    
    # Create ground truth
    (stage_dir / "ground_truth.md").write_text("# Ground Truth\nExpected answer here.")
    
    # Mock the HTTP transport
    def mock_handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "passed": True,
                            "score": 0.9,
                            "feedback": "Good answer",
                            "red_flags_triggered": [],
                            "follow_up_probe": None
                        })
                    }
                }]
            }
        )
    
    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.Client(transport=transport)
    
    config = AppConfig(llm=LLMConfig(
        base_url="http://mock:8080",
        model="test-model"
    ))
    
    client = OpenAICompatClient(config.llm, http_client=http_client)
    evaluator = RubricLLMEvaluator(config=config, client=client)
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="rubric_llm")
    )
    
    result = evaluator.evaluate(stage_dir, spec)
    
    assert result.passed is True
    assert result.score == 0.9
    assert "Good answer" in result.feedback


def test_rubric_llm_fenced_json_with_follow_up(tmp_path):
    """Test RubricLLMEvaluator with fenced JSON and follow_up_probe."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    starter_dir = stage_dir / "starter"
    starter_dir.mkdir()
    
    (starter_dir / "response.md").write_text("My answer.")
    (stage_dir / "ground_truth.md").write_text("# Ground Truth\nAnswer.")
    
    def mock_handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [{
                    "message": {
                        "content": """```json
{
  "passed": true,
  "score": 0.8,
  "feedback": "Partial credit",
  "red_flags_triggered": [],
  "follow_up_probe": "Can you explain more?"
}
```"""
                    }
                }]
            }
        )
    
    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.Client(transport=transport)
    
    config = AppConfig(llm=LLMConfig(
        base_url="http://mock:8080",
        model="test-model"
    ))
    
    client = OpenAICompatClient(config.llm, http_client=http_client)
    evaluator = RubricLLMEvaluator(config=config, client=client)
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="rubric_llm")
    )
    
    result = evaluator.evaluate(stage_dir, spec)
    
    assert result.passed is True
    assert result.follow_up_probe == "Can you explain more?"


def test_rubric_llm_red_flags_force_fail(tmp_path):
    """Test that red_flags_triggered forces passed=False."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    starter_dir = stage_dir / "starter"
    starter_dir.mkdir()
    
    (starter_dir / "response.md").write_text("Bad answer.")
    (stage_dir / "ground_truth.md").write_text("# Ground Truth\nAnswer.")
    
    def mock_handler(request):
        return httpx.Response(
            200,
            json={
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "passed": True,
                            "score": 0.7,
                            "feedback": "Some issues",
                            "red_flags_triggered": ["safety concern"],
                            "follow_up_probe": None
                        })
                    }
                }]
            }
        )
    
    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.Client(transport=transport)
    
    config = AppConfig(llm=LLMConfig(
        base_url="http://mock:8080",
        model="test-model"
    ))
    
    client = OpenAICompatClient(config.llm, http_client=http_client)
    evaluator = RubricLLMEvaluator(config=config, client=client)
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="rubric_llm")
    )
    
    result = evaluator.evaluate(stage_dir, spec)
    
    # Even though passed=True in JSON, red_flags should force it to False
    assert result.passed is False
    assert "safety concern" in result.red_flags_triggered


def test_rubric_llm_offline_fallback_unconfigured(tmp_path):
    """Test offline Self-Audit fallback when LLM is not configured."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    starter_dir = stage_dir / "starter"
    starter_dir.mkdir()
    
    (starter_dir / "response.md").write_text("My answer.")
    (stage_dir / "ground_truth.md").write_text("# Ground Truth\nAnswer.")
    
    # Config without LLM base_url
    config = AppConfig(llm=LLMConfig())
    
    evaluator = RubricLLMEvaluator(config=config)
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="rubric_llm")
    )
    
    result = evaluator.evaluate(stage_dir, spec)
    
    assert result.passed is False
    assert result.self_audit_required is True
    assert "Self-Audit Mode" in result.feedback


def test_rubric_llm_offline_fallback_http_error(tmp_path):
    """Test offline Self-Audit fallback on HTTP 500 error."""
    stage_dir = tmp_path / "stage"
    stage_dir.mkdir()
    starter_dir = stage_dir / "starter"
    starter_dir.mkdir()
    
    (starter_dir / "response.md").write_text("My answer.")
    (stage_dir / "ground_truth.md").write_text("# Ground Truth\nAnswer.")
    
    def mock_handler(request):
        return httpx.Response(500, text="Internal Server Error")
    
    transport = httpx.MockTransport(mock_handler)
    http_client = httpx.Client(transport=transport)
    
    config = AppConfig(llm=LLMConfig(
        base_url="http://mock:8080",
        model="test-model"
    ))
    
    client = OpenAICompatClient(config.llm, http_client=http_client)
    evaluator = RubricLLMEvaluator(config=config, client=client)
    
    spec = StageSpec(
        id="test",
        title="Test",
        track="main",
        evaluator=EvaluatorSpec(type="rubric_llm")
    )
    
    result = evaluator.evaluate(stage_dir, spec)
    
    assert result.passed is False
    assert result.self_audit_required is True
    assert "Self-Audit Mode" in result.feedback