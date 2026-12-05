"""The `hermes-access` command.

Commands parse arguments and call plain delegates; never call a command function from Python.
"""

from typing import Annotated

import typer

from hermes_access_cli import __version__

app = typer.Typer(no_args_is_help=True, add_completion=False)


def version_text() -> str:
    """Delegate: the version line."""
    return f"hermes-access {__version__}"


@app.callback()
def main() -> None:
    """Manage and validate Hermes access control."""


@app.command()
def version(
    short: Annotated[bool, typer.Option("--short", help="Print only the version number.")] = False,
) -> None:
    """Print the installed version."""
    print(__version__ if short else version_text())
