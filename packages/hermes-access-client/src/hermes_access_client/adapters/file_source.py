"""``FileSnapshotSource``: reads the published snapshot file, reloading only when it changed.

``current()`` does one ``os.stat`` per call and re-reads only when (mtime_ns, inode, size) changed. A
same-size in-place rewrite within one mtime tick leaves that key unchanged, so while the mtime is within
``_RECENT_NS`` of the last read (read time from the injected clock) the content hash is compared too
(settled files stay at one stat). An mtime ahead of the clock (skew) is rechecked only until the content was
confirmed once at that stat key, so it cannot keep the file hashed on every call. A corrupt,
newer-version or vanished file keeps the last good snapshot (``health().last_error`` says why; each distinct
error is logged once); a file that was never valid yields ``None`` (the client denies everything).
"""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path

from hermes_access_client.domain.decision import Health
from hermes_access_client.domain.errors import SnapshotError
from hermes_access_client.domain.snapshot import LoadedSnapshot, parse_snapshot_json
from hermes_access_client.ports import Clock

log = logging.getLogger(__name__)

SOURCE_KIND = "file"

_StatKey = tuple[int, int, int]
_RECENT_NS = 2_000_000_000  # covers coarse filesystem timestamp granularity


class FileSnapshotSource:
    """``SnapshotSource`` over a JSON file written atomically by the admin's file sink."""

    def __init__(self, path: Path, *, clock: Clock) -> None:
        self._path = path
        self._clock = clock
        self._loaded: LoadedSnapshot | None = None
        self._seen: _StatKey | None = None
        self._digest: bytes | None = None
        self._read_at_ns = 0
        self._future_confirmed = False  # content confirmed once while the mtime was ahead of the clock
        self._last_error: str | None = None
        self._logged: str | None = None

    def current(self) -> LoadedSnapshot | None:
        """The newest valid snapshot (the last good one on error, None before any)."""
        try:
            info = os.stat(self._path)  # noqa: PTH116 - one raw stat per call is the hot path
        except OSError as exc:
            self._seen = None
            self._fail(f"snapshot file unreadable: {exc.strerror or type(exc).__name__}")
            return self._loaded
        key = (info.st_mtime_ns, info.st_ino, info.st_size)
        if key != self._seen:
            self._seen = key
            self._reload()
        else:
            age = self._read_at_ns - info.st_mtime_ns
            if age < _RECENT_NS and not (age < 0 and self._future_confirmed):
                self._recheck_content(future=age < 0)
        return self._loaded

    def _recheck_content(self, *, future: bool) -> None:
        """Same stat key but mtime near the last read: a same-tick rewrite is possible, so compare content."""
        try:
            data = self._path.read_bytes()
        except OSError:
            return  # the next stat reports the vanished file
        if hashlib.sha256(data).digest() != self._digest:
            self._reload(data)
        else:
            self._read_at_ns = self._now_ns()  # advance so the recheck ends once the mtime is old enough
            self._future_confirmed = future

    def health(self) -> Health:
        """Generation, age since publish, last reload error, ``file``."""
        loaded = self._loaded
        if loaded is None:
            return Health(generation=None, age_s=None, last_error=self._last_error, source_kind=SOURCE_KIND)
        age = max(0.0, self._clock.now() - loaded.snapshot.published_at.timestamp())
        return Health(
            generation=loaded.snapshot.generation,
            age_s=age,
            last_error=self._last_error,
            source_kind=SOURCE_KIND,
        )

    def _now_ns(self) -> int:
        return int(self._clock.now() * 1e9)

    def _reload(self, data: bytes | None = None) -> None:
        self._read_at_ns = self._now_ns()
        self._future_confirmed = False
        try:
            if data is None:
                data = self._path.read_bytes()
            self._digest = hashlib.sha256(data).digest()
            snapshot = parse_snapshot_json(data)
        except (OSError, SnapshotError) as exc:
            self._fail(str(exc))
            return
        self._loaded = LoadedSnapshot(snapshot=snapshot, loaded_at=self._clock.now(), source_kind=SOURCE_KIND)
        self._last_error = None
        self._logged = None
        log.info("loaded snapshot generation %s", snapshot.generation)

    def _fail(self, message: str) -> None:
        self._last_error = message
        if message != self._logged:
            self._logged = message
            log.warning("%s (keeping %s)", message, "last good snapshot" if self._loaded else "no snapshot")
