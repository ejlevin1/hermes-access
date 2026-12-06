"""Pure conversions between the API bodies and the admin domain (no I/O)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Final

from hermes_access_admin.domain import changes as ch
from hermes_access_admin.domain.records import LinkRecord
from hermes_access_admin.domain.reports import (
    AppRecord,
    AuditEntry,
    EntityRecord,
    ImpactEntry,
    ImpactReport,
    PolicyRecord,
    PolicyTestResult,
    UserView,
)
from hermes_access_client.domain.access_api import (
    ApiOp,
    AppBody,
    AppLinkBody,
    ApplyDefaultRolesToAllOp,
    AssignMembershipOp,
    AuditEntryBody,
    EntityRefBody,
    GrantPolicyOp,
    GroupBody,
    ImpactBody,
    ImpactEntryBody,
    PolicyBody,
    PolicyTestBody,
    ProvisionUserOp,
    RemoveEntityOp,
    RemoveMembershipOp,
    RemovePolicyOp,
    RoleBody,
    SetDefaultRolesOp,
    SetPolicyEnabledOp,
    SetUserStateOp,
    StoredLinkBody,
    UpsertEntityOp,
    UpsertLinkOp,
    UserBody,
)
from hermes_access_client.domain.refs import CedarValue, EntityRef

from .errors import ApiError

_USER: Final = "Hermes::User"
_WRITABLE_ENTITIES: Final = ("Hermes::Group", "Hermes::Role")
_REMOVABLE_ENTITIES: Final = (*_WRITABLE_ENTITIES, _USER)


def ref(body: EntityRefBody) -> EntityRef:
    """The domain ref of an API ref (user ids are lower-cased emails)."""
    return EntityRef(body.type, body.id.lower() if body.type == _USER else body.id)


def _entity(body: EntityRefBody, allowed: tuple[str, ...], op: str) -> EntityRef:
    if body.type not in allowed:
        raise ApiError(422, "validation", f"{op} accepts only {', '.join(allowed)}")
    return ref(body)


def to_change_op(op: ApiOp) -> ch.ChangeOp:  # noqa: PLR0911, C901 - one branch per allowed op
    """The admin op of the same ``op`` tag."""
    if isinstance(op, AssignMembershipOp):
        return ch.AssignMembership(member=ref(op.member), parent=ref(op.parent))
    if isinstance(op, RemoveMembershipOp):
        return ch.RemoveMembership(member=ref(op.member), parent=ref(op.parent))
    if isinstance(op, UpsertEntityOp):
        attrs: dict[str, CedarValue] = dict(op.attrs)  # pyright: ignore[reportAssignmentType]
        return ch.UpsertEntity(entity=_entity(op.entity, _WRITABLE_ENTITIES, op.op), attrs=attrs)
    if isinstance(op, RemoveEntityOp):
        return ch.RemoveEntity(entity=_entity(op.entity, _REMOVABLE_ENTITIES, op.op))
    if isinstance(op, SetPolicyEnabledOp):
        return ch.SetPolicyEnabled(id=op.id, enabled=op.enabled)
    if isinstance(op, RemovePolicyOp):
        return ch.RemovePolicy(id=op.id)
    if isinstance(op, GrantPolicyOp):
        return ch.GrantPolicy(
            id=op.id,
            effect=op.effect,
            principal=ref(op.principal),
            action=op.action,
            resource=None if op.resource is None else ref(op.resource),
            resource_type=op.resource_type,
        )
    if isinstance(op, ProvisionUserOp):
        return ch.ProvisionUser(email=op.email.lower(), name=op.name, state="invited")
    if isinstance(op, SetUserStateOp):
        return ch.SetUserState(email=op.email.lower(), state=op.state)
    if isinstance(op, SetDefaultRolesOp):
        return ch.SetDefaultRoles(roles=op.roles)
    if isinstance(op, ApplyDefaultRolesToAllOp):
        return ch.ApplyDefaultRolesToAll()
    if isinstance(op, UpsertLinkOp):
        link = op.link
        return ch.UpsertLink(
            link=LinkRecord(
                id=link.id,
                title=link.title,
                url=link.url,
                icon=link.icon,
                description=link.description,
                roles=link.roles,
                position=link.position,
            )
        )
    return ch.RemoveLink(id=op.id)


def _text(attrs: Mapping[str, CedarValue], key: str) -> str:
    value = attrs.get(key)
    return value if isinstance(value, str) else ""


def _parents(record: EntityRecord) -> tuple[str, ...]:
    return tuple(parent.id for parent in record.parents)


def role_body(record: EntityRecord) -> RoleBody:
    """``RoleBody`` of a stored role."""
    return RoleBody(
        id=record.ref.id, description=_text(record.attrs, "description"), parents=_parents(record)
    )


def group_body(record: EntityRecord) -> GroupBody:
    """``GroupBody`` of a stored group."""
    kind = "local" if _text(record.attrs, "kind") == "local" else "entra"
    return GroupBody(id=record.ref.id, kind=kind, name=_text(record.attrs, "name"), parents=_parents(record))


def user_body(view: UserView) -> UserBody:
    """``UserBody`` of an admin user view."""
    return UserBody(
        email=view.email,
        name=view.name,
        state=view.state,
        roles=view.roles,
        groups=view.groups,
        first_seen=view.first_seen,
        last_seen=view.last_seen,
        defaults_applied_at=view.defaults_applied_at,
        owner=view.owner,
    )


def policy_body(record: PolicyRecord) -> PolicyBody:
    """``PolicyBody`` of a stored policy."""
    return PolicyBody(id=record.id, text=record.text, owner=record.owner, enabled=record.enabled)


def app_body(record: AppRecord) -> AppBody:
    """``AppBody`` of a registered app (``manifest_v`` read from the stored manifest JSON)."""
    try:
        version = json.loads(record.manifest_json).get("v", 1)
    except (ValueError, AttributeError):
        version = 1
    return AppBody(
        name=record.name, namespace=record.namespace, manifest_v=version if isinstance(version, int) else 1
    )


def stored_link_body(link: LinkRecord) -> StoredLinkBody:
    """``StoredLinkBody`` of a landing link."""
    return StoredLinkBody(
        id=link.id,
        title=link.title,
        url=link.url,
        icon=link.icon,
        description=link.description,
        roles=link.roles,
        owner=link.owner,
        position=link.position,
    )


def app_link_body(link: LinkRecord) -> AppLinkBody:
    """``AppLinkBody`` (what a user sees; no roles or owner)."""
    return AppLinkBody(
        id=link.id, title=link.title, url=link.url, icon=link.icon, description=link.description
    )


def _ref_body(value: EntityRef) -> EntityRefBody:
    return EntityRefBody.model_validate({"type": value.type, "id": value.id})


def _impact_entry(entry: ImpactEntry) -> ImpactEntryBody:
    return ImpactEntryBody(
        principal=entry.principal,
        action=entry.action.name,
        resource=_ref_body(entry.resource),
        before=entry.before,
        after=entry.after,
    )


def impact_body(report: ImpactReport) -> ImpactBody:
    """``ImpactBody`` of an impact report."""
    return ImpactBody(
        gained=tuple(_impact_entry(e) for e in report.gained),
        lost=tuple(_impact_entry(e) for e in report.lost),
        evaluated=report.evaluated,
    )


def policy_test_body(result: PolicyTestResult) -> PolicyTestBody:
    """``PolicyTestBody`` of a manifest policy test result."""
    return PolicyTestBody(app=result.app, name=result.name, expect=result.expect, passed=result.passed)


def audit_body(entry: AuditEntry) -> AuditEntryBody:
    """``AuditEntryBody`` of an audit row (the op tags only, never the op payloads)."""
    return AuditEntryBody(
        at=entry.at,
        actor_kind=entry.actor.kind,
        actor_name=entry.actor.name,
        via=entry.actor.via,
        reason=entry.reason,
        ops=tuple(op.op for op in entry.change.ops),
        generation=entry.generation,
        outcome=entry.outcome,
    )
