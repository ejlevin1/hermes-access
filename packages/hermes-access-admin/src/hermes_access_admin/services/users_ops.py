"""Store v2 user ops on a ``WorkingState``.

``provision_user``: create or activate the user (``invited`` -> ``active``), record name and first_seen,
and on the first activation assign the Default roles once (``defaults_applied_at``). ``set_user_state``:
existing users only. ``set_default_roles``: every id must name a role. ``apply_default_roles_to_all``:
admin-owned memberships for every non-disabled user. ``register_app_roles``: a v2 manifest's roles
(owner ``app:<name>``) and launcher link; ``remove_app_objects`` drops them again.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

from hermes_access_client.domain.ids import user_id
from hermes_access_client.domain.manifest_v2 import ManifestV2
from hermes_access_client.domain.refs import ROLE_TYPE, USER_TYPE, EntityRef

from hermes_access_admin.domain.changes import (
    ApplyDefaultRolesToAll,
    ProvisionUser,
    SetDefaultRoles,
    SetUserState,
)
from hermes_access_admin.domain.errors import ConflictError, NotFoundError
from hermes_access_admin.domain.records import OWNER_ADMIN, LinkRecord, UserInfo, app_owner
from hermes_access_admin.services.working import WorkingEntity, WorkingState, default_attrs

_UNTIMED = datetime(1970, 1, 1, tzinfo=UTC)
"""Stands in for ``ProvisionUser.at`` when an op carries no time (it only marks 'Default roles applied')."""


def _give_defaults(work: WorkingState, user: EntityRef) -> None:
    entity = work.ensure(user)
    for role_id in work.default_roles:
        role = EntityRef(ROLE_TYPE, role_id)
        if role in work.entities and role not in entity.parents:
            entity.parents.append(role)


def _activate(work: WorkingState, info: UserInfo, at: datetime | None) -> UserInfo:
    """``info`` (state active) with Default roles applied once."""
    if info.defaults_applied_at is not None:
        return info
    _give_defaults(work, EntityRef(USER_TYPE, info.email))
    return replace(info, defaults_applied_at=at or _UNTIMED)


def provision_user(work: WorkingState, op: ProvisionUser) -> None:
    """Create or activate ``op.email`` (Default roles once, on first activation)."""
    email = user_id(op.email)
    ref = EntityRef(USER_TYPE, email)
    work.ensure(ref)
    info = work.users.get(email) or UserInfo(email=email, state="invited", defaults_applied_at=None)
    if info.state == "disabled":
        return
    info = replace(info, name=op.name or info.name)
    if op.state == "active" or info.state == "active":
        info = replace(
            info,
            state="active",
            first_seen=info.first_seen or op.at,
            last_seen=op.at or info.last_seen,
        )
        info = _activate(work, info, op.at)
    work.users[email] = info


def set_user_state(work: WorkingState, op: SetUserState) -> None:
    """Set an existing user's state; ``NotFoundError`` when the user is unknown."""
    email = user_id(op.email)
    if EntityRef(USER_TYPE, email) not in work.entities:
        raise NotFoundError(f"no such user: {email}")
    info = work.users.get(email) or UserInfo(email=email, defaults_applied_at=None)
    work.users[email] = replace(info, state=op.state)


def set_default_roles(work: WorkingState, op: SetDefaultRoles) -> None:
    """Replace the Default roles; ``NotFoundError`` for an unknown role id."""
    for role_id in op.roles:
        if EntityRef(ROLE_TYPE, role_id) not in work.entities:
            raise NotFoundError(f"no such role: {role_id}")
    work.default_roles = list(dict.fromkeys(op.roles))


def apply_default_roles_to_all(work: WorkingState, op: ApplyDefaultRolesToAll) -> None:
    """Assign the Default roles to every non-disabled user (existing edges keep their owner)."""
    del op
    for ref in [r for r in work.entities if r.type == USER_TYPE]:
        info = work.users.get(ref.id)
        if info is None or info.state != "disabled":
            _give_defaults(work, ref)


def _declare_role(work: WorkingState, manifest: ManifestV2, owner: str, role_id: str) -> None:
    decl = next(r for r in manifest.roles if r.id == role_id)
    ref = EntityRef(ROLE_TYPE, decl.id)
    entity = work.entities.get(ref)
    if entity is None:
        entity = work.entities[ref] = WorkingEntity(default_attrs(ref))
    entity.attrs = {**entity.attrs, "description": decl.description}
    entity.gone = False
    work.entity_owners[ref] = owner
    own_edges = {p for p in entity.parents if work.membership_owners.get((ref, p)) == owner}
    entity.parents = [p for p in entity.parents if p not in own_edges]
    for parent_id in decl.parents:
        parent = EntityRef(ROLE_TYPE, parent_id)
        if parent == ref or ref in work.ancestors(parent):
            raise ConflictError(f"role {decl.id!r} of app {manifest.app!r} would make a cycle")
        work.ensure(parent)
        if parent not in entity.parents:
            entity.parents.append(parent)
        work.membership_owners[(ref, parent)] = owner


def _drop_stale_roles(work: WorkingState, owner: str, keep: set[str]) -> None:
    stale = [
        ref
        for ref, who in work.entity_owners.items()
        if who == owner and ref.type == ROLE_TYPE and ref.id not in keep
    ]
    for ref in stale:
        work.forget(ref)


def remove_app_objects(work: WorkingState, app: str) -> None:
    """Drop every role and link owned by ``app:<app>`` (what ``RemoveApp`` takes with the app)."""
    owner = app_owner(app)
    _drop_stale_roles(work, owner, set())
    work.links = {k: link for k, link in work.links.items() if link.owner != owner}


def register_app_roles(work: WorkingState, manifest: ManifestV2) -> None:
    """Create or update the roles a v2 manifest declares (owner ``app:<name>``) and its launcher link;
    roles and the link the app no longer declares go away, rows of other owners are never touched."""
    owner = app_owner(manifest.app)
    declared = [r.id for r in manifest.roles]
    for role_id in declared:
        current = work.entity_owners.get(EntityRef(ROLE_TYPE, role_id), OWNER_ADMIN)
        if EntityRef(ROLE_TYPE, role_id) in work.entities and current != owner:
            raise ConflictError(f"role {role_id!r} is owned by {current!r}, not {owner!r}")
    _drop_stale_roles(work, owner, set(declared))
    for role_id in declared:
        _declare_role(work, manifest, owner, role_id)
    launcher = manifest.launcher
    previous = work.links.get(manifest.app)
    if previous is not None and previous.owner != owner:
        raise ConflictError(f"link {manifest.app!r} is owned by {previous.owner!r}, not {owner!r}")
    if launcher is None:
        work.links.pop(manifest.app, None)
        return
    work.links[manifest.app] = LinkRecord(
        id=manifest.app,
        title=launcher.title,
        url=launcher.url,
        icon=launcher.icon,
        description=launcher.description,
        roles=launcher.roles,
        owner=owner,
        position=previous.position if previous is not None else 0,
    )
