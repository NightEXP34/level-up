"""Wave 2 tests for pack export/import and theme management."""

import shutil
import zipfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from core.cli import app as cli_app
from core.packs.archive import (
    MANIFEST_FILENAME,
    PackArchiveError,
    export_campaign,
    import_campaign,
)
from core.schemas.validator import validate_campaign
from core.tui.theme_loader import (
    DEFAULT_CSS,
    list_available_themes,
    load_theme_css,
    validate_theme_file,
)


@pytest.fixture
def demo_campaign_dir():
    src = Path("packs/campaigns/systems-foundations-demo")
    if not src.is_dir():
        pytest.skip("Demo campaign not available")
    return src


class TestPackRoundTrip:
    def test_export_import_round_trip(self, tmp_path, demo_campaign_dir):
        # Export
        output_zip = tmp_path / "export.zip"
        result = export_campaign(demo_campaign_dir, output_path=output_zip)
        assert result.slug == "systems-foundations-demo"
        assert result.archive_path.is_file()
        assert result.file_count > 0

        # Verify MANIFEST.json exists inside zip
        with zipfile.ZipFile(output_zip) as zf:
            names = zf.namelist()
            assert MANIFEST_FILENAME in names

            # Verify excluded files are not present
            for name in names:
                assert "__pycache__" not in name
                assert ".aiexclude" not in name

        # Import into a fresh campaigns_dir
        campaigns_dir = tmp_path / "imported_campaigns"
        campaigns_dir.mkdir()
        import_result = import_campaign(output_zip, campaigns_dir)
        assert import_result.slug == "systems-foundations-demo"
        assert import_result.overwritten is False
        assert import_result.target_dir.is_dir()

        # Imported campaign passes validation
        validation = validate_campaign(import_result.target_dir, run_starter_check=False)
        assert validation.ok


class TestPackSecurityAndErrors:
    def test_zip_slip_rejected(self, tmp_path):
        # Create a malicious zip with path traversal
        evil_zip = tmp_path / "evil.zip"
        with zipfile.ZipFile(evil_zip, "w") as zf:
            zf.writestr("../evil.txt", "malicious content")
            zf.writestr("campaign/campaign.yaml", "slug: evil")

        campaigns_dir = tmp_path / "campaigns"
        campaigns_dir.mkdir()

        with pytest.raises(PackArchiveError, match="path traversal"):
            import_campaign(evil_zip, campaigns_dir)

    def test_invalid_campaign_zip_rejected(self, tmp_path):
        # Create a zip that is not a valid campaign
        bad_zip = tmp_path / "bad.zip"
        with zipfile.ZipFile(bad_zip, "w") as zf:
            zf.writestr("random.txt", "not a campaign")

        campaigns_dir = tmp_path / "campaigns"
        campaigns_dir.mkdir()

        with pytest.raises(PackArchiveError):
            import_campaign(bad_zip, campaigns_dir)

        # Verify nothing was written to campaigns_dir
        assert not any(campaigns_dir.iterdir())

    def test_duplicate_import_rejected_without_force(self, tmp_path, demo_campaign_dir):
        # Export
        output_zip = tmp_path / "export.zip"
        export_campaign(demo_campaign_dir, output_path=output_zip)

        # Import once
        campaigns_dir = tmp_path / "campaigns"
        campaigns_dir.mkdir()
        import_campaign(output_zip, campaigns_dir)

        # Try to import again without force
        with pytest.raises(PackArchiveError, match="already exists"):
            import_campaign(output_zip, campaigns_dir, force=False)

    def test_force_overwrites_cleanly(self, tmp_path, demo_campaign_dir):
        # Export
        output_zip = tmp_path / "export.zip"
        export_campaign(demo_campaign_dir, output_path=output_zip)

        # Import once
        campaigns_dir = tmp_path / "campaigns"
        campaigns_dir.mkdir()
        import_campaign(output_zip, campaigns_dir)

        # Import again with force
        result = import_campaign(output_zip, campaigns_dir, force=True)
        assert result.overwritten is True
        assert result.target_dir.is_dir()


