"""``grant add``: one permit/forbid statement from principal, action and resource choice."""

from typing import Annotated

import typer
from hermes_access_admin.domain.changes import GrantPolicy, GrantResourceType
from hermes_access_client.domain.refs import BOARD_TYPE, PROFILE_TYPE, EntityRef

from hermes_access_cli.cli.changes import apply_change
from hermes_access_cli.cli.options import DryRunOpt, Format, FormatOpt, OverrideOpt, ReasonOpt
from hermes_access_cli.cli.parse import entity_ref
from hermes_access_cli.cli.state import guarded
from hermes_access_cli.domain.errors import InputError

grant_app = typer.Typer(no_args_is_help=True, help="Grant or forbid an action from a form-like command.")
_PRINCIPALS = ("user", "group", "role")


def parse_principal(text: str) -> EntityRef:
    """``user:EMAIL``, ``group:ID`` or ``role:ID``."""
    kind, sep, ident = text.partition(":")
    if not sep or not ident or kind not in _PRINCIPALS:
        raise InputError(f"principal must be user:EMAIL, group:ID or role:ID, got {text!r}")
    return entity_ref(kind, ident)  # type: ignore[arg-type]  # narrowed by the membership test above


def resource_choice(
    profile: str | None, board: str | None, *, any_profile: bool, any_board: bool
) -> tuple[EntityRef | None, GrantResourceType]:
    """The one resource the options name: (ref or None for any, type); ``InputError`` unless exactly one."""
    chosen = [
        (EntityRef(PROFILE_TYPE, profile) if profile else None, "Hermes::Profile", bool(profile)),
        (EntityRef(BOARD_TYPE, board) if board else None, "Hermes::Board", bool(board)),
        (None, "Hermes::Profile", any_profile),
        (None, "Hermes::Board", any_board),
    ]
    picked = [(ref, kind) for ref, kind, on in chosen if on]
    if len(picked) != 1:
        raise InputError("give exactly one of --profile, --board, --any-profile, --any-board")
    ref, kind = picked[0]
    return ref, kind  # type: ignore[return-value]  # kinds are the two literals above


def grant_op(
    principal: str,
    action: str,
    target: tuple[EntityRef | None, GrantResourceType],
    *,
    forbid: bool,
    ident: str | None,
) -> GrantPolicy:
    """Delegate: the ``GrantPolicy`` of the options."""
    resource, rtype = target
    return GrantPolicy(
        id=ident,
        effect="forbid" if forbid else "permit",
        principal=parse_principal(principal),
        action=action,
        resource=resource,
        resource_type=rtype,
    )


@grant_app.command("add")
@guarded
def grant_add(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
    ctx: typer.Context,
    principal: Annotated[str, typer.Option("--principal", help="user:EMAIL, group:ID or role:ID.")],
    action: Annotated[str, typer.Option("--action", help="Hermes action, e.g. profile.view.")],
    profile: Annotated[str | None, typer.Option("--profile", help="One profile.")] = None,
    board: Annotated[str | None, typer.Option("--board", help="One board.")] = None,
    any_profile: Annotated[bool, typer.Option("--any-profile", help="Every profile.")] = False,
    any_board: Annotated[bool, typer.Option("--any-board", help="Every board.")] = False,
    forbid: Annotated[bool, typer.Option("--forbid", help="Forbid instead of permit.")] = False,
    ident: Annotated[str | None, typer.Option("--id", help="Policy id (default grant-<hash>).")] = None,
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
    fmt: FormatOpt = Format.text,
) -> None:
    """Add one permit or forbid policy."""
    target = resource_choice(profile, board, any_profile=any_profile, any_board=any_board)
    op = grant_op(principal, action, target, forbid=forbid, ident=ident)
    apply_change(ctx, (op,), dry_run=dry_run, reason=reason, fmt=fmt, override=override)
