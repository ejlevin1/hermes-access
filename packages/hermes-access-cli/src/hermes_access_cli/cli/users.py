"""``user state|provision``: lifecycle of a user (added to the ``user`` group of ``entities.py``)."""

from typing import Annotated

import typer
from hermes_access_admin.domain.changes import ProvisionUser, SetUserState
from hermes_access_admin.domain.records import UserState

from hermes_access_cli.cli.changes import apply_change
from hermes_access_cli.cli.options import DryRunOpt, Format, FormatOpt, OverrideOpt, ReasonOpt
from hermes_access_cli.cli.state import guarded

EmailArg = Annotated[str, typer.Argument(metavar="EMAIL")]


def register_user_commands(group: typer.Typer) -> None:
    """Add ``state`` and ``provision`` to the ``user`` group."""

    @group.command("state")
    @guarded
    def state(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
        ctx: typer.Context,
        email: EmailArg,
        new_state: Annotated[UserState, typer.Argument(metavar="invited|active|disabled")],
        dry_run: DryRunOpt = False,
        reason: ReasonOpt = "",
        override: OverrideOpt = None,
        fmt: FormatOpt = Format.text,
    ) -> None:
        """Set a user's state (disabled = denied everywhere on the next check)."""
        op = SetUserState(email=email.lower(), state=new_state)
        apply_change(ctx, (op,), dry_run=dry_run, reason=reason, fmt=fmt, override=override)

    @group.command("provision")
    @guarded
    def provision(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
        ctx: typer.Context,
        email: EmailArg,
        name: Annotated[str | None, typer.Option("--name", help="Display name.")] = None,
        invited: Annotated[bool, typer.Option("--invited", help="Create as invited, not active.")] = False,
        dry_run: DryRunOpt = False,
        reason: ReasonOpt = "",
        override: OverrideOpt = None,
        fmt: FormatOpt = Format.text,
    ) -> None:
        """Create (or activate) a user; Default roles are applied once on activation."""
        op = ProvisionUser(email=email.lower(), name=name, state="invited" if invited else "active")
        apply_change(ctx, (op,), dry_run=dry_run, reason=reason, fmt=fmt, override=override)