class TestThemePacks:
    def test_list_available_themes(self):
        theme_dir = Path("packs/ui_theme")
        if not theme_dir.is_dir():
            pytest.skip("Theme directory not available")

        themes = list_available_themes(theme_dir)
        theme_names = [t.name for t in themes]

        # Should always include 'default'
        assert "default" in theme_names

        # Should include the shipped themes
        assert "solarized_slate" in theme_names
        assert "high_contrast" in theme_names

        # All shipped themes should be valid
        for theme in themes:
            if theme.name in ("solarized_slate", "high_contrast"):
                assert theme.valid is True
                assert theme.error is None

    def test_load_theme_css_valid_themes(self):
        theme_dir = Path("packs/ui_theme")
        if not theme_dir.is_dir():
            pytest.skip("Theme directory not available")

        # Load solarized_slate
        css, warning = load_theme_css(theme_dir, ui_theme="solarized_slate")
        assert warning is None
        assert DEFAULT_CSS in css
        assert "#1A2332" in css  # solarized_slate background

        # Load high_contrast
        css, warning = load_theme_css(theme_dir, ui_theme="high_contrast")
        assert warning is None
        assert DEFAULT_CSS in css
        assert "#000000" in css  # high_contrast background

    def test_broken_theme_fails_validation_and_falls_back(self, tmp_path):
        theme_dir = tmp_path / "themes"
        theme_dir.mkdir()

        # Create a broken .tcss file
        broken = theme_dir / "broken.tcss"
        broken.write_text("Screen { invalid syntax here }")

        # validate_theme_file should fail
        valid, error = validate_theme_file(broken)
        assert valid is False
        assert error is not None

        # load_theme_css should fall back to DEFAULT_CSS
        css, warning = load_theme_css(theme_dir, ui_theme="broken")
        assert css == DEFAULT_CSS
        assert warning is not None
        assert "failed to load" in warning.lower()


