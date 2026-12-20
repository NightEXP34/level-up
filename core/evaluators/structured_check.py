"""Rule-based checks of a structured submission against an answer key."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from core.evaluators.base import BaseEvaluator, EvaluationResult
from core.schemas.campaign import StageSpec

SUBMISSION_SUFFIXES = (".yaml", ".yml", ".json")


def _load_structured(path: Path) -> Any:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return json.loads(text)
    return yaml.safe_load(text)


def _parse_structured_text(text: str) -> Any:
    stripped = text.strip()
    if stripped.startswith("{") or stripped.startswith("["):
        return json.loads(stripped)
    return yaml.safe_load(text)


def _resolve_field(data: Any, field: str) -> tuple[bool, Any]:
    current = data
    for part in field.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return False, None
    return True, current


def _norm(value: Any, case_sensitive: bool) -> str:
    text = str(value)
    return text if case_sensitive else text.lower()


def _run_check(check: dict[str, Any], submission: Any) -> tuple[bool, str]:
    check_type = check.get("type")
    field = check.get("field", "")
    case_sensitive = bool(check.get("case_sensitive", False))

    found, value = _resolve_field(submission, field)

    if check_type == "numeric":
        if not found or not isinstance(value, (int, float)) or isinstance(value, bool):
            return False, f"numeric '{field}': missing or not a number"
        expected = float(check["expected"])
        tolerance = float(check.get("tolerance", 0.0))
        rel_tolerance = check.get("rel_tolerance")
        ok = abs(float(value) - expected) <= tolerance
        if not ok and rel_tolerance is not None:
            ok = abs(float(value) - expected) <= abs(expected) * float(rel_tolerance)
        if ok:
            return True, f"numeric '{field}': {value} matches {expected}"
        return False, f"numeric '{field}': got {value}, expected {expected}"

    if check_type == "exact":
        if not found:
            return False, f"exact '{field}': missing"
        expected = check["expected"]
        if _norm(value, case_sensitive) == _norm(expected, case_sensitive):
            return True, f"exact '{field}': matches"
        return False, f"exact '{field}': got {value!r}, expected {expected!r}"

    if check_type == "keywords":
        if not found:
            return False, f"keywords '{field}': missing"
        text = _norm(value, case_sensitive)
        keywords_all = check.get("keywords_all") or []
        keywords_any = check.get("keywords_any") or []
        missing = [
            kw for kw in keywords_all if _norm(kw, case_sensitive) not in text
        ]
        if keywords_all and missing:
            return False, f"keywords '{field}': missing {', '.join(missing)}"
        if keywords_any and not any(
            _norm(kw, case_sensitive) in text for kw in keywords_any
        ):
            return False, f"keywords '{field}': none of {', '.join(keywords_any)} found"
        if not keywords_all and not keywords_any:
            return False, f"keywords '{field}': no keywords_all or keywords_any given"
        return True, f"keywords '{field}': ok"

    if check_type == "ordered_steps":
        if not found or not isinstance(value, list):
            return False, f"ordered_steps '{field}': missing or not a list"
        expected = [str(s) for s in check["expected"]]
        actual = [str(s) for s in value]
        if len(actual) != len(expected) or any(
            _norm(a, case_sensitive) != _norm(e, case_sensitive)
            for a, e in zip(actual, expected)
        ):
            return False, (
                f"ordered_steps '{field}': got {actual}, expected {expected}"
            )
        return True, f"ordered_steps '{field}': order matches"

    if check_type == "mapping":
        if not found or not isinstance(value, dict):
            return False, f"mapping '{field}': missing or not a mapping"
        expected = check["expected"]
        mismatches = []
        for key, exp_val in expected.items():
            if key not in value:
                mismatches.append(f"{key}: missing")
                continue
            if _norm(value[key], case_sensitive) != _norm(exp_val, case_sensitive):
                mismatches.append(f"{key}: got {value[key]!r}, expected {exp_val!r}")
        if mismatches:
            return False, f"mapping '{field}': " + "; ".join(mismatches)
        return True, f"mapping '{field}': ok"

    return False, f"unknown check type '{check_type}'"


class StructuredCheckEvaluator(BaseEvaluator):
    def evaluate(
        self,
        stage_dir: Path,
        spec: StageSpec,
        workspace_dir: Path | None = None,
        submission_text: str | None = None,
    ) -> EvaluationResult:
        stage_dir = Path(stage_dir)
        workspace = Path(workspace_dir) if workspace_dir else stage_dir / "starter"

        key_path = stage_dir / (spec.evaluator.entrypoint or "")
        if not key_path.is_file():
            return EvaluationResult(
                passed=False,
                score=0.0,
                feedback=f"Answer key not found: {key_path}",
            )
        try:
            key_data = _load_structured(key_path)
        except (yaml.YAMLError, json.JSONDecodeError) as exc:
            return EvaluationResult(
                passed=False, score=0.0, feedback=f"Invalid answer key {key_path}: {exc}"
            )
        checks = (key_data or {}).get("checks") or []

        submission, error = self._load_submission(workspace, spec, submission_text)
        if error:
            return EvaluationResult(passed=False, score=0.0, feedback=error)

        results: list[dict[str, Any]] = []
        lines: list[str] = []
        passed_count = 0
        for check in checks:
            ok, message = _run_check(check, submission)
            passed_count += int(ok)
            results.append({"check": check, "passed": ok, "message": message})
            lines.append(("PASS " if ok else "FAIL ") + message)

        score = passed_count / len(checks) if checks else 0.0
        passed = bool(checks) and passed_count == len(checks)
        return EvaluationResult(
            passed=passed,
            score=score,
            feedback="\n".join(lines) if lines else "No checks defined in answer key.",
            details={"checks": results, "passed_count": passed_count, "total": len(checks)},
        )

    def _load_submission(
        self, workspace: Path, spec: StageSpec, submission_text: str | None
    ) -> tuple[Any, str | None]:
        if submission_text is not None:
            try:
                return _parse_structured_text(submission_text), None
            except (yaml.YAMLError, json.JSONDecodeError) as exc:
                return None, f"Submission is not valid YAML/JSON: {exc}"

        extra_name = spec.evaluator.extra.get("submission_file")
        if extra_name:
            candidate = workspace / extra_name
            if candidate.is_file():
                try:
                    return _load_structured(candidate), None
                except (yaml.YAMLError, json.JSONDecodeError) as exc:
                    return None, f"Submission {candidate} is not valid YAML/JSON: {exc}"
            return None, f"Submission file not found: {candidate}"

        if workspace.is_dir():
            for path in sorted(workspace.iterdir()):
                if path.suffix in SUBMISSION_SUFFIXES and path.is_file():
                    try:
                        return _load_structured(path), None
                    except (yaml.YAMLError, json.JSONDecodeError) as exc:
                        return None, f"Submission {path} is not valid YAML/JSON: {exc}"
        return None, f"No submission file found in {workspace}"