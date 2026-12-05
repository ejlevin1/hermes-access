"""Writes: build a ``ChangeSet``, call ``AdminApi.apply``, render the result."""

from collections.abc import Sequence

import typer
from hermes_access_admin.domain.changes import Actor, ChangeOp, ChangeSet
from hermes_access_admin.domain.reports import ChangeResult
from hermes_access_admin.services.api import AdminApi

from hermes_access_cli.cli.options import Format
from hermes_access_cli.cli.render import change_text, emit
from hermes_access_cli.cli.state import EXIT_ERROR, cli_context


def submit_change(
    admin: AdminApi, ops: Sequence[ChangeOp], *, dry_run: bool, user: str, reason: str
) -> ChangeResult:
    """Delegate: one ``apply`` call (``dry_run`` is passed through; the admin does the write)."""
    return admin.apply(
        ChangeSet(tuple(ops)), dry_run=dry_run, actor=Actor(kind="cli", name=user), reason=reason
    )


def failed(result: ChangeResult, *, dry_run: bool) -> bool:
    """True when a policy test failed, or a real write was refused."""
    return not all(t.passed for t in result.tests) or (not dry_run and not result.applied)


def apply_change(
    ctx: typer.Context, ops: Sequence[ChangeOp], *, dry_run: bool, reason: str, fmt: Format
) -> None:
    """Apply ``ops`` as the OS user, print the result, exit 1 when tests failed or the write was refused."""
    cli = cli_context(ctx)
    result = submit_change(cli.admin(), ops, dry_run=dry_run, user=cli.runtime.user(), reason=reason)
    emit(result, fmt, lambda r: change_text(r, dry_run=dry_run))
    if failed(result, dry_run=dry_run):
        raise typer.Exit(EXIT_ERROR)
