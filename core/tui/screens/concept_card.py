"""Concept card panel (embeddable) and standalone modal screen."""

from __future__ import annotations

import sys
from pathlib import Path

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import Button, Footer, Header, Label, Markdown, Static

from core.media.image_viewer import detect_terminal_protocol, open_external_viewer, render_halfblock
from core.schemas.campaign import LoadedStage


def _native_image_widget(image_path: Path, app=None):
    """Lazily build a textual_image widget; only for real TTYs with kitty/sixel.

    Returns None on anything unexpected so callers can fall back to halfblock.
    """
    if app is not None and getattr(app, "is_headless", False):
        return None
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return None
    if detect_terminal_protocol() not in ("kitty", "sixel"):
        return None
    try:
        from textual_image.widget import Image as NativeImage
    except Exception:
        return None
    try:
        return NativeImage(str(image_path))
    except Exception:
        return None


class ConceptCardPanel(VerticalScroll):
    """Reusable concept card: title, badges, markdown body, and visual assets."""

    class OpenedExternal(Message):
        def __init__(self, message: str) -> None:
            super().__init__()
            self.message = message

    def __init__(
        self,
        stage: LoadedStage,
        campaign_dir: Path,
        confidence: str | None = None,
        **kwargs,
    ) -> None:
        super().__init__(**kwargs)
        self.stage = stage
        self.campaign_dir = Path(campaign_dir)
        self.confidence = confidence or stage.spec.confidence
        self._asset_paths: list[Path] = []

    def compose(self) -> ComposeResult:
        spec = self.stage.spec
        yield Static(f"[bold]{spec.title}[/bold]", id="cc-title", classes="panel")

        badges = " ".join(f"[bold cyan]{concept}[/bold cyan]" for concept in spec.concepts)
        if badges:
            yield Static(badges, id="cc-concepts")
        yield Static(
            f"[dim]confidence: {self.confidence}[/dim] "
            f"[dim]xp: {spec.xp_reward}[/dim] "
            f"[dim]evaluator: {spec.evaluator.type}[/dim]",
            id="cc-tags",
        )

        card_text = ""
        if self.stage.concept_card_path.is_file():
            card_text = self.stage.concept_card_path.read_text(encoding="utf-8", errors="replace")
        else:
            card_text = f"*(concept_card.md missing for stage '{spec.id}')*"
        yield Markdown(card_text, id="cc-markdown")

        for asset in spec.visual_assets:
            asset_path = self.campaign_dir / asset.path
            self._asset_paths.append(asset_path)
            caption = asset.caption or asset.path
            yield Static(f"[bold]{caption}[/bold]", classes="cc-caption")
            if asset_path.is_file():
                native = _native_image_widget(asset_path, app=self.app)
                if native is not None:
                    yield native
                else:
                    yield Static(render_halfblock(asset_path), id=f"cc-img-{len(self._asset_paths)}")
            else:
                yield Static(f"[dim]asset not found: {asset.path}[/dim]")

        yield Button("Open image externally (v)", id="cc-open-external")

    @on(Button.Pressed, "#cc-open-external")
    def open_external_image(self) -> None:
        self.action_open_external_image()

    def action_open_external_image(self) -> None:
        if not self._asset_paths:
            self.app.notify("No visual assets for this stage.", severity="warning")
            return
        target = self._asset_paths[0]
        ok, message = open_external_viewer(target)
        self.app.notify(message, severity="information" if ok else "warning")


class ConceptCardScreen(ModalScreen):
    """Standalone modal wrapper around ConceptCardPanel."""

    BINDINGS = [
        Binding("escape", "close", "Close", show=True),
        Binding("c", "close", "Close", show=True),
        Binding("v", "open_external_image", "Open image", show=True),
    ]

    def __init__(
        self,
        stage: LoadedStage,
        campaign_dir: Path,
        confidence: str | None = None,
    ) -> None:
        super().__init__()
        self.stage = stage
        self.campaign_dir = Path(campaign_dir)
        self.confidence = confidence

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield ConceptCardPanel(self.stage, self.campaign_dir, confidence=self.confidence)
        yield Footer()

    def action_close(self) -> None:
        self.app.pop_screen()

    def action_open_external_image(self) -> None:
        panel = self.query_one(ConceptCardPanel)
        panel.action_open_external_image()