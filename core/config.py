"""Application configuration and project path resolution for level-up."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel

CONFIG_FILENAME = "config.yaml"


class LLMConfig(BaseModel):
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    timeout_seconds: float = 60.0


class AppConfig(BaseModel):
    llm: LLMConfig = LLMConfig()
    editor: str | None = None
    ui_theme: str = "default"
    ui_pack: str = "default"
    active_campaign: str | None = None


@dataclass(frozen=True)
class ProjectPaths:
    root: Path
    core_dir: Path
    rules_dir: Path
    state_dir: Path
    db_path: Path
    learner_state_path: Path
    workspace_dir: Path
    config_path: Path
    packs_dir: Path
    campaigns_dir: Path
    ui_theme_dir: Path
    references_dir: Path
    ui_pack_dir: Path | None = None

    def __post_init__(self) -> None:
        if self.ui_pack_dir is None:
            object.__setattr__(self, "ui_pack_dir", self.packs_dir / "ui_pack")


def resolve_project_root(explicit_root: Path | None = None) -> Path:
    if explicit_root is not None:
        return Path(explicit_root).resolve()
    env_root = os.environ.get("LEVEL_UP_HOME")
    if env_root:
        return Path(env_root).expanduser().resolve()
    # core/config.py -> core/ -> repo root
    return Path(__file__).resolve().parent.parent


def get_paths(root: Path | None = None) -> ProjectPaths:
    root = resolve_project_root(root)
    state_dir = root / "state"
    packs_dir = root / "packs"
    return ProjectPaths(
        root=root,
        core_dir=root / "core",
        rules_dir=root / "rules",
        state_dir=state_dir,
        db_path=state_dir / "mastery.db",
        learner_state_path=state_dir / "LEARNER_STATE.md",
        workspace_dir=state_dir / "workspace",
        config_path=state_dir / CONFIG_FILENAME,
        packs_dir=packs_dir,
        campaigns_dir=packs_dir / "campaigns",
        ui_theme_dir=packs_dir / "ui_theme",
        ui_pack_dir=packs_dir / "ui_pack",
        references_dir=root / "references",
    )


def ensure_state_dirs(paths: ProjectPaths) -> None:
    for directory in (paths.state_dir, paths.workspace_dir, paths.packs_dir, paths.campaigns_dir, paths.ui_pack_dir):
        directory.mkdir(parents=True, exist_ok=True)


def load_config(paths: ProjectPaths | None = None) -> AppConfig:
    paths = paths or get_paths()
    data: dict = {}
    if paths.config_path.exists():
        loaded = yaml.safe_load(paths.config_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded

    config = AppConfig.model_validate(data)

    env_overrides: dict[str, str] = {}
    env_map = {
        "LEVEL_UP_LLM_BASE_URL": ("llm", "base_url"),
        "LEVEL_UP_LLM_API_KEY": ("llm", "api_key"),
        "LEVEL_UP_LLM_MODEL": ("llm", "model"),
        "LEVEL_UP_EDITOR": ("editor", None),
        "LEVEL_UP_UI_THEME": ("ui_theme", None),
        "LEVEL_UP_UI_PACK": ("ui_pack", None),
    }
    for env_name, (field, subfield) in env_map.items():
        value = os.environ.get(env_name)
        if value is None:
            continue
        if subfield is None:
            setattr(config, field, value)
        else:
            setattr(getattr(config, field), subfield, value)
    return config


def save_config(config: AppConfig, paths: ProjectPaths | None = None) -> Path:
    paths = paths or get_paths()
    ensure_state_dirs(paths)
    payload = config.model_dump(mode="json", exclude_none=True)
    paths.config_path.write_text(
        yaml.safe_dump(payload, sort_keys=False), encoding="utf-8"
    )
    return paths.config_path


def is_llm_configured(config: AppConfig) -> bool:
    base_url = config.llm.base_url
    return bool(base_url and base_url.strip())