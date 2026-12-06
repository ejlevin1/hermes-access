"""Landing links: ``UpsertLink``/``RemoveLink`` and ``visible_links``."""

from __future__ import annotations

from urllib.parse import urlsplit

from hermes_access_client.domain.refs import ROLE_TYPE, USER_TYPE, EntityRef

from hermes_access_admin.domain.changes import RemoveLink, UpsertLink
from hermes_access_admin.domain.errors import NotFoundError, ValidationFailedError
from hermes_access_admin.domain.records import LinkRecord
from hermes_access_admin.domain.reports import StoreState
from hermes_access_admin.services.working import WorkingState

_SCHEMES = ("http", "https")


def _check_link(work: WorkingState, link: LinkRecord) -> None:
    if not link.id.strip():
        raise ValidationFailedError("id: must not be empty")
    if not link.title.strip():
        raise ValidationFailedError("title: must not be empty")
    parts = urlsplit(link.url)
    if parts.scheme not in _SCHEMES or not parts.netloc:
        raise ValidationFailedError(f"url: {link.url!r} must be an http or https URL")
    for role in link.roles:
        if EntityRef(ROLE_TYPE, role) not in work.entities:
            raise ValidationFailedError(f"roles: no such role {role!r}")


def upsert_link(work: WorkingState, op: UpsertLink) -> None:
    """Create or replace ``op.link``."""
    _check_link(work, op.link)
    work.links[op.link.id] = op.link


def remove_link(work: WorkingState, op: RemoveLink) -> None:
    """Delete link ``op.id``; ``NotFoundError`` when absent."""
    if op.id not in work.links:
        raise NotFoundError(f"no such link: {op.id}")
    del work.links[op.id]


def _effective_roles(state: StoreState, email: str) -> set[str]:
    parents = {e.ref: e.parents for e in state.entities}
    seen: set[EntityRef] = set()
    todo = [EntityRef(USER_TYPE, email)]
    while todo:
        for parent in parents.get(todo.pop(), ()):
            if parent not in seen:
                seen.add(parent)
                todo.append(parent)
    return {ref.id for ref in seen if ref.type == ROLE_TYPE}


def visible_links(state: StoreState, email: str) -> tuple[LinkRecord, ...]:
    """The links an active ``email`` may see (no roles = everyone; else any role held), by position."""
    key = email.lower()
    info = next((u for u in state.users if u.email == key), None)
    if info is not None and info.state == "disabled":
        return ()
    if info is None and not any(e.ref == EntityRef(USER_TYPE, key) for e in state.entities):
        return ()
    roles = _effective_roles(state, key)
    shown = (link for link in state.links if not link.roles or roles.intersection(link.roles))
    return tuple(sorted(shown, key=lambda link: (link.position, link.title)))