class TestCLICommands:
    def test_pack_export_command(self, tmp_path, monkeypatch, demo_campaign_dir):
        # Setup isolated environment
        campaign_dst = tmp_path / "packs" / "campaigns" / "systems-foundations-demo"
        campaign_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(demo_campaign_dir, campaign_dst)

        (tmp_path / "core").mkdir(exist_ok=True)
        (tmp_path / "rules").mkdir(exist_ok=True)
        (tmp_path / "state").mkdir(exist_ok=True)

        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))

        runner = CliRunner()
        output_path = tmp_path / "export.zip"
        result = runner.invoke(
            cli_app, ["pack", "export", "systems-foundations-demo", "--output", str(output_path)]
        )

        assert result.exit_code == 0
        assert output_path.is_file()
        assert "Campaign Export" in result.stdout

    def test_pack_import_command(self, tmp_path, monkeypatch, demo_campaign_dir):
        # Export first
        campaign_dst = tmp_path / "packs" / "campaigns" / "systems-foundations-demo"
        campaign_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(demo_campaign_dir, campaign_dst)

        (tmp_path / "core").mkdir(exist_ok=True)
        (tmp_path / "rules").mkdir(exist_ok=True)
        (tmp_path / "state").mkdir(exist_ok=True)

        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))

        runner = CliRunner()
        output_zip = tmp_path / "export.zip"
        runner.invoke(
            cli_app, ["pack", "export", "systems-foundations-demo", "--output", str(output_zip)]
        )

        # Import with --force to overwrite the existing campaign
        result = runner.invoke(cli_app, ["pack", "import", str(output_zip), "--force"])

        assert result.exit_code == 0
        assert "Campaign Import" in result.stdout

    def test_pack_list_command(self, tmp_path, monkeypatch, demo_campaign_dir):
        campaign_dst = tmp_path / "packs" / "campaigns" / "systems-foundations-demo"
        campaign_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(demo_campaign_dir, campaign_dst)

        (tmp_path / "core").mkdir(exist_ok=True)
        (tmp_path / "rules").mkdir(exist_ok=True)
        (tmp_path / "state").mkdir(exist_ok=True)

        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))

        runner = CliRunner()
        result = runner.invoke(cli_app, ["pack", "list"])

        assert result.exit_code == 0
        assert "Installed Cartridges" in result.stdout
        assert "systems-foundations-demo" in result.stdout

    def test_theme_list_command(self, tmp_path, monkeypatch):
        # Copy theme files
        theme_src = Path("packs/ui_theme")
        if not theme_src.is_dir():
            pytest.skip("Theme directory not available")

        theme_dst = tmp_path / "packs" / "ui_theme"
        theme_dst.mkdir(parents=True, exist_ok=True)
        for f in theme_src.glob("*.tcss"):
            shutil.copy2(f, theme_dst / f.name)

        (tmp_path / "core").mkdir(exist_ok=True)
        (tmp_path / "rules").mkdir(exist_ok=True)
        (tmp_path / "state").mkdir(exist_ok=True)
        (tmp_path / "packs" / "campaigns").mkdir(parents=True, exist_ok=True)

        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))

        runner = CliRunner()
        result = runner.invoke(cli_app, ["theme", "list"])

        assert result.exit_code == 0
        assert "Available Themes" in result.stdout
        assert "default" in result.stdout

    def test_theme_validate_command(self, tmp_path, monkeypatch):
        theme_src = Path("packs/ui_theme")
        if not theme_src.is_dir():
            pytest.skip("Theme directory not available")

        theme_dst = tmp_path / "packs" / "ui_theme"
        theme_dst.mkdir(parents=True, exist_ok=True)
        for f in theme_src.glob("*.tcss"):
            shutil.copy2(f, theme_dst / f.name)

        (tmp_path / "core").mkdir(exist_ok=True)
        (tmp_path / "rules").mkdir(exist_ok=True)
        (tmp_path / "state").mkdir(exist_ok=True)
        (tmp_path / "packs" / "campaigns").mkdir(parents=True, exist_ok=True)

        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))

        runner = CliRunner()
        result = runner.invoke(cli_app, ["theme", "validate", "solarized_slate"])

        assert result.exit_code == 0
        assert "PASS" in result.stdout

    def test_theme_set_command(self, tmp_path, monkeypatch):
        theme_src = Path("packs/ui_theme")
        if not theme_src.is_dir():
            pytest.skip("Theme directory not available")

        theme_dst = tmp_path / "packs" / "ui_theme"
        theme_dst.mkdir(parents=True, exist_ok=True)
        for f in theme_src.glob("*.tcss"):
            shutil.copy2(f, theme_dst / f.name)

        (tmp_path / "core").mkdir(exist_ok=True)
        (tmp_path / "rules").mkdir(exist_ok=True)
        (tmp_path / "state").mkdir(exist_ok=True)
        (tmp_path / "packs" / "campaigns").mkdir(parents=True, exist_ok=True)

        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))

        runner = CliRunner()
        result = runner.invoke(cli_app, ["theme", "set", "solarized_slate"])

        assert result.exit_code == 0
        assert "Activated" in result.stdout
        assert "solarized_slate" in result.stdout

    def test_theme_set_rejects_invalid_theme(self, tmp_path, monkeypatch):
        (tmp_path / "core").mkdir(exist_ok=True)
        (tmp_path / "rules").mkdir(exist_ok=True)
        (tmp_path / "state").mkdir(exist_ok=True)
        (tmp_path / "packs" / "ui_theme").mkdir(parents=True, exist_ok=True)
        (tmp_path / "packs" / "campaigns").mkdir(parents=True, exist_ok=True)

        monkeypatch.setenv("LEVEL_UP_HOME", str(tmp_path))

        runner = CliRunner()
        result = runner.invoke(cli_app, ["theme", "set", "nonexistent_theme"])

        assert result.exit_code == 1
        assert "Cannot set theme" in result.stdout