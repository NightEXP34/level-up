"""Tests for LevelUpRuntime, ui_loader, Textual app navigation, and CLI ui commands."""

import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from core.cli import app as cli_app
from core.config import AppConfig, get_paths
from core.runtime import LevelUpRuntime
from core.tui.app import LevelUpApp
from core.tui.ui_loader import list_available_ui_packs, load_ui_app


def _make_project(tmp_path: Path) -> Path:
    """Create minimal project structure with demo campaign."""
    campaign_src = Path("packs/campaigns/systems-foundations-demo")
    if campaign_src.is_dir():
        campaign_dst = tmp_path / "packs" / "campaigns" / "systems-foundations-demo"
        campaign_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(campaign_src, campaign_dst)
    (tmp_path / "core").mkdir(exist_ok=True)
    (tmp_path / "rules").mkdir(exist_ok=True)
    (tmp_path / "state").mkdir(exist_ok=True)
    return tmp_path


class TestLevelUpRuntime:
    def test_grouped_campaigns(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        runtime = LevelUpRuntime(paths=paths)
        grouped = runtime.grouped_campaigns()
        assert "main" in grouped
        assert "side" in grouped
        assert "demo" in grouped
        # The demo campaign has quest_type=main by default
        assert len(grouped["main"]) >= 1

    def test_set_active_campaign(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        runtime = LevelUpRuntime(paths=paths)
        slugs = list(runtime.campaigns.keys())
        assert len(slugs) > 0
        result = runtime.set_active_campaign(slugs[0])
        assert result is not None
        assert runtime.get_active_campaign() is not None
        assert runtime.get_active_campaign().spec.slug == slugs[0]

    def test_set_theme(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        runtime = LevelUpRuntime(paths=paths)
        ok, err = runtime.set_theme("default")
        assert ok is True
        assert runtime.config.ui_theme == "default"

    def test_set_ui_pack_default(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        runtime = LevelUpRuntime(paths=paths)
        ok, err = runtime.set_ui_pack("default")
        assert ok is True
        assert runtime.config.ui_pack == "default"

    def test_set_llm_config(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        runtime = LevelUpRuntime(paths=paths)
        runtime.set_llm_config(base_url="http://test:8080", model="test-model")
        assert runtime.config.llm.base_url == "http://test:8080"
        assert runtime.config.llm.model == "test-model"

    def test_set_editor(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        runtime = LevelUpRuntime(paths=paths)
        runtime.set_editor("vim")
        assert runtime.config.editor == "vim"


class TestUILoader:
    def test_list_available_ui_packs_includes_default(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        packs = list_available_ui_packs(paths.ui_pack_dir)
        assert len(packs) >= 1
        assert packs[0].name == "default"
        assert packs[0].valid is True

    def test_valid_custom_ui_pack_loading(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        pack_dir = paths.ui_pack_dir / "test_pack"
        pack_dir.mkdir(parents=True, exist_ok=True)
        (pack_dir / "app.py").write_text(
            "from textual.app import App\n"
            "def create_app(runtime):\n"
            "    class TestApp(App):\n"
            "        pass\n"
            "    return TestApp()\n"
        )
        runtime = LevelUpRuntime(paths=paths)
        runtime.config.ui_pack = "test_pack"
        app, warning = load_ui_app(runtime)
        assert warning is None
        assert app is not None

    def test_broken_ui_pack_safe_fallback(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        pack_dir = paths.ui_pack_dir / "broken_pack"
        pack_dir.mkdir(parents=True, exist_ok=True)
        (pack_dir / "app.py").write_text("raise RuntimeError('intentional')\n")
        runtime = LevelUpRuntime(paths=paths)
        runtime.config.ui_pack = "broken_pack"
        app, warning = load_ui_app(runtime)
        assert warning is not None
        assert isinstance(app, LevelUpApp)


class TestTextualAppNavigation:
    @pytest.mark.asyncio
    async def test_home_campaigns_settings_stage_map(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        app = LevelUpApp(paths=paths)

        async with app.run_test(size=(120, 45)) as pilot:
            await pilot.pause()
            assert app.screen.__class__.__name__ == "HomeScreen"

            # Navigate to Campaigns
            app.open_campaigns()
            await pilot.pause()
            assert app.screen.__class__.__name__ == "CampaignsScreen"

            # Verify Main/Side/Demo grouping exists
            from core.tui.screens.campaigns import CampaignsScreen
            screen = app.screen
            assert isinstance(screen, CampaignsScreen)
            grouped = screen._get_grouped()
            assert "main" in grouped
            assert "side" in grouped
            assert "demo" in grouped

            # Navigate to Settings and verify theme switch
            app.open_settings()
            await pilot.pause()
            assert app.screen.__class__.__name__ == "SettingsScreen"

            # Apply a theme switch
            app.apply_theme("default")
            await pilot.pause()
            assert app.config.ui_theme == "default"

            # Navigate to Stage Map
            app.open_stage_map()
            await pilot.pause()
            assert app.screen.__class__.__name__ == "StageMapScreen"


class TestHomeLayoutGeometry:
    @pytest.mark.asyncio
    async def test_home_layout_geometry(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        app = LevelUpApp(paths=paths)

        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()

            assert len(app.screen_stack) == 2
            assert type(app.screen).__name__ == "HomeScreen"

            from textual.widgets import Button, Footer, Header

            menu_grid = app.screen.query_one("#menu-grid")
            buttons = menu_grid.query(Button)
            for btn in buttons:
                assert btn.region.height >= 3, f"Button {btn.id} height {btn.region.height} < 3"
                assert btn.region.width >= 20, f"Button {btn.id} width {btn.region.width} < 20"

            stats_strip = app.screen.query_one("#stats-strip")
            assert stats_strip.region.height <= 14, (
                f"stats-strip height {stats_strip.region.height} > 14 (too tall)"
            )

            header = app.screen.query_one(Header)
            footer = app.screen.query_one(Footer)
            assert header.region.height >= 1
            assert footer.region.height >= 1

    @pytest.mark.asyncio
    async def test_subclass_make_home_screen_no_double_push(self, tmp_path):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)

        from textual.screen import Screen

        class CustomHomeScreen(Screen):
            pass

        class SubclassedApp(LevelUpApp):
            def make_home_screen(self):
                return CustomHomeScreen()

        app = SubclassedApp(paths=paths)

        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()

            assert len(app.screen_stack) == 2
            assert type(app.screen).__name__ == "CustomHomeScreen"


class TestCLIUICommands:
    def test_ui_list(self, tmp_path, monkeypatch):
        _make_project(tmp_path)
        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))
        runner = CliRunner()
        result = runner.invoke(cli_app, ["ui", "list"])
        assert result.exit_code == 0
        assert "default" in result.stdout

    def test_ui_validate_default(self, tmp_path, monkeypatch):
        _make_project(tmp_path)
        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))
        runner = CliRunner()
        # Validate a non-existent pack should fail
        result = runner.invoke(cli_app, ["ui", "validate", "nonexistent"])
        assert result.exit_code == 1

    def test_ui_validate_valid_pack(self, tmp_path, monkeypatch):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        pack_dir = paths.ui_pack_dir / "good_pack"
        pack_dir.mkdir(parents=True, exist_ok=True)
        (pack_dir / "app.py").write_text(
            "from textual.app import App\n"
            "def create_app(runtime):\n"
            "    class T(App):\n"
            "        pass\n"
            "    return T()\n"
        )
        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))
        runner = CliRunner()
        result = runner.invoke(cli_app, ["ui", "validate", "good_pack"])
        assert result.exit_code == 0
        assert "PASS" in result.stdout

    def test_ui_set_valid_pack(self, tmp_path, monkeypatch):
        _make_project(tmp_path)
        paths = get_paths(root=tmp_path)
        pack_dir = paths.ui_pack_dir / "settable_pack"
        pack_dir.mkdir(parents=True, exist_ok=True)
        (pack_dir / "app.py").write_text(
            "from textual.app import App\n"
            "def create_app(runtime):\n"
            "    class T(App):\n"
            "        pass\n"
            "    return T()\n"
        )
        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))
        runner = CliRunner()
        result = runner.invoke(cli_app, ["ui", "set", "settable_pack"])
        assert result.exit_code == 0
        assert "Activated" in result.stdout