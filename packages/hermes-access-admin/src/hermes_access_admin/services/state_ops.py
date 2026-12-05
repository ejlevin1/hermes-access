"""Pure semantics of a ``ChangeSet``: ``apply_change(state, change)`` returns the would-be ``StoreState``.

The SQLite repository applies a change by running this on the state it reads inside its transaction, so the
store, validation, impact and tests all agree on what a change means.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hermes_access_client.domain.ids import LOCAL_GROUP_PREFIX, user_id
from hermes_access_client.domain.refs import (
    BOARD_TYPE,
    GROUP_TYPE,
    HERMES_NAMESPACE,
    PROFILE_TYPE,
    ROLE_TYPE,
    USER_TYPE,
    CedarValue,
    EntityRef,
)

from hermes_access_admin.domain.changes import (
    AddPolicy,
    AssignMembership,
    ChangeOp,
    ChangeSet,
    MarkGone,
    RegisterApp,
    RemoveApp,
    RemoveEntity,
    RemoveMembership,
    RemovePolicy,
    SetAttr,
    SetPolicyEnabled,
    UnsetAttr,
    UpsertEntity,
)
from hermes_access_admin.domain.errors import ConflictError, NotFoundError
from hermes_access_admin.domain.reports import AppRecord, EntityKind, EntityRecord, PolicyRecord, StoreState

KIND_TYPES: dict[str, str] = {
    "user": USER_TYPE,
    "group": GROUP_TYPE,
    "role": ROLE_TYPE,
    "profile": PROFILE_TYPE,
    "board": BOARD_TYPE,
}
OWNER_ADMIN = "admin"
OWNER_APP_PREFIX = "app:"
_MEMBER_PAIRS = {
    (USER_TYPE, GROUP_TYPE),
    (USER_TYPE, ROLE_TYPE),
    (GROUP_TYPE, ROLE_TYPE),
    (ROLE_TYPE, ROLE_TYPE),
}
_AUTO_CREATED = (USER_TYPE, GROUP_TYPE, ROLE_TYPE)


def type_of(kind: EntityKind) -> str:
    """The Cedar entity type of an admin ``EntityKind``."""
    return KIND_TYPES[kind]


def normalise(ref: EntityRef) -> EntityRef:
    """Users are keyed by lower-case email; every other ref is unchanged."""
    return EntityRef(ref.type, user_id(ref.id)) if ref.type == USER_TYPE else ref


def default_attrs(ref: EntityRef) -> dict[str, CedarValue]:
    """The attributes a new entity of ``ref.type`` starts with (every required schema attribute)."""
    if ref.type == USER_TYPE:
        return {"email": ref.id, "attrs": []}
    if ref.type == GROUP_TYPE:
        local = ref.id.startswith(LOCAL_GROUP_PREFIX)
        return {"kind": "local" if local else "entra", "name": ref.id.removeprefix(LOCAL_GROUP_PREFIX)}
    if ref.type == ROLE_TYPE:
        return {"description": ""}
    if ref.type == PROFILE_TYPE:
        return {"tier": "standard", "risk": "none", "tags": [], "description": ""}
    return {"tags": []}


@dataclass(slots=True)
class _Entity:
    attrs: dict[str, CedarValue]
    parents: list[EntityRef] = field(default_factory=list[EntityRef])
    gone: bool = False


class _Working:
    """A mutable copy of a ``StoreState`` that ops are applied to, then frozen again."""

    def __init__(self, state: StoreState) -> None:
        self.generation = state.generation
        self.entities = {e.ref: _Entity(dict(e.attrs), list(e.parents), e.gone) for e in state.entities}
        self.policies = {p.id: p for p in state.policies}
        self.apps = {a.name: a for a in state.apps}

    def freeze(self) -> StoreState:
        entities = tuple(
            EntityRecord(ref=ref, attrs=ent.attrs, parents=tuple(ent.parents), gone=ent.gone)
            for ref, ent in sorted(self.entities.items(), key=lambda kv: (kv[0].type, kv[0].id))
        )
        return StoreState(
            generation=self.generation,
            entities=entities,
            policies=tuple(self.policies[k] for k in sorted(self.policies)),
            apps=tuple(self.apps[k] for k in sorted(self.apps)),
        )

    def require(self, ref: EntityRef) -> _Entity:
        entity = self.entities.get(ref)
        if entity is None:
            raise NotFoundError(f"no such entity: {ref}")
        return entity

    def ensure(self, ref: EntityRef) -> _Entity:
        entity = self.entities.get(ref)
        if entity is not None:
            return entity
        if ref.type not in _AUTO_CREATED:
            raise NotFoundError(f"no such entity: {ref}")
        entity = _Entity(default_attrs(ref))
        self.entities[ref] = entity
        return entity

    def ancestors(self, ref: EntityRef) -> set[EntityRef]:
        seen: set[EntityRef] = set()
        todo = [ref]
        while todo:
            ent = self.entities.get(todo.pop())
            for parent in ent.parents if ent else ():
                if parent not in seen:
                    seen.add(parent)
                    todo.append(parent)
        return seen


def _assign(work: _Working, op: AssignMembership) -> None:
    member, parent = normalise(op.member), normalise(op.parent)
    if (member.type, parent.type) not in _MEMBER_PAIRS:
        raise ConflictError(f"{member} cannot be a member of {parent}")
    if member == parent or member in work.ancestors(parent):
        raise ConflictError(f"membership {member} -> {parent} would make a cycle")
    child = work.ensure(member)
    work.ensure(parent)
    if parent not in child.parents:
        child.parents.append(parent)


def _unassign(work: _Working, op: RemoveMembership) -> None:
    member, parent = normalise(op.member), normalise(op.parent)
    child = work.require(member)
    if parent not in child.parents:
        raise NotFoundError(f"{member} is not a member of {parent}")
    child.parents.remove(parent)


def _upsert(work: _Working, op: UpsertEntity) -> None:
    ref = normalise(op.entity)
    if ref.type not in KIND_TYPES.values():
        raise ConflictError(
            f"{ref}: only {HERMES_NAMESPACE}:: users, groups, roles, profiles and boards are stored"
        )
    attrs = {**default_attrs(ref), **op.attrs}
    existing = work.entities.get(ref)
    if existing is None:
        work.entities[ref] = _Entity(attrs)
    else:
        existing.attrs = attrs
        existing.gone = False


def _remove_entity(work: _Working, op: RemoveEntity) -> None:
    ref = normalise(op.entity)
    work.require(ref)
    del work.entities[ref]
    for ent in work.entities.values():
        ent.parents = [p for p in ent.parents if p != ref]


def _apply_entity_op(work: _Working, op: ChangeOp) -> bool:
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


def _check_owner(work: _Working, owner: str) -> None:
    if owner == OWNER_ADMIN:
        return
    if not owner.startswith(OWNER_APP_PREFIX) or owner.removeprefix(OWNER_APP_PREFIX) not in work.apps:
        raise ConflictError(f"policy owner {owner!r} must be 'admin' or 'app:<registered app>'")


def _require_policy(work: _Working, policy_id: str) -> PolicyRecord:
    policy = work.policies.get(policy_id)
    if policy is None:
        raise NotFoundError(f"no such policy: {policy_id}")
    return policy


def _register(work: _Working, op: RegisterApp) -> None:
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


def _apply_policy_op(work: _Working, op: ChangeOp) -> None:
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
        owner = f"{OWNER_APP_PREFIX}{op.name}"
        work.policies = {k: p for k, p in work.policies.items() if p.owner != owner}


def apply_change(state: StoreState, change: ChangeSet) -> StoreState:
    """The state after every op of ``change``; raises ``NotFoundError``/``ConflictError``, nothing mutated."""
    work = _Working(state)
    for op in change.ops:
        if not _apply_entity_op(work, op):
            _apply_policy_op(work, op)
    return work.freeze()
