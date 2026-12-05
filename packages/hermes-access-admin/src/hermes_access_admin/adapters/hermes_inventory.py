"""``FsHermesInventory``: lists profiles and boards of a Hermes home on disk (stub; admin lane)."""

from __future__ import annotations

from pathlib import Path

from hermes_access_admin.domain.reports import InventoryItem

_LANE = "admin lane: FsHermesInventory is not built yet"


class FsHermesInventory:
    """``HermesInventory`` over ``<hermes_home>/profiles`` and ``<hermes_home>/kanban/boards``."""

    def __init__(self, hermes_home: Path) -> None:
        raise NotImplementedError(_LANE)

    def profiles(self) -> tuple[InventoryItem, ...]:
        """See ``HermesInventory.profiles``."""
        raise NotImplementedError(_LANE)

    def boards(self) -> tuple[InventoryItem, ...]:
        """See ``HermesInventory.boards``."""
        raise NotImplementedError(_LANE)
