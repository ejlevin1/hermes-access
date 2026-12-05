"""Read tools: map args onto ``AdminApi`` queries."""

from __future__ import annotations

from hermes_access_admin.domain.changes import ChangeSet
from hermes_access_admin.domain.reports import CheckRequest
from hermes_access_client.domain.refs import ActionRef, EntityRef

from ..models import OPS_ADAPTER, AuditArgs, CheckArgs, ImpactArgs, ListArgs, ShowArgs  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
from ..runtime import ToolCall, ToolSpec, tool  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only


def show(call: ToolCall, args: ShowArgs) -> object:
    """One entity, policy or app."""
    if args.kind == "policy":
        return call.admin.show_policy(args.id)
    if args.kind == "app":
        return call.admin.show_app(args.id)
    return call.admin.show_entity(args.kind, args.id)


def list_(call: ToolCall, args: ListArgs) -> object:
    """Every entity of a kind, or every policy or app."""
    if args.kind == "policy":
        return call.admin.list_policies()
    if args.kind == "app":
        return call.admin.list_apps()
    return call.admin.list_entities(args.kind)


def check(call: ToolCall, args: CheckArgs) -> object:
    """Decide one request against the store."""
    groups = None if args.groups is None else frozenset(args.groups)
    return call.admin.check(
        CheckRequest(
            email=args.email.lower(),
            groups=groups,
            action=ActionRef.parse(args.action),
            resource=EntityRef.parse(args.resource),
            context=args.context,
        )
    )


def audit(call: ToolCall, args: AuditArgs) -> object:
    """Audit entries, newest first."""
    return call.admin.audit(args.since, args.who)


def impact(call: ToolCall, args: ImpactArgs) -> object:
    """Decisions a change would flip (no write); includes ``changed``."""
    report = call.admin.impact(ChangeSet(ops=OPS_ADAPTER.validate_python(args.ops)))
    return {
        "changed": report.changed,
        "gained": report.gained,
        "lost": report.lost,
        "evaluated": report.evaluated,
    }


READ_TOOLS: tuple[ToolSpec, ...] = (
    tool(
        name="access_show",
        description="Show one user, group, role, profile, board, policy or app (read-only).",
        args_model=ShowArgs,
        run=show,
    ),
    tool(
        name="access_list",
        description="List entities of a kind, or all policies or apps (read-only).",
        args_model=ListArgs,
        run=list_,
    ),
    tool(
        name="access_check",
        description="Ask whether a user may do an action on a resource; returns allow and deciding "
        "policy ids (read-only; omit groups when unknown).",
        args_model=CheckArgs,
        run=check,
    ),
    tool(
        name="access_audit",
        description="List audited access changes, newest first (read-only).",
        args_model=AuditArgs,
        run=audit,
    ),
    tool(
        name="access_impact",
        description="Report which decisions a list of change ops would flip, without writing (read-only).",
        args_model=ImpactArgs,
        run=impact,
    ),
)
