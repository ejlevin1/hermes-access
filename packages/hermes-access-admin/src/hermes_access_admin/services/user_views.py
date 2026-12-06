"""``UserView`` of a user in a ``StoreState`` (direct roles and groups, v2 info)."""

from __future__ import annotations

from hermes_access_client.domain.ids import user_id
from hermes_access_client.domain.refs import GROUP_TYPE, ROLE_TYPE, USER_TYPE, EntityRef

from hermes_access_admin.domain.errors import NotFoundError
from hermes_access_admin.domain.records import UserInfo
from hermes_access_admin.domain.reports import EntityRecord, StoreState, UserView


def _view(state: StoreState, entity: EntityRecord) -> UserView:
    info = state.user(entity.ref.id) or UserInfo(email=entity.ref.id)
    return UserView(
        email=info.email,
        state=info.state,
        name=info.name,
        roles=tuple(sorted(p.id for p in entity.parents if p.type == ROLE_TYPE)),
        groups=tuple(sorted(p.id for p in entity.parents if p.type == GROUP_TYPE)),
        first_seen=info.first_seen,
        last_seen=info.last_seen,
        defaults_applied_at=info.defaults_applied_at,
        owner=state.owner_of(entity.ref),
    )


def find_user(state: StoreState, email: str) -> UserView | None:
    """The view of ``email`` (any case), None when the store has no such user."""
    ref = EntityRef(USER_TYPE, user_id(email))
    entity = next((e for e in state.entities if e.ref == ref), None)
    return _view(state, entity) if entity is not None else None


def user_view_of(state: StoreState, email: str) -> UserView:
    """The view of ``email``; ``NotFoundError`` when absent."""
    view = find_user(state, email)
    if view is None:
        raise NotFoundError(f"no such user: {email}")
    return view


def all_user_views(state: StoreState) -> tuple[UserView, ...]:
    """Every user, sorted by email."""
    return tuple(
        sorted((_view(state, e) for e in state.entities if e.ref.type == USER_TYPE), key=lambda v: v.email)
    )


def needs_provisioning(state: StoreState, email: str) -> bool:
    """True when a first visit of ``email`` creates or activates it (so ``provision`` writes)."""
    view = find_user(state, email)
    return (
        view is None
        or view.state == "invited"
        or (view.state == "active" and view.defaults_applied_at is None)
    )
