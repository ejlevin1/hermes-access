"""``sync``, ``check``, ``impact``, ``audit``, ``publish``, ``doctor``."""

from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer
from hermes_access_admin.domain.changes import ChangeSet
from hermes_access_admin.domain.reports import CheckRequest
from pydantic import TypeAdapter, ValidationError

from hermes_access_cli.adapters.files import read_document
from hermes_access_cli.cli.options import Format, FormatOpt
from hermes_access_cli.cli.parse import (
    entity_ref,
    parse_action,
    parse_context,
    parse_resource,
    parse_since,
)
from hermes_access_cli.cli.render import (
    audit_text,
    check_text,
    doctor_text,
    emit,
    impact_text,
    publish_text,
    sync_text,
)
from hermes_access_cli.cli.state import EXIT_ERROR, cli_context, guarded
from hermes_access_cli.domain.errors import InputError

CLIENT_NAME = "cli"
APP_NAME = "hermes-access"


def build_check_request(
    email: str,
    action: str,
    resource: str,
    groups: list[str] | None,
    context: list[str],
) -> CheckRequest:
    """Delegate: the request (``groups`` None = unknown). Context always carries client and app."""
    merged = {"client": CLIENT_NAME, "app": APP_NAME, **parse_context(context)}
    return CheckRequest(
        email=entity_ref("user", email).id,
        groups=None if groups is None else frozenset(groups),
        action=parse_action(action),
        resource=parse_resource(resource),
        context=merged,
    )


def load_change(path: Path) -> ChangeSet:
    """Parse a JSON/YAML ``ChangeSet`` file with the contract model."""
    try:
        return TypeAdapter(ChangeSet).validate_python(read_document(path))
    except ValidationError as exc:
        raise InputError(
            f"{path} is not a valid change set: {exc.error_count()} problem(s): {exc.errors()[0]['msg']}"
        ) from exc


def sync(ctx: typer.Context, fmt: FormatOpt = Format.text) -> None:
    """Inventory profiles and boards from the Hermes home into the store."""
    emit(cli_context(ctx).admin().sync(), fmt, sync_text)


def check(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
    ctx: typer.Context,
    email: Annotated[str, typer.Argument(help="User email.")],
    action: Annotated[str, typer.Argument(help='Hermes::Action::"profile.view" or profile.view.')],
    resource: Annotated[str, typer.Argument(help='Hermes::Profile::"assistant" or profile:assistant.')],
    group: Annotated[list[str] | None, typer.Option("--group", help="Token group id; repeatable.")] = None,
    ctx_pairs: Annotated[
        list[str] | None, typer.Option("--ctx", help="Context key=value; repeatable.")
    ] = None,
    groups_unknown: Annotated[
        bool, typer.Option("--groups-unknown", help="Evaluate with groups UNKNOWN.")
    ] = False,
    fmt: FormatOpt = Format.text,
) -> None:
    """Decide one request; a denial is not an error (exit 0)."""
    groups = None if groups_unknown else list(group or [])
    request = build_check_request(email, action, resource, groups, list(ctx_pairs or []))
    emit(cli_context(ctx).admin().check(request), fmt, check_text)


def impact(
    ctx: typer.Context,
    change_file: Annotated[Path, typer.Argument(help="JSON/YAML ChangeSet.")],
    fmt: FormatOpt = Format.text,
) -> None:
    """Report who would gain and lose what for a change file (writes nothing)."""
    emit(cli_context(ctx).admin().impact(load_change(change_file)), fmt, impact_text)


def audit(
    ctx: typer.Context,
    since: Annotated[str | None, typer.Option("--since", help="7d, 12h, 30m or an ISO date.")] = None,
    who: Annotated[str | None, typer.Option("--who", help="Only this actor.")] = None,
    fmt: FormatOpt = Format.text,
) -> None:
    """Show the audit log, newest first."""
    cli = cli_context(ctx)
    moment: datetime | None = parse_since(since, cli.runtime.now()) if since else None
    emit(cli.admin().audit(moment, who), fmt, audit_text)


def publish(ctx: typer.Context, fmt: FormatOpt = Format.text) -> None:
    """Build the snapshot from the store and write it to every sink."""
    emit(cli_context(ctx).admin().publish(), fmt, publish_text)


def doctor(ctx: typer.Context, fmt: FormatOpt = Format.text) -> None:
    """Check store, schema, policies, sinks and snapshot freshness; exit 1 when a check fails."""
    report = cli_context(ctx).admin().doctor()
    emit(report, fmt, doctor_text)
    if not report.ok:
        raise typer.Exit(EXIT_ERROR)


def register(app: typer.Typer) -> None:
    """Add these commands to the root app (each wrapped by ``guarded``)."""
    app.command()(guarded(sync))
    app.command()(guarded(check))
    app.command()(guarded(impact))
    app.command()(guarded(audit))
    app.command()(guarded(publish))
    app.command()(guarded(doctor))
