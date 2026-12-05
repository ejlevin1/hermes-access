"""``FileSnapshotSource``: reads the published snapshot file, reloading on change (stub; client lane).

Semantics: stat-based reload; a bad or newer-version file keeps the last good snapshot and records
``last_error`` in ``health()``; source kind ``file``.
"""

from __future__ import annotations

from pathlib import Path

from hermes_access_client.domain.decision import Health
from hermes_access_client.domain.snapshot import LoadedSnapshot
from hermes_access_client.ports import Clock

_LANE = "client lane: FileSnapshotSource is not built yet"


class FileSnapshotSource:
    """``SnapshotSource`` over a JSON file written atomically by the admin's file sink."""

    def __init__(self, path: Path, *, clock: Clock) -> None:
        raise NotImplementedError(_LANE)

    def current(self) -> LoadedSnapshot | None:
        """The newest valid snapshot (last good one on error)."""
        raise NotImplementedError(_LANE)

    def health(self) -> Health:
        """Generation, age, last error, ``file``."""
        raise NotImplementedError(_LANE)
