"""``FsHermesInventory``: lists the profiles and boards of a Hermes home on disk (read-only)."""

from __future__ import annotations

import logging
from pathlib import Path

from hermes_access_client.domain.refs import BOARD_TYPE, PROFILE_TYPE, EntityRef

from hermes_access_admin.domain.errors import InventoryError
from hermes_access_admin.domain.reports import InventoryItem

log = logging.getLogger(__name__)

DEFAULT_PROFILE = "default"


def _subdirs(parent: Path) -> list[str]:
    """Names of the visible directories under ``parent`` (empty when it does not exist)."""
    try:
        return sorted(p.name for p in parent.iterdir() if p.is_dir() and not p.name.startswith("."))
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise InventoryError(f"cannot list {parent}: {exc}") from exc


class FsHermesInventory:
    """``HermesInventory`` over ``<hermes_home>/profiles`` and ``<hermes_home>/kanban/boards``."""

    def __init__(self, hermes_home: Path) -> None:
        self._home = hermes_home

    def profiles(self) -> tuple[InventoryItem, ...]:
        """Dirs under ``profiles/`` plus ``default`` when the home itself has a ``config.yaml``."""
        names = _subdirs(self._home / "profiles")
        if (self._home / "config.yaml").is_file() and DEFAULT_PROFILE not in names:
            names = [DEFAULT_PROFILE, *names]
        return tuple(InventoryItem(ref=EntityRef(PROFILE_TYPE, n)) for n in names)

    def boards(self) -> tuple[InventoryItem, ...]:
        """Dirs under ``kanban/boards/``."""
        names = _subdirs(self._home / "kanban" / "boards")
        return tuple(InventoryItem(ref=EntityRef(BOARD_TYPE, n)) for n in names)
