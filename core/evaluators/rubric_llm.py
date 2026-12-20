"""LLM-graded rubric evaluation with offline Self-Audit Mode fallback."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from core.config import AppConfig, get_paths, is_llm_configured, load_config
from core.evaluators.base import BaseEvaluator, EvaluationResult
from core.llm_client import LLMClientError, OpenAICompatClient
from core.schemas.campaign import StageSpec

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    match = _JSON_FENCE_RE.search(text)
    if match:
        parsed = json.loads(match.group(1))
        if isinstance(parsed, dict):
            return parsed
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("No JSON object found in grader response")


class RubricLLMEvaluator(BaseEvaluator):
    def __init__(
        self,
        config: AppConfig | None = None,
        client: OpenAICompatClient | None = None,
        grader_prompt_path: Path | None = None,
        fallback_self_audit: bool = True,
    ):
        self.config = config
        self.client = client
        self.grader_prompt_path = grader_prompt_path
        self.fallback_self_audit = fallback_self_audit

    def evaluate(
        self,
        stage_dir: Path,
        spec: StageSpec,
        workspace_dir: Path | None = None,
        submission_text: str | None = None,
        ground_truth_override: Path | None = None,
        prompt_override: str | None = None,
    ) -> EvaluationResult:
        stage_dir = Path(stage_dir)
        workspace = Path(workspace_dir) if workspace_dir else stage_dir / "starter"

        rubric_path = ground_truth_override or stage_dir / "ground_truth.md"
        rubric_text = (
            rubric_path.read_text(encoding="utf-8", errors="replace")
            if rubric_path.is_file()
            else ""
        )

        response_text, error = self._load_response(workspace, submission_text)
        if error:
            return EvaluationResult(passed=False, score=0.0, feedback=error)

        config = self.config or load_config()
        client = self.client
        if client is None and not is_llm_configured(config):
            return self._self_audit(
                rubric_text,
                "No LLM endpoint configured. Switched to Self-Audit Mode: "
                "compare your answer against the rubric below.",
            )
        if client is None:
            client = OpenAICompatClient(config.llm)

        system_prompt = prompt_override or self._load_grader_prompt()
        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    f"Stage: {spec.title} ({spec.id})\n\n"
                    f"Rubric / ground truth:\n{rubric_text}\n\n"
                    f"Learner response:\n{response_text}\n\n"
                    "Grade the response. Reply with a JSON object containing: "
                    "passed (bool), score (0.0-1.0), feedback (string), "
                    "red_flags_triggered (list of strings), "
                    "follow_up_probe (string or null)."
                ),
            },
        ]

        try:
            llm_response = client.chat(messages, temperature=0.0, json_mode=True)
            parsed = _extract_json(llm_response.content)
        except (LLMClientError, ValueError, json.JSONDecodeError) as exc:
            if self.fallback_self_audit:
                return self._self_audit(
                    rubric_text,
                    f"LLM grading unavailable ({exc}). Self-Audit Mode: "
                    "compare your answer against the rubric below.",
                )
            return EvaluationResult(
                passed=False, score=0.0, feedback=f"LLM grading failed: {exc}"
            )

        return self._build_result(parsed, rubric_text)

    def _build_result(self, parsed: dict[str, Any], rubric_text: str) -> EvaluationResult:
        try:
            score = float(parsed.get("score", 0.0))
        except (TypeError, ValueError):
            score = 0.0
        score = max(0.0, min(1.0, score))
        red_flags = [str(f) for f in (parsed.get("red_flags_triggered") or [])]
        passed = bool(parsed.get("passed", False))
        if red_flags:
            passed = False
        follow_up = parsed.get("follow_up_probe")
        return EvaluationResult(
            passed=passed,
            score=score,
            feedback=str(parsed.get("feedback", "")),
            details={"model_grade": True},
            red_flags_triggered=red_flags,
            follow_up_probe=str(follow_up) if follow_up else None,
            rubric_text=rubric_text,
        )

    def _self_audit(self, rubric_text: str, feedback: str) -> EvaluationResult:
        return EvaluationResult(
            passed=False,
            score=0.0,
            feedback=feedback,
            self_audit_required=True,
            rubric_text=rubric_text,
        )

    def _load_grader_prompt(self) -> str:
        path = self.grader_prompt_path or (get_paths().rules_dir / "GRADER_PROMPT.md")
        if path.is_file():
            return path.read_text(encoding="utf-8", errors="replace")
        return (
            "You are a strict grader. Reply with a JSON object only: "
            "passed, score, feedback, red_flags_triggered, follow_up_probe."
        )

    def _load_response(
        self, workspace: Path, submission_text: str | None
    ) -> tuple[str, str | None]:
        if submission_text is not None:
            return submission_text, None
        if workspace.is_dir():
            for path in sorted(workspace.iterdir()):
                if path.suffix in (".md", ".txt") and path.is_file():
                    return path.read_text(encoding="utf-8", errors="replace"), None
        return "", f"No response file (.md/.txt) found in {workspace}"