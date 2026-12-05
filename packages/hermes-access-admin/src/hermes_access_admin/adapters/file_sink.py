"""``FileSnapshotSink``: writes the snapshot JSON atomically (temp file + fsync + rename; stub; admin
lane)."""

from __future__ import annotations

from pathlib import Path

from hermes_access_client.domain.snapshot import Snapshot

_LANE = "admin lane: FileSnapshotSink is not built yet"


class FileSnapshotSink:
    """``SnapshotSink`` for a JSON file read by ``FileSnapshotSource``."""

    def __init__(self, path: Path) -> None:
        raise NotImplementedError(_LANE)

    def publish(self, snapshot: Snapshot) -> str:
        """See ``SnapshotSink.publish``."""
        raise NotImplementedError(_LANE)
