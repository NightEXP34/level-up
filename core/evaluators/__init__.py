"""Evaluator registry and public exports."""

from __future__ import annotations

from core.config import AppConfig
from core.evaluators.base import BaseEvaluator, EvaluationResult
from core.evaluators.code_runner import CodeRunnerEvaluator
from core.evaluators.rubric_llm import RubricLLMEvaluator
from core.evaluators.structured_check import StructuredCheckEvaluator
from core.schemas.campaign import StageSpec

__all__ = [
    "EvaluationResult",
    "BaseEvaluator",
    "CodeRunnerEvaluator",
    "StructuredCheckEvaluator",
    "RubricLLMEvaluator",
    "get_evaluator",
]


def get_evaluator(spec: StageSpec, config: AppConfig | None = None) -> BaseEvaluator:
    if spec.evaluator.type == "code_runner":
        return CodeRunnerEvaluator()
    if spec.evaluator.type == "structured_check":
        return StructuredCheckEvaluator()
    return RubricLLMEvaluator(config=config)