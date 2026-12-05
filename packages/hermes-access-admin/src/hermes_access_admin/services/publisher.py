"""Builds Snapshot v1 from a ``StoreState`` (stub; admin lane).

Semantics: only enabled policies; schema = ``merged_schema`` of every app fragment; ``roles_index`` and
``group_roles`` are transitive closures; entities in Cedar JSON; ``published_at`` from the ``Clock``.
"""

from __future__ import annotations

from datetime import datetime

from hermes_access_client.domain.snapshot import Snapshot

from hermes_access_admin.domain.reports import StoreState


def build_snapshot(state: StoreState, *, published_at: datetime) -> Snapshot:
    """Snapshot v1 of ``state`` (generation = ``state.generation``)."""
    raise NotImplementedError("admin lane")
