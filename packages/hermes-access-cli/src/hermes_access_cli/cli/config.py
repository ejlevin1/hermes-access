"""``config init|show|validate``."""

import json
from pathlib import Path
from typing import Annotated

import typer
from hermes_access_client.domain.api_settings import api_settings_path

from hermes_access_cli.adapters.config_files import inspect_api_config, inspect_config, write_config
from hermes_access_cli.cli.options import Format, FormatOpt
from hermes_access_cli.cli.render import emit, jsonable, validation_text
from hermes_access_cli.cli.state import EXIT_ERROR, CliContext, cli_context, guarded

config_app = typer.Typer(no_args_is_help=True, help="Create, show and validate the config file.")


@config_app.command("init")
@guarded
def config_init(
    ctx: typer.Context,
    config: Annotated[Path | None, typer.Option("--config", help="Where to write the file.")] = None,
    force: Annotated[bool, typer.Option("--force", help="Overwrite an existing file.")] = False,
) -> None:
    """Write a v1 config with relative paths (mode 0600)."""
    cli = cli_context(ctx)
    target = cli.runtime.config_target(config or cli.config)
    write_config(target, force=force)
    typer.echo(f"wrote {target}")


@config_app.command("show")
@guarded
def config_show(ctx: typer.Context, fmt: FormatOpt = Format.text) -> None:
    """Print the config with resolved absolute paths."""
    cli = cli_context(ctx)
    loaded = cli.runtime.load_config(cli.config)
    data = {"config": str(loaded.path), "settings": jsonable(loaded.settings)}
    emit(data, fmt, lambda d: f"config: {d['config']}\n" + json.dumps(d["settings"], indent=2))


@config_app.command("validate")
@guarded
def config_validate(ctx: typer.Context, fmt: FormatOpt = Format.text) -> None:
    """Check the config parses, its paths are writable and its mode is 0600."""
    cli = cli_context(ctx)
    loaded = cli.runtime.load_config(cli.config)
    report = inspect_config(loaded.path, loaded.settings)
    emit(report, fmt, validation_text)
    if not report.ok:
        raise typer.Exit(EXIT_ERROR)


def api_target(cli: CliContext) -> Path:
    """Delegate: the API config found by the runtime, else next to the access config."""
    if cli.runtime.api_config_path is not None:
        return cli.runtime.api_config_path(cli.config)
    return api_settings_path({}, cli.runtime.load_config(cli.config).path)


@config_app.command("validate-api")
@guarded
def config_validate_api(
    ctx: typer.Context,
    path: Annotated[Path | None, typer.Argument(help="hermes-access-api.yaml (default: searched).")] = None,
    fmt: FormatOpt = Format.text,
) -> None:
    """Check the API config parses, is mode 0600 and names its token variable (the token is never read)."""
    cli = cli_context(ctx)
    target = path or api_target(cli)
    report = inspect_api_config(target)
    emit(report, fmt, validation_text)
    if not report.ok:
        raise typer.Exit(EXIT_ERROR)
