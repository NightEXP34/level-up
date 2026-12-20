"""Default TUI theme plus safe loading of user-supplied .tcss overrides."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DEFAULT_CSS = """
Screen {
    background: #0C0D10;
    color: #F1F5F9;
}

Header {
    background: #13161B;
    color: #F1F5F9;
    border: none;
    height: 1;
}

Footer {
    background: #13161B;
    color: #94A3B8;
    border: none;
    height: 1;
}

Static, Label {
    color: #F1F5F9;
}

.dim, .secondary {
    color: #94A3B8;
}

Button {
    background: #13161B;
    color: #F1F5F9;
    border: solid #232830;
    margin: 0 1 1 0;
    min-width: 28;
    height: 3;
}

Button:hover {
    border: solid #3B82F6;
    background: #1A1F27;
}

Button:focus {
    border: solid #3B82F6;
}

Button.-active {
    border: solid #3B82F6;
    background: #16202E;
}

Button.-disabled {
    color: #586270;
    border: solid #1B1F26;
}

.panel, Card {
    background: #13161B;
    border: solid #232830;
    padding: 1 2;
    margin: 1 0;
    height: auto;
}

ProgressBar {
    height: 1;
    border: none;
    width: 1fr;
    background: #0C0D10;
}

ProgressBarBar {
    background: #3B82F6;
}

ProgressBarPercentage {
    color: #94A3B8;
}

DataTable {
    background: #13161B;
    border: solid #232830;
}

DataTable > .card-title {
    color: #F1F5F9;
    background: #13161B;
}

Markdown {
    background: #13161B;
    color: #F1F5F9;
}

.badge {
    padding: 0 1;
    margin: 0 1 0 0;
}

.status-locked {
    color: #586270;
    background: #1B1F26;
}

.status-unlocked {
    color: #3B82F6;
    background: #16202E;
}

.status-completed {
    color: #2DD4BF;
    background: #10201E;
}

.status-high-risk {
    color: #F59E0B;
    background: #241B0E;
    border: solid #F59E0B;
    padding: 1 2;
    margin: 1 0;
}

.status-hint {
    color: #94A3B8;
    background: #13161B;
    border-left: solid #586270;
    padding: 0 1;
}

.status-feedback-pass {
    color: #2DD4BF;
    background: #10201E;
    border-left: solid #2DD4BF;
    padding: 0 1;
}

.status-feedback-fail {
    color: #F87171;
    background: #241012;
    border-left: solid #F87171;
    padding: 0 1;
}

ModalScreen {
    background: #0C0D10 60%;
}

ModalScreen > VerticalScroll {
    background: #13161B;
    border: solid #232830;
    padding: 1 2;
    margin: 2 4;
}

#menu-grid {
    grid-size: 2 3;
    grid-rows: 3;
    grid-gutter: 1 2;
    height: auto;
    margin: 1 0;
}

#menu-grid > Button {
    width: 1fr;
    height: 3;
    margin: 0;
}

#stats-strip {
    height: auto;
}

.quest-section-header {
    color: #94A3B8;
    padding: 1 0 0 0;
    margin: 1 0 0 0;
}

#settings-body {
    padding: 1 2;
}

.settings-section {
    margin: 1 0;
    padding: 1 0;
}

Input {
    background: #13161B;
    color: #F1F5F9;
    border: solid #232830;
}

.campaign-entry {
    margin: 0 0 1 0;
    padding: 0 1;
}
"""


def _parse_custom_css(css_text: str, source_name: str) -> None:
    from textual.css.stylesheet import Stylesheet

    sheet = Stylesheet()
    sheet.add_source(css_text, read_from=source_name)
    sheet.parse()


def load_theme_css(ui_theme_dir: Path, ui_theme: str = "default") -> tuple[str, str | None]:
    """Return (css, warning). Falls back to DEFAULT_CSS on any custom-theme error."""
    if ui_theme == "default":
        return (DEFAULT_CSS, None)

    ui_theme_dir = Path(ui_theme_dir)
    try:
        if ui_theme == "custom":
            candidates = sorted(ui_theme_dir.glob("*.tcss")) if ui_theme_dir.is_dir() else []
            if not candidates:
                return (
                    DEFAULT_CSS,
                    f"Theme 'custom' requested but no .tcss files found in {ui_theme_dir}; using default theme.",
                )
            theme_path = candidates[0]
        else:
            theme_path = ui_theme_dir / f"{ui_theme}.tcss"
            if not theme_path.is_file():
                return (
                    DEFAULT_CSS,
                    f"Theme '{ui_theme}' not found at {theme_path}; using default theme.",
                )

        custom_css = theme_path.read_text(encoding="utf-8")
        _parse_custom_css(custom_css, str(theme_path))
        return (DEFAULT_CSS + "\n" + custom_css, None)
    except Exception as exc:
        return (
            DEFAULT_CSS,
            f"Custom theme '{ui_theme}' failed to load ({exc}); using default theme.",
        )


@dataclass
class ThemeInfo:
    name: str
    path: Path | None
    valid: bool
    error: str | None = None


def validate_theme_file(theme_path: Path) -> tuple[bool, str | None]:
    """Validate a .tcss file exists, is UTF-8, and parses cleanly."""
    theme_path = Path(theme_path)
    if not theme_path.is_file():
        return (False, f"Theme file not found: {theme_path}")
    
    try:
        css_text = theme_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        return (False, f"Theme file is not valid UTF-8: {exc}")
    except Exception as exc:
        return (False, f"Failed to read theme file: {exc}")
    
    try:
        _parse_custom_css(css_text, str(theme_path))
        return (True, None)
    except Exception as exc:
        return (False, f"Theme CSS parse error: {exc}")


def list_available_themes(ui_theme_dir: Path) -> list[ThemeInfo]:
    """Return list of available themes, always starting with 'default'."""
    themes = [ThemeInfo(name="default", path=None, valid=True)]
    
    ui_theme_dir = Path(ui_theme_dir)
    if not ui_theme_dir.is_dir():
        return themes
    
    tcss_files = sorted(ui_theme_dir.glob("*.tcss"))
    for theme_path in tcss_files:
        name = theme_path.stem
        valid, error = validate_theme_file(theme_path)
        themes.append(ThemeInfo(name=name, path=theme_path, valid=valid, error=error))
    
    return themes