"""Pure semantics of a ``ChangeSet``: ``apply_change(state, change)`` returns the would-be ``StoreState``.

The SQLite repository applies a change by running this on the state it reads inside its transaction, so the
store, validation, impact and tests all agree on what a change means.
"""

from __future__ import annotations

from hermes_access_client.domain.ids import user_id
from hermes_access_client.domain.manifest_v2 import ManifestV2
from hermes_access_client.domain.refs import (
    BOARD_TYPE,
    GROUP_TYPE,
    HERMES_NAMESPACE,
    PROFILE_TYPE,
    ROLE_TYPE,
    USER_TYPE,
    EntityRef,
)

from hermes_access_admin.domain.changes import (
    AddPolicy,
    ApplyDefaultRolesToAll,
    AssignMembership,
    ChangeOp,
    ChangeSet,
    GrantPolicy,
    MarkGone,
    ProvisionUser,
    RegisterApp,
    RemoveApp,
    RemoveEntity,
    RemoveLink,
    RemoveMembership,
    RemovePolicy,
    SetAttr,
    SetDefaultRoles,
    SetPolicyEnabled,
    SetUserState,
    SyncEntraGroups,
    UnsetAttr,
    UpsertEntity,
    UpsertLink,
)
from hermes_access_admin.domain.errors import ConflictError, NotFoundError
from hermes_access_admin.domain.records import OWNER_ADMIN, OWNER_APP_PREFIX
from hermes_access_admin.domain.reports import AppRecord, EntityKind, PolicyRecord, StoreState
from hermes_access_admin.services import users_ops
from hermes_access_admin.services.grants import entra, links, policy
from hermes_access_admin.services.working import WorkingEntity, WorkingState, default_attrs

KIND_TYPES: dict[str, str] = {
    "user": USER_TYPE,
    "group": GROUP_TYPE,
    "role": ROLE_TYPE,
    "profile": PROFILE_TYPE,
    "board": BOARD_TYPE,
}
_MEMBER_PAIRS = {
    (USER_TYPE, GROUP_TYPE),
    (USER_TYPE, ROLE_TYPE),
    (GROUP_TYPE, ROLE_TYPE),
    (ROLE_TYPE, ROLE_TYPE),
}


def type_of(kind: EntityKind) -> str:
    """The Cedar entity type of an admin ``EntityKind``."""
    return KIND_TYPES[kind]


def normalise(ref: EntityRef) -> EntityRef:
    """Users are keyed by lower-case email; every other ref is unchanged."""
    return EntityRef(ref.type, user_id(ref.id)) if ref.type == USER_TYPE else ref


def _assign(work: WorkingState, op: AssignMembership) -> None:
    member, parent = normalise(op.member), normalise(op.parent)
    if (member.type, parent.type) not in _MEMBER_PAIRS:
        raise ConflictError(f"{member} cannot be a member of {parent}")
    if member == parent or member in work.ancestors(parent):
        raise ConflictError(f"membership {member} -> {parent} would make a cycle")
    child = work.ensure(member)
    work.ensure(parent)
    if parent not in child.parents:
        child.parents.append(parent)
        work.membership_owners.pop((member, parent), None)


def _unassign(work: WorkingState, op: RemoveMembership) -> None:
    member, parent = normalise(op.member), normalise(op.parent)
    child = work.require(member)
    if parent not in child.parents:
        raise NotFoundError(f"{member} is not a member of {parent}")
    child.parents.remove(parent)
    work.membership_owners.pop((member, parent), None)


def _upsert(work: WorkingState, op: UpsertEntity) -> None:
    ref = normalise(op.entity)
    if ref.type not in KIND_TYPES.values():
        raise ConflictError(
            f"{ref}: only {HERMES_NAMESPACE}:: users, groups, roles, profiles and boards are stored"
        )
    attrs = {**default_attrs(ref), **op.attrs}
    existing = work.entities.get(ref)
    if existing is None:
        work.entities[ref] = WorkingEntity(attrs)
    else:
        existing.attrs = attrs
        existing.gone = False


def _remove_entity(work: WorkingState, op: RemoveEntity) -> None:
    ref = normalise(op.entity)
    work.require(ref)
    work.forget(ref)


