"""Tools for users, landing links, Default roles and grants (reads, then writes)."""

from __future__ import annotations

from hermes_access_admin.domain.changes import (
    ApplyDefaultRolesToAll,
    GrantPolicy,
    RemoveLink,
    SetDefaultRoles,
    SetUserState,
    UpsertLink,
)
from hermes_access_admin.domain.records import LinkRecord

from ..models import WriteArgs  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
from ..runtime import ToolCall, ToolSpec, tool  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
from .args import (
    DefaultRolesSetArgs,
    GrantArgs,
    LinkRemoveArgs,
    LinkUpsertArgs,
    NoArgs,
    OptionalEmailArgs,
    UserStateArgs,
)
from .write import NOTE, apply_op


def users(call: ToolCall, args: OptionalEmailArgs) -> object:
    """One user's view, or every user."""
    if args.email:
        return call.admin.user_view(args.email.lower())
    return call.admin.list_users()


def links(call: ToolCall, args: OptionalEmailArgs) -> object:
    """The links one user sees, or every link."""
    if args.email:
        return call.admin.visible_links(args.email.lower())
    return call.admin.list_links()


def default_roles(call: ToolCall, _args: NoArgs) -> object:
    """The Default roles new users get on first activation."""
    return call.admin.default_roles()


def grant(call: ToolCall, args: GrantArgs) -> object:
    """Permit or forbid an action for a user, group or role."""
    op = GrantPolicy(
        id=args.id,
        effect=args.effect,
        principal=args.principal.ref(),
        action=args.action,
        resource=None if args.resource is None else args.resource.ref(),
        resource_type=args.resource_type,
    )
    return apply_op(call, args, op)


def link_upsert(call: ToolCall, args: LinkUpsertArgs) -> object:
    """Create or replace a landing link."""
    link = LinkRecord(
        id=args.id,
        title=args.title,
        url=args.url,
        icon=args.icon,
        description=args.description,
        roles=args.roles,
        position=args.position,
    )
    return apply_op(call, args, UpsertLink(link=link))


def link_remove(call: ToolCall, args: LinkRemoveArgs) -> object:
    """Delete a landing link."""
    return apply_op(call, args, RemoveLink(id=args.id))


def user_state(call: ToolCall, args: UserStateArgs) -> object:
    """Set a user's state (disabled = denied everywhere)."""
    return apply_op(call, args, SetUserState(email=args.email.lower(), state=args.state))


def default_roles_set(call: ToolCall, args: DefaultRolesSetArgs) -> object:
    """Replace the Default roles."""
    return apply_op(call, args, SetDefaultRoles(roles=args.roles))


def default_roles_apply(call: ToolCall, args: WriteArgs) -> object:
    """Add the missing Default role edges to every non-disabled user."""
    return apply_op(call, args, ApplyDefaultRolesToAll())


USER_READ_TOOLS: tuple[ToolSpec, ...] = (
    tool(
        name="access_users",
        description="Show one user (state, roles, groups) by email, or list all users (read-only).",
        args_model=OptionalEmailArgs,
        run=users,
    ),
    tool(
        name="access_links",
        description="List landing links, or only those one user (email) sees (read-only).",
        args_model=OptionalEmailArgs,
        run=links,
    ),
    tool(
        name="access_default_roles",
        description="Show the Default roles given to a new user on first activation (read-only).",
        args_model=NoArgs,
        run=default_roles,
    ),
)

USER_WRITE_TOOLS: tuple[ToolSpec, ...] = (
    tool(
        name="access_grant",
        description="Permit or forbid a Hermes action (e.g. profile.view) for a user, group or role on one "
        "profile/board or on any of a type." + NOTE,
        args_model=GrantArgs,
        run=grant,
    ),
    tool(
        name="access_link_upsert",
        description="Create or replace a landing link (empty roles = everyone). Links owned by an app cannot "
        "be changed by agents." + NOTE,
        args_model=LinkUpsertArgs,
        run=link_upsert,
    ),
    tool(
        name="access_link_remove",
        description="Delete a landing link (app-owned links cannot be removed by agents)." + NOTE,
        args_model=LinkRemoveArgs,
        run=link_remove,
    ),
    tool(
        name="access_user_state",
        description="Set a user to invited, active or disabled (disabled = denied everywhere)." + NOTE,
        args_model=UserStateArgs,
        run=user_state,
    ),
    tool(
        name="access_default_roles_set",
        description="Replace the Default roles new users get on first activation (not retroactive)." + NOTE,
        args_model=DefaultRolesSetArgs,
        run=default_roles_set,
    ),
    tool(
        name="access_default_roles_apply",
        description="Add the current Default roles to every existing non-disabled user." + NOTE,
        args_model=WriteArgs,
        run=default_roles_apply,
    ),
)
