"""Pydantic v2 schemas for campaign.yaml / stage.yaml plus on-disk loaders."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

CAMPAIGN_YAML = "campaign.yaml"
STAGE_YAML = "stage.yaml"


class TrackSpec(BaseModel):
    id: str
    name: str


class CampaignSpec(BaseModel):
    slug: str
    title: str
    domain: str
    risk_level: Literal["standard", "high_risk"] = "standard"
    grounding_tier: Literal["tier_1_web", "tier_2_local_docs", "tier_3_base_only"]
    version: str = "1.0.0"
    description: str
    tracks: list[TrackSpec]
    sources: list[str] = Field(default_factory=list)
    disclaimer: str | None = None
    quest_type: Literal["main", "side", "demo"] = "main"
    language: str = "en"
    ui_pack: str | None = None


class EvaluatorSpec(BaseModel):
    type: Literal["code_runner", "structured_check", "rubric_llm"]
    entrypoint: str | None = None
    timeout_seconds: int = 15
    extra: dict[str, Any] = Field(default_factory=dict)


class VisualAssetSpec(BaseModel):
    path: str
    caption: str = ""


class HintLadderSpec(BaseModel):
    tier_1: str = ""
    tier_2: str = ""
    tier_3: str = ""


class BossGateSpec(BaseModel):
    enabled: bool = False
    prompt: str = ""
    ground_truth: str = "ground_truth.md"


class StageSpec(BaseModel):
    id: str
    title: str
    track: str
    prerequisites: list[str] = Field(default_factory=list)
    concepts: list[str] = Field(default_factory=list)
    difficulty: int = Field(default=1, ge=1, le=5)
    xp_reward: int = Field(default=100, ge=0)
    confidence: Literal["high", "medium", "low"] = "high"
    evaluator: EvaluatorSpec
    visual_assets: list[VisualAssetSpec] = Field(default_factory=list)
    hints: HintLadderSpec = Field(default_factory=HintLadderSpec)
    boss_gate: BossGateSpec = Field(default_factory=BossGateSpec)


@dataclass
class LoadedStage:
    spec: StageSpec
    stage_dir: Path
    concept_card_path: Path
    prompt_path: Path
    starter_dir: Path
    tests_dir: Path
    ground_truth_path: Path

    @property
    def id(self) -> str:
        return self.spec.id


@dataclass
class LoadedCampaign:
    spec: CampaignSpec
    campaign_dir: Path
    stages: dict[str, LoadedStage] = field(default_factory=dict)

    def ordered_stages(self) -> list[LoadedStage]:
        """Topological order over prerequisites; ties broken by stage id."""
        by_id = self.stages
        indegree: dict[str, int] = {sid: 0 for sid in by_id}
        dependents: dict[str, list[str]] = {sid: [] for sid in by_id}
        for sid, stage in by_id.items():
            for prereq in stage.spec.prerequisites:
                if prereq in by_id:
                    indegree[sid] += 1
                    dependents[prereq].append(sid)

        ready = sorted(sid for sid, deg in indegree.items() if deg == 0)
        ordered: list[LoadedStage] = []
        while ready:
            current = ready.pop(0)
            ordered.append(by_id[current])
            for dependent in dependents[current]:
                indegree[dependent] -= 1
                if indegree[dependent] == 0:
                    ready.append(dependent)
            ready.sort()
        return ordered


def _load_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a YAML mapping in {path}")
    return data


def load_campaign(campaign_dir: Path) -> LoadedCampaign:
    campaign_dir = Path(campaign_dir)
    spec = CampaignSpec.model_validate(_load_yaml(campaign_dir / CAMPAIGN_YAML))

    stages: dict[str, LoadedStage] = {}
    stages_root = campaign_dir / "stages"
    if stages_root.is_dir():
        for stage_dir in sorted(p for p in stages_root.iterdir() if p.is_dir()):
            stage_spec = StageSpec.model_validate(_load_yaml(stage_dir / STAGE_YAML))
            stages[stage_spec.id] = LoadedStage(
                spec=stage_spec,
                stage_dir=stage_dir,
                concept_card_path=stage_dir / "concept_card.md",
                prompt_path=stage_dir / "prompt.md",
                starter_dir=stage_dir / "starter",
                tests_dir=stage_dir / "tests",
                ground_truth_path=stage_dir / "ground_truth.md",
            )
    return LoadedCampaign(spec=spec, campaign_dir=campaign_dir, stages=stages)


def discover_campaigns(campaigns_dir: Path) -> list[LoadedCampaign]:
    campaigns_dir = Path(campaigns_dir)
    if not campaigns_dir.is_dir():
        return []
    found: list[LoadedCampaign] = []
    for campaign_dir in sorted(p for p in campaigns_dir.iterdir() if p.is_dir()):
        if (campaign_dir / CAMPAIGN_YAML).is_file():
            found.append(load_campaign(campaign_dir))
    return found