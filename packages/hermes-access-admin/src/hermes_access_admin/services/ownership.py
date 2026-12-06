"""Ownership rule: ``apply`` runs ``check_ownership`` per op before the op logic.

Rows owned by ``app:<name>`` change only through that app's manifest; ``sync:entra`` memberships only through
``SyncEntraGroups``; an override needs a ``cli`` actor with a non-empty ``override_reason`` (audited, never
for web or agent actors). A refusal raises ``OwnershipError``.
"""

from __future__ import annotations

from hermes_access_client.domain.ids import user_id
from hermes_access_client.domain.manifest_v2 import ManifestV2
from hermes_access_client.domain.refs import ROLE_TYPE, USER_TYPE, EntityRef

from hermes_access_admin.domain.changes import (
    Actor,
    AddPolicy,
    ChangeOp,
    ChangeSet,
    RegisterApp,
    RemoveEntity,
    RemoveLink,
    RemoveMembership,
    RemovePolicy,
    UpsertEntity,
    UpsertLink,
)
from hermes_access_admin.domain.errors import OwnershipError
from hermes_access_admin.domain.records import OWNER_ADMIN, app_owner
from hermes_access_admin.domain.reports import StoreState


def _norm(ref: EntityRef) -> EntityRef:
    return EntityRef(ref.type, user_id(ref.id)) if ref.type == USER_TYPE else ref


def _entity_violation(state: StoreState, op: UpsertEntity | RemoveEntity) -> OwnershipError | None:
    ref = _norm(op.entity)
    owner = state.owner_of(ref)
    return None if owner == OWNER_ADMIN else OwnershipError(str(ref), owner, op.op)


def _edge_violation(state: StoreState, op: RemoveMembership) -> OwnershipError | None:
    member, parent = _norm(op.member), _norm(op.parent)
    owner = state.membership_owner(member, parent)
    return None if owner == OWNER_ADMIN else OwnershipError(f"{member} -> {parent}", owner, op.op)


def _policy_violation(state: StoreState, op: AddPolicy | RemovePolicy) -> OwnershipError | None:
    current = next((p for p in state.policies if p.id == op.id), None)
    if current is None or current.owner == OWNER_ADMIN:
        return None
    return OwnershipError(f"policy {op.id}", current.owner, op.op)


def _link_violation(state: StoreState, op: UpsertLink | RemoveLink) -> OwnershipError | None:
    link_id = op.link.id if isinstance(op, UpsertLink) else op.id
    current = next((link for link in state.links if link.id == link_id), None)
    if current is None or current.owner == OWNER_ADMIN:
        return None
    return OwnershipError(f"link {link_id}", current.owner, op.op)


def _register_violation(state: StoreState, op: RegisterApp) -> OwnershipError | None:
    manifest = op.manifest
    if not isinstance(manifest, ManifestV2):
        return None
    me = app_owner(manifest.app)
    for decl in manifest.roles:
        owner = state.owner_of(EntityRef(ROLE_TYPE, decl.id))
        has_role = any(e.ref == EntityRef(ROLE_TYPE, decl.id) for e in state.entities)
        if has_role and owner != me:
            return OwnershipError(f"role {decl.id}", owner, op.op)
    if manifest.launcher is not None:
        current = next((link for link in state.links if link.id == manifest.app), None)
        if current is not None and current.owner != me:
            return OwnershipError(f"link {manifest.app}", current.owner, op.op)
    return None


def violation_of(state: StoreState, op: ChangeOp) -> OwnershipError | None:
    """The ``OwnershipError`` ``op`` would raise without an override, None when it touches only own rows."""
    if isinstance(op, UpsertEntity | RemoveEntity):
        return _entity_violation(state, op)
    if isinstance(op, RemoveMembership):
        return _edge_violation(state, op)
    if isinstance(op, AddPolicy | RemovePolicy):
        return _policy_violation(state, op)
    if isinstance(op, UpsertLink | RemoveLink):
        return _link_violation(state, op)
    if isinstance(op, RegisterApp):
        return _register_violation(state, op)
    return None


def may_override(actor: Actor) -> bool:
    """Break-glass: only a ``cli`` actor with a non-empty ``override_reason``."""
    return actor.kind == "cli" and bool(actor.override_reason and actor.override_reason.strip())


def check_ownership(state: StoreState, op: ChangeOp, actor: Actor) -> None:
    """Raise ``OwnershipError(object, owner, op)`` when ``actor`` may not apply ``op`` to ``state``."""
    problem = violation_of(state, op)
    if problem is not None and not may_override(actor):
        raise problem


def overridden(state: StoreState, change: ChangeSet, actor: Actor) -> tuple[str, ...]:
    """The objects of ``change`` that only the actor's override lets through (for the audit row)."""
    if not may_override(actor):
        return ()
    problems = (violation_of(state, op) for op in change.ops)
    return tuple(f"{p.op} {p.object} ({p.owner})" for p in problems if p is not None)
