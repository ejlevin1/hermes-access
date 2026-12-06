"""``defaults show|set|apply-all``: the Default roles every new user gets on first activation."""

from typing import Annotated

import typer
from hermes_access_admin.domain.changes import ApplyDefaultRolesToAll, SetDefaultRoles

from hermes_access_cli.cli.changes import apply_change
from hermes_access_cli.cli.options import DryRunOpt, Format, FormatOpt, OverrideOpt, ReasonOpt
from hermes_access_cli.cli.render import emit
from hermes_access_cli.cli.state import cli_context, guarded

defaults_app = typer.Typer(no_args_is_help=True, help="Default roles for new users.")


def roles_text(roles: tuple[str, ...]) -> str:
    """One role id per line."""
    return "\n".join(roles) or "(none)"


@defaults_app.command("show")
@guarded
def defaults_show(ctx: typer.Context, fmt: FormatOpt = Format.text) -> None:
    """Print the Default roles."""
    emit(cli_context(ctx).admin().default_roles(), fmt, roles_text)


@defaults_app.command("set")
@guarded
def defaults_set(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
    ctx: typer.Context,
    roles: Annotated[
        list[str] | None, typer.Argument(metavar="[ROLE]...", help="Role ids; none clears.")
    ] = None,
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
    fmt: FormatOpt = Format.text,
) -> None:
    """Replace the Default roles (not retroactive)."""
    op = SetDefaultRoles(roles=tuple(roles or ()))
    apply_change(ctx, (op,), dry_run=dry_run, reason=reason, fmt=fmt, override=override)


@defaults_app.command("apply-all")
@guarded
def defaults_apply_all(
    ctx: typer.Context,
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
    fmt: FormatOpt = Format.text,
) -> None:
    """Add the missing Default role edges to every non-disabled user."""
    apply_change(ctx, (ApplyDefaultRolesToAll(),), dry_run=dry_run, reason=reason, fmt=fmt, override=override)
