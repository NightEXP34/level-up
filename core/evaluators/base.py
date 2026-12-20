"""Shared result model and evaluator interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from core.schemas.campaign import StageSpec


class EvaluationResult(BaseModel):
    passed: bool
    score: float = Field(default=0.0, ge=0.0, le=1.0)
    feedback: str
    details: dict[str, Any] = Field(default_factory=dict)
    red_flags_triggered: list[str] = Field(default_factory=list)
    follow_up_probe: str | None = None
    self_audit_required: bool = False
    rubric_text: str | None = None


class BaseEvaluator(ABC):
    @abstractmethod
    def evaluate(
        self,
        stage_dir: Path,
        spec: StageSpec,
        workspace_dir: Path | None = None,
        submission_text: str | None = None,
    ) -> EvaluationResult:
        """Run the evaluation. workspace_dir defaults to stage_dir / "starter"."""