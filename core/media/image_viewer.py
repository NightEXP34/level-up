"""Terminal image rendering and external viewer handoff."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Literal, Mapping

from rich.style import Style
from rich.text import Text

ImageProtocol = Literal["kitty", "iterm2", "sixel", "halfblock"]


def detect_terminal_protocol(env: Mapping[str, str] | None = None) -> ImageProtocol:
    if env is None:
        env = os.environ
    term = env.get("TERM", "")
    if env.get("KITTY_WINDOW_ID") or "kitty" in term or "ghostty" in term:
        return "kitty"
    if env.get("TERM_PROGRAM", "") in ("iTerm.app", "WezTerm"):
        return "iterm2"
    if "sixel" in term or term in ("mlterm", "foot", "foot-extra"):
        return "sixel"
    return "halfblock"


def render_halfblock(
    image_path: Path, max_width: int = 60, max_height: int = 24
) -> Text:
    try:
        from PIL import Image

        with Image.open(image_path) as img:
            img = img.convert("RGB")
            width, height = img.size
            scale = min(max_width / width, (max_height * 2) / height, 1.0)
            new_width = max(1, int(width * scale))
            new_height = max(2, int(height * scale))
            if new_height % 2:
                new_height += 1
            img = img.resize((new_width, new_height))
            pixels = list(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata())
    except Exception:
        fallback = Text()
        fallback.append("[image unavailable: ", style="dim")
        fallback.append(str(image_path))
        fallback.append("]", style="dim")
        return fallback

    text = Text()
    for row_top in range(0, new_height, 2):
        for col in range(new_width):
            r1, g1, b1 = pixels[row_top * new_width + col]
            r2, g2, b2 = pixels[(row_top + 1) * new_width + col]
            style = Style(
                color=f"rgb({r1},{g1},{b1})", bgcolor=f"rgb({r2},{g2},{b2})"
            )
            text.append("\u2580", style=style)
        text.append("\n")
    return text


def open_external_viewer(
    image_path: Path, dry_run: bool = False, env: Mapping[str, str] | None = None
) -> tuple[bool, str]:
    if env is None:
        env = os.environ
    image_path = Path(image_path)
    if not image_path.is_file():
        return (False, f"File not found: {image_path}")

    system = platform.system()
    if system == "Darwin":
        cmd = ["open", str(image_path)]
    elif system == "Windows":
        cmd = ["start", "", str(image_path)]
    else:
        cmd = ["xdg-open", str(image_path)]

    if system != "Windows":
        if not dry_run and not env.get("DISPLAY") and not env.get("WAYLAND_DISPLAY"):
            return (False, "No graphical display detected (DISPLAY/WAYLAND_DISPLAY unset).")
        if shutil.which(cmd[0]) is None:
            return (False, f"Viewer command not found: {cmd[0]}")

    if dry_run:
        return (True, " ".join(cmd))

    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as exc:
        return (False, f"Failed to launch viewer: {exc}")
    return (True, f"Opened {image_path.name} with {cmd[0]}")