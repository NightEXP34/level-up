"""UI pack discovery, validation, and loading."""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from textual.app import App

if TYPE_CHECKING:
    from core.runtime import LevelUpRuntime


@dataclass
class UIPackInfo:
    name: str
    path: Path | None
    valid: bool
    error: str | None = None


def validate_ui_pack(pack_dir: Path) -> tuple[bool, str | None]:
    pack_dir = Path(pack_dir)
    app_py = pack_dir / "app.py"
    if not app_py.is_file():
        return (False, f"app.py not found in {pack_dir}")

    try:
        module_name = f"level_up_ui_pack_{pack_dir.name}_{id(pack_dir)}"
        spec = importlib.util.spec_from_file_location(module_name, app_py)
        if spec is None or spec.loader is None:
            return (False, f"Cannot create module spec for {app_py}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = mod
        spec.loader.exec_module(mod)

        if not callable(getattr(mod, "create_app", None)):
            return (False, f"Module {app_py} does not define a callable create_app")

        return (True, None)
    except Exception as exc:
        return (False, str(exc))


def list_available_ui_packs(ui_pack_dir: Path) -> list[UIPackInfo]:
    packs = [UIPackInfo(name="default", path=None, valid=True)]

    ui_pack_dir = Path(ui_pack_dir)
    if not ui_pack_dir.is_dir():
        return packs

    for sub in sorted(p for p in ui_pack_dir.iterdir() if p.is_dir()):
        if (sub / "app.py").is_file():
            valid, error = validate_ui_pack(sub)
            packs.append(UIPackInfo(name=sub.name, path=sub, valid=valid, error=error))

    return packs


def load_ui_app(runtime: "LevelUpRuntime") -> tuple[App, str | None]:
    from core.tui.app import LevelUpApp

    pack_name = runtime.config.ui_pack

    if pack_name == "default":
        active = runtime.get_active_campaign()
        if active is not None and active.spec.ui_pack:
            pack_name = active.spec.ui_pack

    if pack_name == "default":
        return (LevelUpApp(paths=runtime.paths, config=runtime.config), None)

    app_py = runtime.paths.ui_pack_dir / pack_name / "app.py"
    try:
        module_name = f"level_up_ui_pack_{pack_name}_{id(app_py)}"
        spec = importlib.util.spec_from_file_location(module_name, app_py)
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot create module spec for {app_py}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = mod
        spec.loader.exec_module(mod)

        create_app = getattr(mod, "create_app", None)
        if not callable(create_app):
            raise AttributeError(f"Module {app_py} does not define a callable create_app")

        app = create_app(runtime)
        if not isinstance(app, App):
            raise TypeError(f"create_app did not return a textual.app.App instance, got {type(app)}")

        return (app, None)
    except Exception as exc:
        warning = f"UI pack '{pack_name}' failed to load ({exc}); falling back to default."
        return (LevelUpApp(paths=runtime.paths, config=runtime.config), warning)