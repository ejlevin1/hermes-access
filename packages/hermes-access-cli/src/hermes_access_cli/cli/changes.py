"""Writes: build a ``ChangeSet``, call ``AdminApi.apply``, render the result."""

from collections.abc import Sequence

import typer
from hermes_access_admin.domain.changes import Actor, ChangeOp, ChangeSet
from hermes_access_admin.domain.reports import ChangeResult
from hermes_access_admin.services.api import AdminApi

from hermes_access_cli.cli.options import Format
from hermes_access_cli.cli.render import change_text, emit
from hermes_access_cli.cli.state import EXIT_ERROR, cli_context


def submit_change(  # noqa: PLR0913 - one keyword per field of the call
    admin: AdminApi,
    ops: Sequence[ChangeOp],
    *,
    dry_run: bool,
    user: str,
    reason: str,
    override: str | None = None,
) -> ChangeResult:
    """Delegate: one ``apply`` call (``dry_run`` is passed through; the admin does the write).

    ``override`` is the break-glass reason that lets the cli actor change another owner's row."""
    actor = Actor(kind="cli", name=user, override_reason=override)
    return admin.apply(ChangeSet(tuple(ops)), dry_run=dry_run, actor=actor, reason=reason)


def failed(result: ChangeResult, *, dry_run: bool) -> bool:
    """True when a policy test failed, or a real write was refused."""
    return not all(t.passed for t in result.tests) or (not dry_run and not result.applied)


def apply_change(  # noqa: PLR0913 - one keyword per CLI option
    ctx: typer.Context,
    ops: Sequence[ChangeOp],
    *,
    dry_run: bool,
    reason: str,
    fmt: Format,
    override: str | None = None,
) -> None:
    """Apply ``ops`` as the OS user, print the result, exit 1 when tests failed or the write was refused."""
    cli = cli_context(ctx)
    result = submit_change(
        cli.admin(), ops, dry_run=dry_run, user=cli.runtime.user(), reason=reason, override=override
    )
    emit(result, fmt, lambda r: change_text(r, dry_run=dry_run))
    if failed(result, dry_run=dry_run):
        raise typer.Exit(EXIT_ERROR)
