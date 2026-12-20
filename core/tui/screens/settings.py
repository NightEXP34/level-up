"""Settings screen: UI pack/theme, LLM backend, and editor configuration."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Input, Static

from core.config import is_llm_configured
from core.tui.theme_loader import list_available_themes
from core.tui.ui_loader import list_available_ui_packs


class SettingsScreen(Screen):
    BINDINGS = [Binding("escape", "app.pop_screen", "Back")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with VerticalScroll(id="settings-body"):
            yield Static("[bold]Settings[/bold]", id="settings-title")

            with Vertical(classes="settings-section", id="section-theme"):
                yield Static("[bold]UI Pack & Theme[/bold]")
                yield Static("", id="current-theme-info")
                yield Static("[dim]Available Themes:[/dim]")
                with Vertical(id="theme-buttons"):
                    pass
                yield Static("[dim]Available UI Packs:[/dim]")
                with Vertical(id="uipack-buttons"):
                    pass

            with Vertical(classes="settings-section", id="section-llm"):
                yield Static("[bold]LLM Backend[/bold]")
                yield Static("", id="llm-status-info")
                yield Static("Base URL:")
                yield Input(placeholder="https://api.example.com/v1", id="input-llm-url")
                yield Static("Model:")
                yield Input(placeholder="gpt-4", id="input-llm-model")
                yield Static("API Key:")
                yield Input(placeholder="sk-...", password=True, id="input-llm-key")
                with Vertical(id="llm-buttons"):
                    yield Button("Save LLM Settings", id="btn-save-llm")
                    yield Button("Switch to Offline Self-Audit", id="btn-offline-llm")
                    yield Button("Test Connection", id="btn-test-llm")

            with Vertical(classes="settings-section", id="section-editor"):
                yield Static("[bold]Editor[/bold]")
                yield Static("$EDITOR command:")
                yield Input(placeholder="vim", id="input-editor")
                yield Button("Save Editor", id="btn-save-editor")

        yield Footer()

    def on_mount(self) -> None:
        self._populate_theme_buttons()
        self._populate_uipack_buttons()
        self._populate_llm_fields()
        self._populate_editor_field()

    def _populate_theme_buttons(self) -> None:
        app = self.app
        info = self.query_one("#current-theme-info", Static)
        info.update(f"Current theme: [cyan]{app.config.ui_theme}[/cyan]  |  Current pack: [cyan]{app.config.ui_pack}[/cyan]")

        container = self.query_one("#theme-buttons", Vertical)
        container.remove_children()
        themes = list_available_themes(app.paths.ui_theme_dir)
        for theme in themes:
            btn = Button(theme.name, id=f"theme-btn-{theme.name}")
            if not theme.valid:
                btn.disabled = True
            container.mount(btn)

    def _populate_uipack_buttons(self) -> None:
        app = self.app
        container = self.query_one("#uipack-buttons", Vertical)
        container.remove_children()
        packs = list_available_ui_packs(app.paths.ui_pack_dir)
        for pack in packs:
            btn = Button(pack.name, id=f"uipack-btn-{pack.name}")
            if not pack.valid:
                btn.disabled = True
            container.mount(btn)

    def _populate_llm_fields(self) -> None:
        app = self.app
        cfg = app.config
        self.query_one("#input-llm-url", Input).value = cfg.llm.base_url or ""
        self.query_one("#input-llm-model", Input).value = cfg.llm.model or ""
        self.query_one("#input-llm-key", Input).value = cfg.llm.api_key or ""

        status = self.query_one("#llm-status-info", Static)
        if is_llm_configured(cfg):
            status.update("[green]LLM configured[/green]")
        else:
            status.update("[dim]Offline / Self-Audit mode[/dim]")

    def _populate_editor_field(self) -> None:
        app = self.app
        self.query_one("#input-editor", Input).value = app.config.editor or ""

    @on(Button.Pressed, "#btn-save-llm")
    def save_llm(self) -> None:
        app = self.app
        base_url = self.query_one("#input-llm-url", Input).value.strip() or None
        model = self.query_one("#input-llm-model", Input).value.strip() or None
        api_key = self.query_one("#input-llm-key", Input).value.strip() or None

        app.config.llm.base_url = base_url
        app.config.llm.model = model
        app.config.llm.api_key = api_key
        from core.config import save_config
        save_config(app.config, app.paths)
        app.notify("LLM settings saved.", severity="information")

        status = self.query_one("#llm-status-info", Static)
        if is_llm_configured(app.config):
            status.update("[green]LLM configured[/green]")
        else:
            status.update("[dim]Offline / Self-Audit mode[/dim]")

    @on(Button.Pressed, "#btn-offline-llm")
    def switch_offline(self) -> None:
        app = self.app
        app.config.llm.base_url = None
        app.config.llm.model = None
        app.config.llm.api_key = None
        from core.config import save_config
        save_config(app.config, app.paths)
        self.query_one("#input-llm-url", Input).value = ""
        self.query_one("#input-llm-model", Input).value = ""
        self.query_one("#input-llm-key", Input).value = ""
        self.query_one("#llm-status-info", Static).update("[dim]Offline / Self-Audit mode[/dim]")
        app.notify("Switched to offline self-audit mode.", severity="information")

    @on(Button.Pressed, "#btn-test-llm")
    def test_connection(self) -> None:
        app = self.app
        from core.config import save_config
        base_url = self.query_one("#input-llm-url", Input).value.strip() or None
        model = self.query_one("#input-llm-model", Input).value.strip() or None
        api_key = self.query_one("#input-llm-key", Input).value.strip() or None

        if not base_url:
            app.notify("No base URL set. Enter a URL first.", severity="warning")
            return

        from core.config import LLMConfig
        test_cfg = LLMConfig(base_url=base_url, model=model, api_key=api_key)
        try:
            from core.llm_client import OpenAICompatClient
            with OpenAICompatClient(test_cfg) as client:
                ok, message = client.health_check()
            if ok:
                app.notify("Connection OK!", severity="information")
            else:
                app.notify(f"Connection failed: {message}", severity="error")
        except Exception as exc:
            app.notify(f"Connection error: {exc}", severity="error")

    @on(Button.Pressed, "#btn-save-editor")
    def save_editor(self) -> None:
        app = self.app
        editor_val = self.query_one("#input-editor", Input).value.strip() or None
        app.config.editor = editor_val
        from core.config import save_config
        save_config(app.config, app.paths)
        app.notify("Editor setting saved.", severity="information")

    @on(Button.Pressed, "#theme-btn-")
    def on_theme_btn(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        theme_name = btn_id.removeprefix("theme-btn-")
        if not theme_name:
            return
        self.app.apply_theme(theme_name)
        self._populate_theme_buttons()

    @on(Button.Pressed, "#uipack-btn-")
    def on_uipack_btn(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        pack_name = btn_id.removeprefix("uipack-btn-")
        if not pack_name:
            return
        app = self.app
        if app.runtime is not None:
            ok, err = app.runtime.set_ui_pack(pack_name)
            if ok:
                app.config.ui_pack = pack_name
                app.notify(f"UI pack set to '{pack_name}'. Restart to apply.", severity="information")
            else:
                app.notify(f"Cannot set pack: {err}", severity="error")
        else:
            app.config.ui_pack = pack_name
            from core.config import save_config
            save_config(app.config, app.paths)
            app.notify(f"UI pack set to '{pack_name}'. Restart to apply.", severity="information")
        self._populate_uipack_buttons()