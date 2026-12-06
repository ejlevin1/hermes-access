"""``SyncEntraGroups``: replace a user's ``sync:entra`` memberships."""

from __future__ import annotations

from hermes_access_client.domain.ids import user_id
from hermes_access_client.domain.refs import GROUP_TYPE, USER_TYPE, EntityRef

from hermes_access_admin.domain.changes import SyncEntraGroups
from hermes_access_admin.domain.errors import NotFoundError
from hermes_access_admin.domain.records import OWNER_SYNC_ENTRA
from hermes_access_admin.services.working import WorkingEntity, WorkingState


def _upsert_group(work: WorkingState, ref: EntityRef, name: str) -> None:
    existing = work.entities.get(ref)
    if existing is None:
        work.entities[ref] = WorkingEntity({"kind": "entra", "name": name})
    elif existing.attrs.get("kind") == "entra":
        existing.attrs["name"] = name


def sync_entra_groups(work: WorkingState, op: SyncEntraGroups) -> None:
    """Make the user's ``sync:entra`` group edges exactly ``op.groups`` (other owners untouched)."""
    user = EntityRef(USER_TYPE, user_id(op.email))
    entity = work.entities.get(user)
    if entity is None:
        raise NotFoundError(f"no such user: {op.email}")
    wanted = {EntityRef(GROUP_TYPE, g.id) for g in op.groups}
    stale = [
        p
        for p in entity.parents
        if p.type == GROUP_TYPE
        and work.membership_owners.get((user, p)) == OWNER_SYNC_ENTRA
        and p not in wanted
    ]
    for parent in stale:
        entity.parents.remove(parent)
        del work.membership_owners[(user, parent)]
    for group in op.groups:
        ref = EntityRef(GROUP_TYPE, group.id)
        _upsert_group(work, ref, group.name)
        if ref not in entity.parents:
            entity.parents.append(ref)
            work.membership_owners[(user, ref)] = OWNER_SYNC_ENTRA
