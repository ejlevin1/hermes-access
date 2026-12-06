"""Write tools: every one builds a ``ChangeSet`` and calls ``AdminApi.apply`` as the calling agent. They need
an approval from the operator; ``dry_run`` (default true) only reports impact and policy tests."""

from __future__ import annotations

from collections.abc import Callable

from hermes_access_admin.domain.changes import (
    AddPolicy,
    AssignMembership,
    ChangeOp,
    ChangeSet,
    RegisterApp,
    RemoveMembership,
    RemovePolicy,
    SetAttr,
    SetPolicyEnabled,
    UnsetAttr,
)
from hermes_access_admin.domain.errors import AccessAdminError, OwnershipError
from hermes_access_client.domain.manifest import parse_manifest

from ..models import (  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
    AppRegisterArgs,
    MembershipArgs,
    PolicyAddArgs,
    PolicyIdArgs,
    SetAttrArgs,
    WriteArgs,
)
from ..runtime import ToolCall, ToolSpec, tool  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only


def apply_op(call: ToolCall, args: WriteArgs, op: ChangeOp) -> object:
    """One ``apply`` as the calling agent; an ownership refusal names the owner (agents never override)."""
    try:
        return call.admin.apply(
            ChangeSet(ops=(op,)), dry_run=args.dry_run, actor=call.actor, reason=args.reason.strip()
        )
    except OwnershipError as exc:
        msg = (
            f"refused: {exc.object} is owned by {exc.owner!r} and agents cannot override ownership "
            "(an operator can with the CLI --override-owner)"
        )
        raise AccessAdminError(msg) from exc


def assign(call: ToolCall, args: MembershipArgs) -> object:
    """Make member a child of parent."""
    return apply_op(call, args, AssignMembership(member=args.member.ref(), parent=args.parent.ref()))


def remove(call: ToolCall, args: MembershipArgs) -> object:
    """Remove the member -> parent edge."""
    return apply_op(call, args, RemoveMembership(member=args.member.ref(), parent=args.parent.ref()))


def set_attr(call: ToolCall, args: SetAttrArgs) -> object:
    """Set or (``unset``) remove an attribute."""
    entity = args.entity.ref()
    if args.unset:
        return apply_op(call, args, UnsetAttr(entity=entity, name=args.name))
    if args.value is None:
        msg = "value is required unless unset is true"
        raise ValueError(msg)
    return apply_op(call, args, SetAttr(entity=entity, name=args.name, value=args.value))


def policy_add(call: ToolCall, args: PolicyAddArgs) -> object:
    """Add a Cedar policy."""
    return apply_op(call, args, AddPolicy(id=args.id, text=args.text, owner=args.owner))


def _policy_enabled(*, enabled: bool) -> Callable[[ToolCall, PolicyIdArgs], object]:
    def run(call: ToolCall, args: PolicyIdArgs) -> object:
        return apply_op(call, args, SetPolicyEnabled(id=args.id, enabled=enabled))

    return run


def policy_remove(call: ToolCall, args: PolicyIdArgs) -> object:
    """Delete a policy."""
    return apply_op(call, args, RemovePolicy(id=args.id))


def app_register(call: ToolCall, args: AppRegisterArgs) -> object:
    """Register or update an app from its manifest."""
    return apply_op(call, args, RegisterApp(manifest=parse_manifest(args.manifest)))


NOTE = " Needs operator approval; dry_run (default true) only reports impact and policy tests, false applies."

WRITE_TOOLS: tuple[ToolSpec, ...] = (
    tool(
        name="access_assign",
        description="Make a member (user/group/role) a child of a parent group or role, granting its access."
        + NOTE,
        args_model=MembershipArgs,
        run=assign,
    ),
    tool(
        name="access_remove",
        description="Remove a membership edge, revoking the access it gave." + NOTE,
        args_model=MembershipArgs,
        run=remove,
    ),
    tool(
        name="access_set_attr",
        description="Set an entity attribute (unset: true removes it)." + NOTE,
        args_model=SetAttrArgs,
        run=set_attr,
    ),
    tool(
        name="access_policy_add",
        description="Add one Cedar policy statement." + NOTE,
        args_model=PolicyAddArgs,
        run=policy_add,
    ),
    tool(
        name="access_policy_enable",
        description="Enable a stored policy so it is published." + NOTE,
        args_model=PolicyIdArgs,
        run=_policy_enabled(enabled=True),
    ),
    tool(
        name="access_policy_disable",
        description="Disable a stored policy (kept, never published)." + NOTE,
        args_model=PolicyIdArgs,
        run=_policy_enabled(enabled=False),
    ),
    tool(
        name="access_policy_remove",
        description="Delete a stored policy." + NOTE,
        args_model=PolicyIdArgs,
        run=policy_remove,
    ),
    tool(
        name="access_app_register",
        description="Register or update an app from its Manifest v1 (schema, default policies, tests)."
        + NOTE,
        args_model=AppRegisterArgs,
        run=app_register,
    ),
)
