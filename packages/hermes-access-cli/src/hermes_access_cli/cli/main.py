"""The `hermes-access` command.

Commands parse arguments and call plain delegates; never call a command function from Python.
"""

from pathlib import Path
from typing import Annotated

import typer

from hermes_access_cli import __version__
from hermes_access_cli.app import default_runtime
from hermes_access_cli.cli import ops
from hermes_access_cli.cli.config import config_app
from hermes_access_cli.cli.defaults import defaults_app
from hermes_access_cli.cli.entities import attr_group, membership_group
from hermes_access_cli.cli.entra import entra_app
from hermes_access_cli.cli.grant import grant_app
from hermes_access_cli.cli.links import link_app
from hermes_access_cli.cli.policies import app_app, policy_app
from hermes_access_cli.cli.state import CliContext
from hermes_access_cli.cli.users import register_user_commands
from hermes_access_cli.cli.validate import validate_app
from hermes_access_cli.domain.runtime import Runtime

app = typer.Typer(no_args_is_help=True, add_completion=False)
app.add_typer(config_app, name="config")
user_group = membership_group("user", "user")
register_user_commands(user_group)
app.add_typer(user_group, name="user")
app.add_typer(membership_group("group", "group"), name="group")
app.add_typer(membership_group("role", "role"), name="role")
app.add_typer(attr_group("profile", "profile"), name="profile")
app.add_typer(attr_group("board", "board"), name="board")
app.add_typer(policy_app, name="policy")
app.add_typer(defaults_app, name="defaults")
app.add_typer(link_app, name="link")
app.add_typer(grant_app, name="grant")
app.add_typer(entra_app, name="entra")
app.add_typer(app_app, name="app")
app.add_typer(validate_app, name="validate")
ops.register(app)


def version_text() -> str:
    """Delegate: the version line."""
    return f"hermes-access {__version__}"


@app.callback()
def main(
    ctx: typer.Context,
    config: Annotated[Path | None, typer.Option("--config", help="Access-control config file.")] = None,
) -> None:
    """Manage and validate Hermes access control."""
    injected: object = ctx.obj
    runtime = injected if isinstance(injected, Runtime) else default_runtime()
    ctx.obj = CliContext(config=config, runtime=runtime)


@app.command()
def version(
    short: Annotated[bool, typer.Option("--short", help="Print only the version number.")] = False,
) -> None:
    """Print the installed version."""
    typer.echo(__version__ if short else version_text())
