"""``LinksCachePort`` on disk: one JSON file per user under ``PORTAL_CACHE_DIR`` (atomic replace)."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
from datetime import datetime
from pathlib import Path

from hermes_access_client.domain.access_api import MyAppsResponse
from hermes_access_client.domain.ids import user_id
from pydantic import BaseModel, ValidationError

from hermes_access_portal.domain.records import CachedLinks

logger = logging.getLogger(__name__)

FILE_MODE = 0o600
DIR_MODE = 0o700


class _Entry(BaseModel):
    """The on-disk shape: ``{apps, cached_at}`` for one verified email."""

    apps: MyAppsResponse
    cached_at: datetime


class FileLinksCache:
    """Last-good links per user; a corrupt or unreadable file counts as a miss."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def _path(self, email: str) -> Path:
        digest = hashlib.sha256(user_id(email).encode("utf-8")).hexdigest()
        return self._directory / f"links-{digest}.json"

    async def get(self, email: str) -> CachedLinks | None:
        """The cached links of ``email``, or ``None``."""
        return await asyncio.to_thread(self._read, self._path(email))

    async def put(self, email: str, links: CachedLinks) -> None:
        """Write the links of ``email`` (temp file + rename)."""
        entry = _Entry(apps=links.apps, cached_at=links.cached_at)
        try:
            await asyncio.to_thread(self._write, self._path(email), entry.model_dump_json())
        except OSError:
            logger.warning("links cache write failed", exc_info=False)

    @staticmethod
    def _read(path: Path) -> CachedLinks | None:
        try:
            raw = path.read_bytes()
        except OSError:
            return None
        try:
            entry = _Entry.model_validate_json(raw)
        except ValidationError:
            logger.warning("links cache file is corrupt; ignoring it")
            return None
        return CachedLinks(apps=entry.apps, cached_at=entry.cached_at)

    def _write(self, path: Path, text: str) -> None:
        self._directory.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
        temp = path.with_suffix(f".{os.getpid()}.tmp")
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, FILE_MODE)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        temp.replace(path)
