"""level-up command line interface."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from core.config import (
    AppConfig,
    get_paths,
    is_llm_configured,
    load_config,
    save_config,
)
from core.db.models import MasteryDB
from core.media.image_viewer import detect_terminal_protocol
from core.packs.archive import (
    PackArchiveError,
    export_campaign,
    import_campaign,
)
from core.schemas.campaign import discover_campaigns
from core.schemas.validator import (
    CampaignValidationResult,
    validate_all_campaigns,
    validate_campaign,
)
from core.tui.theme_loader import (
    list_available_themes,
    load_theme_css,
    validate_theme_file,
)
from core.tui.ui_loader import list_available_ui_packs, load_ui_app, validate_ui_pack

app = typer.Typer(
    name="level-up",
    help="Gamified terminal learning platform.",
    invoke_without_command=True,
    no_args_is_help=False,
)
console = Console()

pack_app = typer.Typer(help="Export, import, and list portable campaign cartridges.")
app.add_typer(pack_app, name="pack")

theme_app = typer.Typer(help="List, validate, and activate custom UI themes.")
app.add_typer(theme_app, name="theme")

ui_app = typer.Typer(help="List, validate, and activate modular UI packs.")
app.add_typer(ui_app, name="ui")


def main() -> None:
    app()


@app.callback()
def root(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        from core.runtime import LevelUpRuntime

        runtime = LevelUpRuntime(paths=get_paths())
        app_instance, warn = load_ui_app(runtime)
        if warn:
            console.print(f"[yellow]{warn}[/yellow]")
        app_instance.run()


def _render_validation_results(results: list[CampaignValidationResult]) -> None:
    table = Table(title="Campaign Validation")
    table.add_column("Slug")
    table.add_column("Status")
    table.add_column("Errors")
    table.add_column("Warnings")
    for result in results:
        status = "[green]PASS[/green]" if result.ok else "[red]FAIL[/red]"
        errors = "\n".join(f"{i.path}: {i.message}" for i in result.errors) or "-"
        warnings = "\n".join(f"{i.path}: {i.message}" for i in result.warnings) or "-"
        table.add_row(result.slug, status, errors, warnings)
    console.print(table)


@app.command()
def validate(
    campaign_slug: Optional[str] = typer.Argument(None, help="Campaign slug to validate."),
    all_campaigns: bool = typer.Option(False, "--all", help="Validate every campaign."),
    self_test: bool = typer.Option(
        False, "--self-test", help="Run starter self-test gate checks."
    ),
) -> None:
    paths = get_paths()
    if all_campaigns or campaign_slug is None:
        results = validate_all_campaigns(paths.campaigns_dir, run_starter_check=self_test)
        if not results:
            console.print(f"[red]No campaigns found in {paths.campaigns_dir}.[/red]")
            raise typer.Exit(code=1)
    else:
        campaign_dir = paths.campaigns_dir / campaign_slug
        if not campaign_dir.is_dir():
            console.print(f"[red]Campaign '{campaign_slug}' not found in {paths.campaigns_dir}.[/red]")
            raise typer.Exit(code=1)
        results = [validate_campaign(campaign_dir, run_starter_check=self_test)]

    _render_validation_results(results)
    if any(not result.ok for result in results):
        raise typer.Exit(code=1)


@app.command()
def doctor() -> None:
    paths = get_paths()
    config = load_config(paths)
    table = Table(title="level-up doctor")
    table.add_column("Check")
    table.add_column("Result")
    core_ok = True

    py_version = sys.version.split()[0]
    py_ok = sys.version_info >= (3, 11)
    core_ok = core_ok and py_ok
    table.add_row(
        "Python >= 3.11",
        f"{py_version} {'[green]OK[/green]' if py_ok else '[red]TOO OLD[/red]'}",
    )

    for label, path in (
        ("Project root", paths.root),
        ("core/", paths.core_dir),
        ("rules/", paths.rules_dir),
        ("packs/", paths.packs_dir),
    ):
        exists = path.is_dir()
        core_ok = core_ok and exists
        table.add_row(label, f"{path} {'[green]OK[/green]' if exists else '[red]MISSING[/red]'}")

    state_writable = False
    try:
        paths.state_dir.mkdir(parents=True, exist_ok=True)
        probe = paths.state_dir / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        state_writable = True
    except OSError:
        pass
    core_ok = core_ok and state_writable
    table.add_row(
        "state/ writable",
        f"{paths.state_dir} {'[green]OK[/green]' if state_writable else '[red]NOT WRITABLE[/red]'}",
    )

    gitignore = paths.root / ".gitignore"
    protects_state = gitignore.is_file() and any(
        line.strip() in ("state/", "state", "/state/")
        for line in gitignore.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    )
    table.add_row(
        ".gitignore protects state/",
        "[green]OK[/green]" if protects_state else "[yellow]WARN: state/ not ignored[/yellow]",
    )

    campaigns = discover_campaigns(paths.campaigns_dir)
    table.add_row("Installed campaigns", f"{len(campaigns)}")

    if is_llm_configured(config):
        from core.llm_client import OpenAICompatClient

        with OpenAICompatClient(config.llm) as client:
            ok, message = client.health_check()
        llm_cell = "[green]Online[/green]" if ok else f"[yellow]Unreachable[/yellow] ({message})"
    else:
        llm_cell = "Offline / Self-Audit Mode"
    table.add_row("LLM endpoint", llm_cell)

    table.add_row("Terminal image protocol", detect_terminal_protocol())

    viewers = [name for name in ("xdg-open", "open") if shutil.which(name)]
    table.add_row(
        "External viewer",
        ", ".join(viewers) if viewers else "[yellow]none found (xdg-open/open)[/yellow]",
    )

    _, theme_warning = load_theme_css(paths.ui_theme_dir, config.ui_theme)
    if theme_warning:
        theme_cell = f"[yellow]Fallback[/yellow] ({theme_warning})"
    else:
        theme_cell = f"{config.ui_theme} [green]valid[/green]"
    table.add_row("Active UI theme", theme_cell)

    pack_name = config.ui_pack
    if pack_name == "default":
        pack_cell = "default [green]valid[/green]"
    else:
        pack_dir = paths.ui_pack_dir / pack_name
        valid, err = validate_ui_pack(pack_dir)
        if valid:
            pack_cell = f"{pack_name} [green]valid[/green]"
        else:
            pack_cell = f"{pack_name} [yellow]invalid[/yellow] ({err})"
    table.add_row("Active UI pack", pack_cell)

    console.print(table)
    if not core_ok:
        raise typer.Exit(code=1)


def _mask(value: str | None) -> str:
    if not value:
        return "(not set)"
    if len(value) <= 4:
        return "****"
    return value[:2] + "****" + value[-2:]


@app.command()
def config(
    base_url: Optional[str] = typer.Option(None, "--base-url", help="LLM base URL."),
    model: Optional[str] = typer.Option(None, "--model", help="LLM model name."),
    api_key: Optional[str] = typer.Option(None, "--api-key", help="LLM API key."),
    editor: Optional[str] = typer.Option(None, "--editor", help="Preferred editor command."),
    ui_theme: Optional[str] = typer.Option(None, "--ui-theme", help="UI theme name."),
    clear_llm: bool = typer.Option(False, "--clear-llm", help="Remove LLM settings."),
    show: bool = typer.Option(False, "--show", help="Print current config and exit."),
) -> None:
    paths = get_paths()
    cfg = load_config(paths)

    mutating = any(
        v is not None for v in (base_url, model, api_key, editor, ui_theme)
    ) or clear_llm
    if not mutating or show:
        table = Table(title="Current config")
        table.add_column("Key")
        table.add_column("Value")
        table.add_row("llm.base_url", cfg.llm.base_url or "(not set)")
        table.add_row("llm.model", cfg.llm.model or "(not set)")
        table.add_row("llm.api_key", _mask(cfg.llm.api_key))
        table.add_row("editor", cfg.editor or "(not set)")
        table.add_row("ui_theme", cfg.ui_theme)
        table.add_row("active_campaign", cfg.active_campaign or "(not set)")
        table.add_row("config file", str(paths.config_path))
        console.print(table)
        return

    if clear_llm:
        cfg.llm.base_url = None
        cfg.llm.model = None
        cfg.llm.api_key = None
    if base_url is not None:
        cfg.llm.base_url = base_url
    if model is not None:
        cfg.llm.model = model
    if api_key is not None:
        cfg.llm.api_key = api_key
    if editor is not None:
        cfg.editor = editor
    if ui_theme is not None:
        cfg.ui_theme = ui_theme

    saved = save_config(cfg, paths)
    console.print(f"[green]Saved[/green] {saved}")


@app.command("list")
def list_campaigns() -> None:
    paths = get_paths()
    campaigns = discover_campaigns(paths.campaigns_dir)
    if not campaigns:
        console.print(f"[yellow]No campaigns found in {paths.campaigns_dir}.[/yellow]")
        raise typer.Exit(code=0)

    db = MasteryDB(paths.db_path)
    db.initialize()
    table = Table(title="Installed campaigns")
    table.add_column("Slug")
    table.add_column("Title")
    table.add_column("Domain")
    table.add_column("Grounding")
    table.add_column("Stages", justify="right")
    table.add_column("Level", justify="right")
    table.add_column("XP", justify="right")
    for campaign in campaigns:
        slug = campaign.spec.slug
        progress = db.get_campaign_progress(slug)
        table.add_row(
            slug,
            campaign.spec.title,
            campaign.spec.domain,
            campaign.spec.grounding_tier,
            str(len(campaign.stages)),
            str(progress.level if progress else 1),
            str(progress.xp if progress else 0),
        )
    console.print(table)


@app.command()
def status() -> None:
    paths = get_paths()
    db = MasteryDB(paths.db_path)
    db.initialize()
    profile = db.get_global_profile()

    console.print(f"[bold]Streak:[/bold] {profile.streak_days} days")
    console.print(f"[bold]Streak Shields:[/bold] {profile.streak_shields}")

    slug = profile.active_campaign_slug
    if slug:
        progress = db.get_campaign_progress(slug)
        xp = progress.xp if progress else 0
        level = progress.level if progress else 1
        console.print(f"[bold]Active Campaign:[/bold] {slug} (Level {level}, {xp} XP)")
    else:
        console.print("[bold]Active Campaign:[/bold] none")

    weakest = db.get_weakest_concepts(limit=5)
    console.print("[bold]Top 5 weakest concepts:[/bold]")
    if not weakest:
        console.print("  (none yet)")
    else:
        for concept in weakest:
            console.print(
                f"  - {concept.campaign_slug}/{concept.concept_id}: "
                f"mastery {concept.mastery_score:.2f} "
                f"({concept.failures} failures, {concept.attempts} attempts)"
            )


@pack_app.command("export")
def pack_export(
    slug: str = typer.Argument(..., help="Campaign slug to export."),
    output: Optional[Path] = typer.Option(None, "--output", help="Output zip path."),
    skip_validate: bool = typer.Option(False, "--skip-validate", help="Skip validation."),
) -> None:
    paths = get_paths()
    campaign_dir = paths.campaigns_dir / slug
    if not campaign_dir.is_dir():
        console.print(f"[red]Campaign '{slug}' not found in {paths.campaigns_dir}.[/red]")
        raise typer.Exit(code=1)

    try:
        result = export_campaign(campaign_dir, output_path=output, skip_validate=skip_validate)
    except PackArchiveError as exc:
        console.print(f"[red]Export failed: {exc}[/red]")
        raise typer.Exit(code=1)

    table = Table(title="Campaign Export")
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("Slug", result.slug)
    table.add_row("Version", result.version)
    table.add_row("Archive path", str(result.archive_path))
    table.add_row("File count", str(result.file_count))
    console.print(table)


@pack_app.command("import")
def pack_import(
    archive: Path = typer.Argument(..., help="Path to campaign zip archive."),
    force: bool = typer.Option(False, "--force", help="Overwrite existing campaign."),
) -> None:
    paths = get_paths()
    try:
        result = import_campaign(archive, paths.campaigns_dir, force=force)
    except PackArchiveError as exc:
        console.print(f"[red]Import failed: {exc}[/red]")
        raise typer.Exit(code=1)

    table = Table(title="Campaign Import")
    table.add_column("Field")
    table.add_column("Value")
    table.add_row("Slug", result.slug)
    table.add_row("Version", result.version)
    table.add_row("Target dir", str(result.target_dir))
    table.add_row("File count", str(result.file_count))
    table.add_row("Overwritten", "yes" if result.overwritten else "no")
    console.print(table)


@pack_app.command("list")
def pack_list() -> None:
    paths = get_paths()
    campaigns = discover_campaigns(paths.campaigns_dir)
    if not campaigns:
        console.print(f"[yellow]No campaigns found in {paths.campaigns_dir}.[/yellow]")
        return

    table = Table(title="Installed Cartridges")
    table.add_column("Slug", no_wrap=True)
    table.add_column("Title")
    table.add_column("Version")
    table.add_column("Domain")
    table.add_column("Grounding")
    table.add_column("Stages", justify="right")
    for campaign in campaigns:
        table.add_row(
            campaign.spec.slug,
            campaign.spec.title,
            campaign.spec.version,
            campaign.spec.domain,
            campaign.spec.grounding_tier,
            str(len(campaign.stages)),
        )
    console.print(table)


@theme_app.command("list")
def theme_list() -> None:
    paths = get_paths()
    config = load_config(paths)
    themes = list_available_themes(paths.ui_theme_dir)

    table = Table(title="Available Themes")
    table.add_column("Name")
    table.add_column("Status")
    table.add_column("Active")
    table.add_column("Source")
    for theme in themes:
        status = "[green]valid[/green]" if theme.valid else f"[red]invalid[/red] ({theme.error})"
        active = "[bold]yes[/bold]" if theme.name == config.ui_theme else "no"
        source = str(theme.path) if theme.path else "(built-in)"
        table.add_row(theme.name, status, active, source)
    console.print(table)


@theme_app.command("validate")
def theme_validate(
    name_or_path: str = typer.Argument(..., help="Theme name or path to .tcss file."),
) -> None:
    paths = get_paths()
    candidate = Path(name_or_path)
    if not candidate.is_file():
        candidate = paths.ui_theme_dir / f"{name_or_path}.tcss"

    valid, error = validate_theme_file(candidate)
    if valid:
        console.print(f"[green]PASS[/green] {candidate}")
    else:
        console.print(f"[red]FAIL[/red] {candidate}: {error}")
        raise typer.Exit(code=1)


@theme_app.command("set")
def theme_set(
    name: str = typer.Argument(..., help="Theme name to activate."),
) -> None:
    paths = get_paths()
    config = load_config(paths)

    if name != "default":
        theme_path = paths.ui_theme_dir / f"{name}.tcss"
        valid, error = validate_theme_file(theme_path)
        if not valid:
            console.print(f"[red]Cannot set theme '{name}': {error}[/red]")
            raise typer.Exit(code=1)

    config.ui_theme = name
    saved = save_config(config, paths)
    console.print(f"[green]Activated[/green] theme '{name}' (saved to {saved})")


@ui_app.command("list")
def ui_list() -> None:
    paths = get_paths()
    config = load_config(paths)
    packs = list_available_ui_packs(paths.ui_pack_dir)

    table = Table(title="Available UI Packs")
    table.add_column("Name")
    table.add_column("Status")
    table.add_column("Active")
    table.add_column("Source")
    for pack in packs:
        status = "[green]valid[/green]" if pack.valid else f"[red]invalid[/red] ({pack.error})"
        active = "[bold]yes[/bold]" if pack.name == config.ui_pack else "no"
        source = str(pack.path) if pack.path else "(built-in)"
        table.add_row(pack.name, status, active, source)
    console.print(table)


@ui_app.command("validate")
def ui_validate(
    name: str = typer.Argument(..., help="UI pack name to validate."),
) -> None:
    paths = get_paths()
    pack_dir = paths.ui_pack_dir / name
    valid, error = validate_ui_pack(pack_dir)
    if valid:
        console.print(f"[green]PASS[/green] {pack_dir}")
    else:
        console.print(f"[red]FAIL[/red] {pack_dir}: {error}")
        raise typer.Exit(code=1)


@ui_app.command("set")
def ui_set(
    name: str = typer.Argument(..., help="UI pack name to activate."),
) -> None:
    paths = get_paths()
    config = load_config(paths)

    if name != "default":
        pack_dir = paths.ui_pack_dir / name
        valid, error = validate_ui_pack(pack_dir)
        if not valid:
            console.print(f"[red]Cannot set UI pack '{name}': {error}[/red]")
            raise typer.Exit(code=1)

    config.ui_pack = name
    saved = save_config(config, paths)
    console.print(f"[green]Activated[/green] UI pack '{name}' (saved to {saved})")


if __name__ == "__main__":
    main()