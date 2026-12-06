"""``user|group|role`` (list, show, assign, remove); ``profile|board`` (set-attr, unset-attr)."""

from typing import Annotated

import typer
from hermes_access_admin.domain.changes import (
    AssignMembership,
    ChangeOp,
    RemoveMembership,
    SetAttr,
    UnsetAttr,
)
from hermes_access_admin.domain.reports import EntityKind
from hermes_access_client.domain.refs import GROUP_TYPE, ROLE_TYPE, EntityRef

from hermes_access_cli.cli.changes import apply_change
from hermes_access_cli.cli.options import DryRunOpt, Format, FormatOpt, OverrideOpt, ReasonOpt
from hermes_access_cli.cli.parse import entity_ref, parse_value
from hermes_access_cli.cli.render import emit, entities_text, entity_text
from hermes_access_cli.cli.state import cli_context, guarded
from hermes_access_cli.domain.errors import InputError

RolesOpt = Annotated[list[str], typer.Option("--role", help="Role to (un)assign; repeatable.")]
GroupsOpt = Annotated[list[str], typer.Option("--group", help="Group to (un)assign; repeatable.")]


def membership_ops(
    kind: EntityKind, ident: str, roles: list[str], groups: list[str], *, remove: bool
) -> tuple[ChangeOp, ...]:
    """Delegate: one membership op per ``--role``/``--group`` (``InputError`` when none given)."""
    parents = [EntityRef(ROLE_TYPE, r) for r in roles] + [EntityRef(GROUP_TYPE, g) for g in groups]
    if not parents:
        raise InputError("give at least one --role or --group")
    member = entity_ref(kind, ident)
    if remove:
        return tuple(RemoveMembership(member=member, parent=p) for p in parents)
    return tuple(AssignMembership(member=member, parent=p) for p in parents)


def attr_ops(kind: EntityKind, ident: str, name: str, value: str | None) -> tuple[ChangeOp, ...]:
    """Delegate: ``SetAttr`` when ``value`` is given, else ``UnsetAttr``."""
    entity = entity_ref(kind, ident)
    if value is None:
        return (UnsetAttr(entity=entity, name=name),)
    return (SetAttr(entity=entity, name=name, value=parse_value(value)),)


def _register_reads(group: typer.Typer, kind: EntityKind) -> None:
    @group.command("list")
    @guarded
    def list_(ctx: typer.Context, fmt: FormatOpt = Format.text) -> None:
        """List the stored entities."""
        emit(cli_context(ctx).admin().list_entities(kind), fmt, entities_text)

    @group.command("show")
    @guarded
    def show(
        ctx: typer.Context, ident: Annotated[str, typer.Argument(metavar="ID")], fmt: FormatOpt = Format.text
    ) -> None:
        """Show one entity."""
        emit(cli_context(ctx).admin().show_entity(kind, entity_ref(kind, ident).id), fmt, entity_text)


def membership_group(name: str, kind: EntityKind) -> typer.Typer:
    """The ``user|group|role`` command group."""
    group = typer.Typer(no_args_is_help=True, help=f"Manage {name} memberships.")
    _register_reads(group, kind)

    @group.command("assign")
    @guarded
    def assign(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
        ctx: typer.Context,
        ident: Annotated[str, typer.Argument(metavar="ID")],
        roles: RolesOpt = [],  # noqa: B006 - typer copies defaults
        groups: GroupsOpt = [],  # noqa: B006
        dry_run: DryRunOpt = False,
        reason: ReasonOpt = "",
        override: OverrideOpt = None,
    ) -> None:
        """Add the entity to roles/groups."""
        ops = membership_ops(kind, ident, roles, groups, remove=False)
        apply_change(ctx, ops, dry_run=dry_run, reason=reason, fmt=Format.text, override=override)

    @group.command("remove")
    @guarded
    def remove(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
        ctx: typer.Context,
        ident: Annotated[str, typer.Argument(metavar="ID")],
        roles: RolesOpt = [],  # noqa: B006
        groups: GroupsOpt = [],  # noqa: B006
        dry_run: DryRunOpt = False,
        reason: ReasonOpt = "",
        override: OverrideOpt = None,
    ) -> None:
        """Remove the entity from roles/groups."""
        ops = membership_ops(kind, ident, roles, groups, remove=True)
        apply_change(ctx, ops, dry_run=dry_run, reason=reason, fmt=Format.text, override=override)

    return group


def attr_group(name: str, kind: EntityKind) -> typer.Typer:
    """The ``profile|board`` command group."""
    group = typer.Typer(no_args_is_help=True, help=f"Manage {name} attributes.")
    _register_reads(group, kind)

    @group.command("set-attr")
    @guarded
    def set_attr(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
        ctx: typer.Context,
        ident: Annotated[str, typer.Argument(metavar="ID")],
        attr: Annotated[str, typer.Argument(metavar="NAME")],
        value: Annotated[str, typer.Argument(help='JSON literal (true, 3, ["a"]) or a plain string.')],
        dry_run: DryRunOpt = False,
        reason: ReasonOpt = "",
        override: OverrideOpt = None,
    ) -> None:
        """Set an attribute."""
        apply_change(
            ctx,
            attr_ops(kind, ident, attr, value),
            dry_run=dry_run,
            reason=reason,
            fmt=Format.text,
            override=override,
        )

    @group.command("unset-attr")
    @guarded
    def unset_attr(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
        ctx: typer.Context,
        ident: Annotated[str, typer.Argument(metavar="ID")],
        attr: Annotated[str, typer.Argument(metavar="NAME")],
        dry_run: DryRunOpt = False,
        reason: ReasonOpt = "",
        override: OverrideOpt = None,
    ) -> None:
        """Remove an optional attribute."""
        apply_change(
            ctx,
            attr_ops(kind, ident, attr, None),
            dry_run=dry_run,
            reason=reason,
            fmt=Format.text,
            override=override,
        )

    return group