def _apply_entity_op(work: WorkingState, op: ChangeOp) -> bool:
    if isinstance(op, AssignMembership):
        _assign(work, op)
    elif isinstance(op, RemoveMembership):
        _unassign(work, op)
    elif isinstance(op, SetAttr):
        work.require(normalise(op.entity)).attrs[op.name] = op.value
    elif isinstance(op, UnsetAttr):
        attrs = work.require(normalise(op.entity)).attrs
        if op.name not in attrs:
            raise NotFoundError(f"{op.entity} has no attribute {op.name!r}")
        del attrs[op.name]
    elif isinstance(op, UpsertEntity):
        _upsert(work, op)
    elif isinstance(op, RemoveEntity):
        _remove_entity(work, op)
    elif isinstance(op, MarkGone):
        work.require(op.entity).gone = op.gone
    else:
        return False
    return True


def _check_owner(work: WorkingState, owner: str) -> None:
    if owner == OWNER_ADMIN:
        return
    if not owner.startswith(OWNER_APP_PREFIX) or owner.removeprefix(OWNER_APP_PREFIX) not in work.apps:
        raise ConflictError(f"policy owner {owner!r} must be 'admin' or 'app:<registered app>'")


def _require_policy(work: WorkingState, policy_id: str) -> PolicyRecord:
    policy = work.policies.get(policy_id)
    if policy is None:
        raise NotFoundError(f"no such policy: {policy_id}")
    return policy


def _register(work: WorkingState, op: RegisterApp) -> None:
    manifest = op.manifest
    if manifest.namespace == HERMES_NAMESPACE:
        raise ConflictError(f"app {manifest.app!r}: namespace {HERMES_NAMESPACE!r} is reserved")
    for other in work.apps.values():
        if other.namespace == manifest.namespace and other.name != manifest.app:
            raise ConflictError(f"namespace {manifest.namespace!r} already belongs to app {other.name!r}")
    work.apps[manifest.app] = AppRecord(
        name=manifest.app,
        namespace=manifest.namespace,
        manifest_json=manifest.model_dump_json(by_alias=True),
    )
    owner = f"{OWNER_APP_PREFIX}{manifest.app}"
    for default in manifest.default_policies:
        current = work.policies.get(default.id)
        if current is not None and current.owner != owner:
            raise ConflictError(f"policy {default.id!r} is owned by {current.owner!r}, not {owner!r}")
        if current is None:
            work.policies[default.id] = PolicyRecord(id=default.id, text=default.text, owner=owner)
    if isinstance(manifest, ManifestV2):
        users_ops.register_app_roles(work, manifest)


def _apply_policy_op(work: WorkingState, op: ChangeOp) -> None:
    if isinstance(op, AddPolicy):
        if op.id in work.policies:
            raise ConflictError(f"policy {op.id!r} already exists")
        _check_owner(work, op.owner)
        work.policies[op.id] = PolicyRecord(id=op.id, text=op.text, owner=op.owner)
    elif isinstance(op, SetPolicyEnabled):
        old = _require_policy(work, op.id)
        work.policies[op.id] = PolicyRecord(id=old.id, text=old.text, owner=old.owner, enabled=op.enabled)
    elif isinstance(op, RemovePolicy):
        _require_policy(work, op.id)
        del work.policies[op.id]
    elif isinstance(op, RegisterApp):
        _register(work, op)
    elif isinstance(op, RemoveApp):
        if op.name not in work.apps:
            raise NotFoundError(f"no such app: {op.name}")
        del work.apps[op.name]
        users_ops.remove_app_objects(work, op.name)
        owner = f"{OWNER_APP_PREFIX}{op.name}"
        work.policies = {k: p for k, p in work.policies.items() if p.owner != owner}


def _apply_user_op(work: WorkingState, op: ChangeOp) -> bool:
    """Store v2 ops: users and Default roles (``users_ops``), grants, links and Entra sync (``grants``)."""
    if isinstance(op, ProvisionUser):
        users_ops.provision_user(work, op)
    elif isinstance(op, SetUserState):
        users_ops.set_user_state(work, op)
    elif isinstance(op, SetDefaultRoles):
        users_ops.set_default_roles(work, op)
    elif isinstance(op, ApplyDefaultRolesToAll):
        users_ops.apply_default_roles_to_all(work, op)
    elif isinstance(op, GrantPolicy):
        policy.grant_policy(work, op)
    elif isinstance(op, UpsertLink):
        links.upsert_link(work, op)
    elif isinstance(op, RemoveLink):
        links.remove_link(work, op)
    elif isinstance(op, SyncEntraGroups):
        entra.sync_entra_groups(work, op)
    else:
        return False
    return True


def apply_change(state: StoreState, change: ChangeSet) -> StoreState:
    """The state after every op of ``change``; raises ``NotFoundError``/``ConflictError``, nothing mutated."""
    work = WorkingState(state)
    for op in change.ops:
        if not (_apply_entity_op(work, op) or _apply_user_op(work, op)):
            _apply_policy_op(work, op)
    return work.freeze()
