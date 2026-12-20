"""Unit tests for media viewer, TUI theme loader, Textual app smoke test, and CLI commands."""

import os
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from core.media.image_viewer import detect_terminal_protocol, render_halfblock, open_external_viewer
from core.tui.theme_loader import load_theme_css, DEFAULT_CSS
from core.tui.app import LevelUpApp
from core.cli import app as cli_app


class TestMediaViewer:
    def test_detect_terminal_protocol_kitty(self):
        env = {"KITTY_WINDOW_ID": "12345"}
        assert detect_terminal_protocol(env) == "kitty"
        
        env = {"TERM": "xterm-kitty"}
        assert detect_terminal_protocol(env) == "kitty"

    def test_detect_terminal_protocol_iterm2(self):
        env = {"TERM_PROGRAM": "iTerm.app"}
        assert detect_terminal_protocol(env) == "iterm2"
        
        env = {"TERM_PROGRAM": "WezTerm"}
        assert detect_terminal_protocol(env) == "iterm2"

    def test_detect_terminal_protocol_sixel(self):
        env = {"TERM": "xterm-sixel"}
        assert detect_terminal_protocol(env) == "sixel"
        
        env = {"TERM": "mlterm"}
        assert detect_terminal_protocol(env) == "sixel"

    def test_detect_terminal_protocol_halfblock(self):
        env = {"TERM": "xterm-256color"}
        assert detect_terminal_protocol(env) == "halfblock"

    def test_render_halfblock_on_real_image(self):
        image_path = Path("packs/campaigns/systems-foundations-demo/assets/ring_buffer_layout.png")
        if not image_path.is_file():
            pytest.skip("Test image not available")
        
        result = render_halfblock(image_path)
        assert result is not None
        assert len(result.plain) > 0

    def test_render_halfblock_missing_image_graceful_fallback(self):
        missing_path = Path("/nonexistent/image.png")
        result = render_halfblock(missing_path)
        assert result is not None
        assert "image unavailable" in result.plain.lower()

    def test_open_external_viewer_headless_safety(self):
        # With empty env (no DISPLAY), should fail gracefully
        image_path = Path("packs/campaigns/systems-foundations-demo/assets/ring_buffer_layout.png")
        if not image_path.is_file():
            pytest.skip("Test image not available")
        
        ok, message = open_external_viewer(image_path, env={})
        assert ok is False
        assert "no graphical display" in message.lower() or "not found" in message.lower()

    def test_open_external_viewer_dry_run(self):
        image_path = Path("packs/campaigns/systems-foundations-demo/assets/ring_buffer_layout.png")
        if not image_path.is_file():
            pytest.skip("Test image not available")
        
        ok, message = open_external_viewer(image_path, dry_run=True, env={"DISPLAY": ":0"})
        assert ok is True
        assert "xdg-open" in message or "open" in message


class TestThemeLoader:
    def test_load_theme_css_default(self):
        css, warning = load_theme_css(Path("/fake"), ui_theme="default")
        assert css == DEFAULT_CSS
        assert warning is None

    def test_load_theme_css_valid_custom(self, tmp_path):
        theme_dir = tmp_path / "themes"
        theme_dir.mkdir()
        custom_css = theme_dir / "mytheme.tcss"
        custom_css.write_text("Screen { background: blue; }")
        
        css, warning = load_theme_css(theme_dir, ui_theme="mytheme")
        assert warning is None
        assert DEFAULT_CSS in css
        assert "background: blue" in css

    def test_load_theme_css_broken_fallback(self, tmp_path):
        theme_dir = tmp_path / "themes"
        theme_dir.mkdir()
        broken_css = theme_dir / "broken.tcss"
        broken_css.write_text("Screen { invalid syntax here }")
        
        css, warning = load_theme_css(theme_dir, ui_theme="broken")
        assert css == DEFAULT_CSS
        assert warning is not None
        assert "failed to load" in warning.lower()


