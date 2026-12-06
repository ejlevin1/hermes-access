"""``entra sync EMAIL --group ID=NAME...``: replace a user's ``sync:entra`` group memberships."""

from typing import Annotated

import typer
from hermes_access_admin.domain.changes import SyncEntraGroups
from hermes_access_admin.domain.records import EntraGroup

from hermes_access_cli.cli.changes import apply_change
from hermes_access_cli.cli.options import DryRunOpt, Format, FormatOpt, OverrideOpt, ReasonOpt
from hermes_access_cli.cli.state import guarded
from hermes_access_cli.domain.errors import InputError

entra_app = typer.Typer(no_args_is_help=True, help="Entra group sync.")


def parse_group(text: str) -> EntraGroup:
    """``ID=NAME`` (the name may be empty-free text containing ``=``)."""
    ident, sep, name = text.partition("=")
    if not sep or not ident or not name:
        raise InputError(f"group must be ID=NAME, got {text!r}")
    return EntraGroup(id=ident, name=name)


@entra_app.command("sync")
@guarded
def entra_sync(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
    ctx: typer.Context,
    email: Annotated[str, typer.Argument(metavar="EMAIL")],
    groups: Annotated[
        list[str] | None, typer.Option("--group", help="ID=NAME; repeatable; none clears.")
    ] = None,
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
    fmt: FormatOpt = Format.text,
) -> None:
    """Make the user's Entra groups exactly the given ones."""
    op = SyncEntraGroups(email=email.lower(), groups=tuple(parse_group(g) for g in groups or ()))
    apply_change(ctx, (op,), dry_run=dry_run, reason=reason, fmt=fmt, override=override)
