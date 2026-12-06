"""``LinksCachePort`` on disk: one JSON file per user under ``PORTAL_CACHE_DIR`` (atomic replace)."""

from __future__ import annotations

import logging
from pathlib import Path

from hermes_access_portal.domain.records import CachedLinks

logger = logging.getLogger(__name__)


class FileLinksCache:
    """Last-good links per user; a corrupt or unreadable file counts as a miss."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    async def get(self, email: str) -> CachedLinks | None:
        """The cached links of ``email``, or ``None``."""
        raise NotImplementedError

    async def put(self, email: str, links: CachedLinks) -> None:
        """Write the links of ``email`` (temp file + rename)."""
        raise NotImplementedError