class TestTextualAppSmoke:
    @pytest.mark.asyncio
    async def test_level_up_app_navigation(self, tmp_path):
        """Smoke test: navigate Home -> Campaigns -> Stage Map -> Workspace -> toggle Concept Card -> Hint Modal -> Daily Mission -> Q&A."""
        # Copy campaign to tmp_path so real state/ is untouched
        campaign_src = Path("packs/campaigns/systems-foundations-demo")
        if not campaign_src.is_dir():
            pytest.skip("Demo campaign not available")
        
        campaign_dst = tmp_path / "packs" / "campaigns" / "systems-foundations-demo"
        campaign_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(campaign_src, campaign_dst)
        
        # Create minimal project structure
        (tmp_path / "core").mkdir()
        (tmp_path / "rules").mkdir()
        (tmp_path / "state").mkdir()
        
        from core.config import get_paths
        paths = get_paths(root=tmp_path)
        
        app = LevelUpApp(paths=paths)
        
        async with app.run_test() as pilot:
            # Home screen should be active
            await pilot.pause()
            assert app.screen.__class__.__name__ == "HomeScreen"
            
            # Navigate to Campaigns
            app.open_campaigns()
            await pilot.pause()
            assert app.screen.__class__.__name__ == "CampaignsScreen"
            
            # Navigate to Stage Map
            app.open_stage_map()
            await pilot.pause()
            assert app.screen.__class__.__name__ == "StageMapScreen"
            
            # Open a stage (workspace)
            campaign = app.get_active_campaign()
            assert campaign is not None
            stage_id = list(campaign.stages.keys())[0]
            app.open_stage(campaign, stage_id)
            await pilot.pause()
            assert app.screen.__class__.__name__ == "WorkspaceScreen"
            
            # Toggle Concept Card (press 'c')
            workspace = app.screen
            workspace.action_toggle_concept()
            await pilot.pause()
            # Concept panel should now be visible
            from core.tui.screens.concept_card import ConceptCardPanel
            panel = workspace.query_one("#concept-panel", ConceptCardPanel)
            assert panel.display is True
            
            # Open Hint Modal (press 'h')
            workspace.action_open_hints()
            await pilot.pause()
            # Hint modal should be pushed
            assert app.screen.__class__.__name__ == "HintModal"
            
            # Close hint modal
            app.pop_screen()
            await pilot.pause()
            
            # Navigate to Daily Mission
            app.open_daily_mission()
            await pilot.pause()
            assert app.screen.__class__.__name__ == "DailyMissionScreen"
            
            # Navigate to Q&A
            app.open_qa()
            await pilot.pause()
            assert app.screen.__class__.__name__ == "QAScreen"


class TestCLI:
    def test_doctor_command(self, tmp_path, monkeypatch):
        """Test doctor command with isolated state."""
        # Create minimal project structure
        (tmp_path / "core").mkdir()
        (tmp_path / "rules").mkdir()
        (tmp_path / "packs" / "campaigns").mkdir(parents=True)
        
        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))
        
        runner = CliRunner()
        result = runner.invoke(cli_app, ["doctor"])
        
        # Should succeed or fail gracefully, but not crash
        assert result.exit_code in (0, 1)
        assert "level-up doctor" in result.stdout or "Python" in result.stdout

    def test_validate_all_self_test(self, tmp_path, monkeypatch):
        """Test validate --all --self-test with demo campaign."""
        campaign_src = Path("packs/campaigns/systems-foundations-demo")
        if not campaign_src.is_dir():
            pytest.skip("Demo campaign not available")
        
        # Copy campaign to tmp_path
        campaign_dst = tmp_path / "packs" / "campaigns" / "systems-foundations-demo"
        campaign_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(campaign_src, campaign_dst)
        
        (tmp_path / "core").mkdir()
        (tmp_path / "rules").mkdir()
        
        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))
        
        runner = CliRunner()
        result = runner.invoke(cli_app, ["validate", "--all", "--self-test"])
        
        # Should run validation (may pass or fail depending on starter code)
        assert result.exit_code in (0, 1)
        assert "Campaign Validation" in result.stdout or "PASS" in result.stdout or "FAIL" in result.stdout

    def test_list_command(self, tmp_path, monkeypatch):
        """Test list command."""
        campaign_src = Path("packs/campaigns/systems-foundations-demo")
        if not campaign_src.is_dir():
            pytest.skip("Demo campaign not available")
        
        campaign_dst = tmp_path / "packs" / "campaigns" / "systems-foundations-demo"
        campaign_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(campaign_src, campaign_dst)
        
        (tmp_path / "core").mkdir()
        (tmp_path / "rules").mkdir()
        
        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))
        
        runner = CliRunner()
        result = runner.invoke(cli_app, ["list"])
        
        assert result.exit_code == 0
        assert "Installed campaigns" in result.stdout or "systems-foundations-demo" in result.stdout

    def test_status_command(self, tmp_path, monkeypatch):
        """Test status command."""
        (tmp_path / "core").mkdir()
        (tmp_path / "rules").mkdir()
        (tmp_path / "packs" / "campaigns").mkdir(parents=True)
        
        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))
        
        runner = CliRunner()
        result = runner.invoke(cli_app, ["status"])
        
        assert result.exit_code == 0
        assert "Streak" in result.stdout

    def test_config_show_command(self, tmp_path, monkeypatch):
        """Test config --show command."""
        (tmp_path / "core").mkdir()
        (tmp_path / "rules").mkdir()
        (tmp_path / "packs" / "campaigns").mkdir(parents=True)
        
        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))
        
        runner = CliRunner()
        result = runner.invoke(cli_app, ["config", "--show"])
        
        assert result.exit_code == 0
        assert "Current config" in result.stdout or "ui_theme" in result.stdout