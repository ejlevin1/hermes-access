"""``WorkingState``: a mutable copy of a ``StoreState`` that ops are applied to, then frozen again.

Shared by ``state_ops`` (dispatch, entity and policy ops), ``users_ops`` and ``grants/*`` so every op of a
change sees the same working copy. Rows the ops did not touch keep their v2 facts (owners, user info,
Default roles, links) unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from hermes_access_client.domain.ids import LOCAL_GROUP_PREFIX
from hermes_access_client.domain.refs import (
    GROUP_TYPE,
    PROFILE_TYPE,
    ROLE_TYPE,
    USER_TYPE,
    CedarValue,
    EntityRef,
)

from hermes_access_admin.domain.errors import NotFoundError
from hermes_access_admin.domain.records import OWNER_ADMIN, EntityOwner, LinkRecord, MembershipOwner, UserInfo
from hermes_access_admin.domain.reports import EntityRecord, StoreState

AUTO_CREATED = (USER_TYPE, GROUP_TYPE, ROLE_TYPE)
"""Entity types a membership op creates on first mention."""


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
class WorkingEntity:
    """One entity being changed: attributes, direct parents, gone flag."""

    attrs: dict[str, CedarValue]
    parents: list[EntityRef] = field(default_factory=list[EntityRef])
    gone: bool = False


class WorkingState:
    """A mutable copy of a ``StoreState`` (``freeze`` returns the new ``StoreState``)."""

    def __init__(self, state: StoreState) -> None:
        self.generation = state.generation
        self.entities = {e.ref: WorkingEntity(dict(e.attrs), list(e.parents), e.gone) for e in state.entities}
        self.policies = {p.id: p for p in state.policies}
        self.apps = {a.name: a for a in state.apps}
        self.users: dict[str, UserInfo] = {u.email: u for u in state.users}
        self.entity_owners: dict[EntityRef, str] = {o.ref: o.owner for o in state.entity_owners}
        self.membership_owners: dict[tuple[EntityRef, EntityRef], str] = {
            (o.member, o.parent): o.owner for o in state.membership_owners
        }
        self.default_roles: list[str] = list(state.default_roles)
        self.links: dict[str, LinkRecord] = {link.id: link for link in state.links}

    def freeze(self) -> StoreState:
        """The state as an immutable ``StoreState`` (sorted, so equal states compare equal)."""
        entities = tuple(
            EntityRecord(ref=ref, attrs=ent.attrs, parents=tuple(ent.parents), gone=ent.gone)
            for ref, ent in sorted(self.entities.items(), key=lambda kv: (kv[0].type, kv[0].id))
        )
        return StoreState(
            generation=self.generation,
            entities=entities,
            policies=tuple(self.policies[k] for k in sorted(self.policies)),
            apps=tuple(self.apps[k] for k in sorted(self.apps)),
            users=tuple(self.users[k] for k in sorted(self.users)),
            entity_owners=self._frozen_entity_owners(),
            membership_owners=self._frozen_membership_owners(),
            default_roles=tuple(self.default_roles),
            links=tuple(sorted(self.links.values(), key=lambda link: (link.position, link.id))),
        )

    def _frozen_entity_owners(self) -> tuple[EntityOwner, ...]:
        live = (
            item for item in self.entity_owners.items() if item[0] in self.entities and item[1] != OWNER_ADMIN
        )
        return tuple(
            EntityOwner(ref=ref, owner=owner)
            for ref, owner in sorted(live, key=lambda kv: (kv[0].type, kv[0].id))
        )

    def _frozen_membership_owners(self) -> tuple[MembershipOwner, ...]:
        edges = sorted(
            self.membership_owners.items(),
            key=lambda kv: (kv[0][0].type, kv[0][0].id, kv[0][1].type, kv[0][1].id),
        )
        return tuple(
            MembershipOwner(member=member, parent=parent, owner=owner)
            for (member, parent), owner in edges
            if owner != OWNER_ADMIN and self._has_edge(member, parent)
        )

    def _has_edge(self, member: EntityRef, parent: EntityRef) -> bool:
        entity = self.entities.get(member)
        return entity is not None and parent in entity.parents

    def require(self, ref: EntityRef) -> WorkingEntity:
        """The entity ``ref``; ``NotFoundError`` when absent."""
        entity = self.entities.get(ref)
        if entity is None:
            raise NotFoundError(f"no such entity: {ref}")
        return entity

    def ensure(self, ref: EntityRef) -> WorkingEntity:
        """The entity ``ref``, created with default attributes for users, groups and roles."""
        entity = self.entities.get(ref)
        if entity is not None:
            return entity
        if ref.type not in AUTO_CREATED:
            raise NotFoundError(f"no such entity: {ref}")
        entity = WorkingEntity(default_attrs(ref))
        self.entities[ref] = entity
        return entity

    def forget(self, ref: EntityRef) -> None:
        """Remove ``ref``, every edge to or from it and their recorded owners."""
        self.entities.pop(ref, None)
        self.entity_owners.pop(ref, None)
        if ref.type == USER_TYPE:
            self.users.pop(ref.id, None)
        for entity in self.entities.values():
            entity.parents = [p for p in entity.parents if p != ref]
        self.membership_owners = {
            edge: owner for edge, owner in self.membership_owners.items() if ref not in edge
        }

    def ancestors(self, ref: EntityRef) -> set[EntityRef]:
        """Every transitive parent of ``ref``."""
        seen: set[EntityRef] = set()
        todo = [ref]
        while todo:
            ent = self.entities.get(todo.pop())
            for parent in ent.parents if ent else ():
                if parent not in seen:
                    seen.add(parent)
                    todo.append(parent)
        return seen
