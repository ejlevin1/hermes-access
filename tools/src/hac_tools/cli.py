"""Repo tooling CLI (`./hacdev`). One subcommand per task; commands only parse and call plain delegates."""

from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.callback()
def main() -> None:
    """hermes-access repo tooling (public-check, perf, smoke, release-notes arrive with build hacc1)."""


def run_where(*, args: list[str]) -> None:
    """Delegate: print the caller's cwd and args (entrypoint self-test)."""
    typer.echo(f"cwd={Path.cwd()}")
    typer.echo(f"args={args!r}")


@app.command()
def where(args: Annotated[list[str] | None, typer.Argument()] = None) -> None:
    """Print the caller's working directory and the args received (entrypoint self-test)."""
    run_where(args=args or [])
