"""Structural, asset, DAG, and self-test-gate validation for campaigns."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml
from pydantic import ValidationError

from core.schemas.campaign import CAMPAIGN_YAML, STAGE_YAML, CampaignSpec, StageSpec

GROUND_TRUTH_REQUIRED_SECTIONS = ("Core Concepts Required", "Red Flags")


@dataclass
class ValidationIssue:
    severity: Literal["error", "warning"]
    path: str
    message: str


@dataclass
class CampaignValidationResult:
    slug: str
    campaign_dir: Path
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "warning"]


def _error(path: str, message: str) -> ValidationIssue:
    return ValidationIssue(severity="error", path=path, message=message)


def _warning(path: str, message: str) -> ValidationIssue:
    return ValidationIssue(severity="warning", path=path, message=message)


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _is_nonempty_file(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def _ground_truth_has_sections(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    missing = []
    for section in GROUND_TRUTH_REQUIRED_SECTIONS:
        present = any(
            line.strip().lstrip("#").strip().startswith(section)
            for line in text.splitlines()
            if line.strip().startswith("#")
        ) or section in text
        if not present:
            missing.append(section)
    return missing


def _validate_dag(
    stage_specs: dict[str, StageSpec], issues: list[ValidationIssue]
) -> None:
    for stage_id, spec in stage_specs.items():
        for prereq in spec.prerequisites:
            if prereq == stage_id:
                issues.append(
                    _error(f"stages/{stage_id}", f"stage '{stage_id}' lists itself as a prerequisite")
                )
            elif prereq not in stage_specs:
                issues.append(
                    _error(
                        f"stages/{stage_id}",
                        f"prerequisite '{prereq}' does not match any stage id",
                    )
                )

    # Kahn's algorithm over known prerequisites only.
    indegree = {sid: 0 for sid in stage_specs}
    dependents: dict[str, list[str]] = {sid: [] for sid in stage_specs}
    for sid, spec in stage_specs.items():
        for prereq in spec.prerequisites:
            if prereq in stage_specs and prereq != sid:
                indegree[sid] += 1
                dependents[prereq].append(sid)

    queue = sorted(sid for sid, deg in indegree.items() if deg == 0)
    visited = 0
    while queue:
        current = queue.pop(0)
        visited += 1
        for dependent in dependents[current]:
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                queue.append(dependent)
        queue.sort()

    if visited != len(stage_specs):
        cyclic = sorted(sid for sid, deg in indegree.items() if deg > 0)
        issues.append(
            _error("stages", f"prerequisite graph contains a cycle involving: {', '.join(cyclic)}")
        )


def _run_starter_check(stage_dir: Path, spec: StageSpec, issues: list[ValidationIssue]) -> None:
    entrypoint = spec.evaluator.entrypoint
    if entrypoint is None:
        return
    entry = stage_dir / entrypoint
    if not entry.is_file():
        return
    try:
        if spec.evaluator.type == "code_runner":
            from core.evaluators.code_runner import CodeRunnerEvaluator

            evaluator = CodeRunnerEvaluator()
        elif spec.evaluator.type == "structured_check":
            from core.evaluators.structured_check import StructuredCheckEvaluator

            evaluator = StructuredCheckEvaluator()
        else:
            return
    except ImportError:
        issues.append(
            _warning(
                f"stages/{spec.id}",
                "evaluator module not available; skipped starter self-test check",
            )
        )
        return

    try:
        result = evaluator.evaluate(stage_dir=stage_dir, spec=spec)
    except Exception as exc:  # evaluator crash still means "not passing"
        issues.append(
            _warning(
                f"stages/{spec.id}",
                f"starter self-test check could not run cleanly: {exc}",
            )
        )
        return

    passed = getattr(result, "passed", result if isinstance(result, bool) else None)
    if passed:
        issues.append(
            _error(
                f"stages/{spec.id}",
                "self-test gate failed: unmodified starter/ unexpectedly passes verification",
            )
        )


def validate_campaign(
    campaign_dir: Path, run_starter_check: bool = False
) -> CampaignValidationResult:
    campaign_dir = Path(campaign_dir).resolve()
    issues: list[ValidationIssue] = []
    slug = campaign_dir.name

    campaign_yaml_path = campaign_dir / CAMPAIGN_YAML
    if not campaign_yaml_path.is_file():
        issues.append(_error(CAMPAIGN_YAML, "campaign.yaml is missing"))
        return CampaignValidationResult(slug=slug, campaign_dir=campaign_dir, issues=issues)

    try:
        raw = yaml.safe_load(campaign_yaml_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        issues.append(_error(CAMPAIGN_YAML, f"invalid YAML: {exc}"))
        return CampaignValidationResult(slug=slug, campaign_dir=campaign_dir, issues=issues)

    try:
        spec = CampaignSpec.model_validate(raw)
    except ValidationError as exc:
        for err in exc.errors():
            loc = "/".join(str(part) for part in err["loc"]) or CAMPAIGN_YAML
            issues.append(_error(loc, err["msg"]))
        return CampaignValidationResult(slug=slug, campaign_dir=campaign_dir, issues=issues)

    if spec.slug != campaign_dir.name:
        issues.append(
            _error(
                CAMPAIGN_YAML,
                f"slug '{spec.slug}' does not match campaign directory name '{campaign_dir.name}'",
            )
        )

    if spec.grounding_tier == "tier_3_base_only":
        uncertainty_log = campaign_dir / "UNCERTAINTY_LOG.md"
        if not _is_nonempty_file(uncertainty_log):
            issues.append(
                _error(
                    "UNCERTAINTY_LOG.md",
                    "tier_3_base_only campaigns require a non-empty UNCERTAINTY_LOG.md",
                )
            )

    if spec.risk_level == "high_risk" and spec.grounding_tier == "tier_3_base_only":
        if not (spec.disclaimer and spec.disclaimer.strip()):
            issues.append(
                _error(
                    CAMPAIGN_YAML,
                    "high_risk tier_3_base_only campaigns require a non-empty disclaimer",
                )
            )

    stages_root = campaign_dir / "stages"
    if not stages_root.is_dir():
        issues.append(_error("stages", "stages/ directory is missing"))
        return CampaignValidationResult(slug=slug, campaign_dir=campaign_dir, issues=issues)

    stage_dirs = sorted(p for p in stages_root.iterdir() if p.is_dir())
    if not stage_dirs:
        issues.append(_error("stages", "campaign contains no stages"))
        return CampaignValidationResult(slug=slug, campaign_dir=campaign_dir, issues=issues)

    track_ids = {track.id for track in spec.tracks}
    stage_specs: dict[str, StageSpec] = {}

    for stage_dir in stage_dirs:
        rel = f"stages/{stage_dir.name}"
        stage_yaml_path = stage_dir / STAGE_YAML
        if not stage_yaml_path.is_file():
            issues.append(_error(rel, f"{STAGE_YAML} is missing"))
            continue
        try:
            stage_raw = yaml.safe_load(stage_yaml_path.read_text(encoding="utf-8"))
            stage_spec = StageSpec.model_validate(stage_raw)
        except (yaml.YAMLError, ValidationError) as exc:
            issues.append(_error(rel, f"invalid {STAGE_YAML}: {exc}"))
            continue

        if stage_spec.id != stage_dir.name:
            issues.append(
                _error(rel, f"stage id '{stage_spec.id}' does not match directory name '{stage_dir.name}'")
            )
        if stage_spec.id in stage_specs:
            issues.append(_error(rel, f"duplicate stage id '{stage_spec.id}'"))
        stage_specs[stage_spec.id] = stage_spec

        if stage_spec.track not in track_ids:
            issues.append(
                _error(rel, f"track '{stage_spec.track}' is not defined in {CAMPAIGN_YAML}")
            )

        for filename in ("concept_card.md", "prompt.md"):
            file_path = stage_dir / filename
            if not _is_nonempty_file(file_path):
                issues.append(_error(f"{rel}/{filename}", "file is missing or empty"))

        if not (stage_dir / "starter").is_dir():
            issues.append(_error(f"{rel}/starter", "starter/ directory is missing"))

        entrypoint = stage_spec.evaluator.entrypoint
        if stage_spec.evaluator.type in ("code_runner", "structured_check"):
            if not entrypoint:
                issues.append(
                    _error(rel, f"{stage_spec.evaluator.type} evaluator requires an entrypoint")
                )
            else:
                entry = (stage_dir / entrypoint).resolve()
                if not _is_relative_to(entry, stage_dir.resolve()):
                    issues.append(
                        _error(rel, f"evaluator entrypoint '{entrypoint}' escapes the stage directory")
                    )
                elif not entry.is_file():
                    issues.append(
                        _error(rel, f"evaluator entrypoint '{entrypoint}' does not exist")
                    )

        needs_ground_truth = (
            stage_spec.evaluator.type == "rubric_llm" or stage_spec.boss_gate.enabled
        )
        if needs_ground_truth:
            gt_rel = stage_spec.boss_gate.ground_truth if stage_spec.boss_gate.enabled else "ground_truth.md"
            gt_path = (stage_dir / gt_rel).resolve()
            if not _is_relative_to(gt_path, stage_dir.resolve()):
                issues.append(_error(rel, f"ground truth path '{gt_rel}' escapes the stage directory"))
            elif not _is_nonempty_file(gt_path):
                issues.append(_error(f"{rel}/{gt_rel}", "ground truth file is missing or empty"))
            else:
                missing_sections = _ground_truth_has_sections(gt_path)
                if missing_sections:
                    issues.append(
                        _error(
                            f"{rel}/{gt_rel}",
                            "ground truth is missing required sections: "
                            + ", ".join(missing_sections),
                        )
                    )

        for asset in stage_spec.visual_assets:
            asset_path = (campaign_dir / asset.path).resolve()
            if not _is_relative_to(asset_path, campaign_dir):
                issues.append(
                    _error(f"{rel}/visual_assets", f"asset path '{asset.path}' escapes the campaign directory")
                )
            elif not asset_path.is_file():
                issues.append(
                    _error(f"{rel}/visual_assets", f"asset '{asset.path}' does not exist")
                )

        if run_starter_check and stage_spec.evaluator.type in ("code_runner", "structured_check"):
            _run_starter_check(stage_dir, stage_spec, issues)

    _validate_dag(stage_specs, issues)
    return CampaignValidationResult(slug=slug, campaign_dir=campaign_dir, issues=issues)


def validate_all_campaigns(
    campaigns_dir: Path, run_starter_check: bool = False
) -> list[CampaignValidationResult]:
    results = []
    for campaign_dir in sorted(p for p in Path(campaigns_dir).iterdir() if p.is_dir()):
        if (campaign_dir / CAMPAIGN_YAML).is_file():
            results.append(validate_campaign(campaign_dir, run_starter_check=run_starter_check))
    return results