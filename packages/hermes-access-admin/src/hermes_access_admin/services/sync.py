"""Inventory sync: profiles/boards on disk vs the store, as a ``ChangeSet`` (stub; admin lane)."""

from __future__ import annotations

from hermes_access_admin.domain.changes import ChangeSet
from hermes_access_admin.domain.reports import InventoryItem, StoreState


def plan_sync(state: StoreState, found: tuple[InventoryItem, ...]) -> ChangeSet:
    """Upsert new profiles/boards (keeping stored attrs of existing ones), remove vanished ones."""
    raise NotImplementedError("admin lane")
