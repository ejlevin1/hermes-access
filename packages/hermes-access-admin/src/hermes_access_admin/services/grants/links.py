"""Landing links: ``UpsertLink``/``RemoveLink`` and ``visible_links`` (lane grants implements)."""

from __future__ import annotations

from hermes_access_admin.domain.changes import RemoveLink, UpsertLink
from hermes_access_admin.domain.records import LinkRecord
from hermes_access_admin.domain.reports import StoreState
from hermes_access_admin.services.working import WorkingState

_TODO = "landing links are not implemented yet"


def upsert_link(work: WorkingState, op: UpsertLink) -> None:
    """Create or replace ``op.link``."""
    raise NotImplementedError(_TODO)


def remove_link(work: WorkingState, op: RemoveLink) -> None:
    """Delete link ``op.id``; ``NotFoundError`` when absent."""
    raise NotImplementedError(_TODO)


def visible_links(state: StoreState, email: str) -> tuple[LinkRecord, ...]:
    """The links an active ``email`` may see (no roles = everyone; else any role held), by position."""
    raise NotImplementedError(_TODO)
