"""``FileSnapshotSink``: writes the snapshot JSON atomically (temp file in the same dir, fsync, rename; 0600).

Idempotent by generation; verifies what it wrote."""

from __future__ import annotations

import contextlib
import logging
import os
import stat
import tempfile
from pathlib import Path

from hermes_access_client.domain.errors import SnapshotError
from hermes_access_client.domain.snapshot import Snapshot, parse_snapshot_json

from hermes_access_admin.domain.errors import PublishError
from hermes_access_admin.domain.reports import SinkStatus

log = logging.getLogger(__name__)

_FILE_MODE = 0o600


def _display(path: Path) -> str:
    """``file:~/x`` for paths under the home, else ``file:<path>`` (never prints the home dir itself)."""
    try:
        return f"file:~/{path.relative_to(Path.home())}"
    except ValueError:
        return f"file:{path}"


def _published_generation(path: Path) -> int | None:
    """Generation of the valid snapshot at ``path``; None when absent or unreadable."""
    try:
        return parse_snapshot_json(path.read_bytes()).generation
    except (OSError, SnapshotError):
        return None


class FileSnapshotSink:
    """``SnapshotSink`` for a JSON file read by ``FileSnapshotSource``."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def publish(self, snapshot: Snapshot) -> str:
        """Write ``snapshot`` unless the file already holds this or a newer generation."""
        current = _published_generation(self._path)
        if current is not None and current >= snapshot.generation:
            log.info("snapshot at %s already at generation %d; nothing to write", self._path, current)
            return _display(self._path)
        payload = snapshot.model_dump_json(by_alias=True).encode()
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._write_atomically(payload)
        except OSError as exc:
            raise PublishError(f"cannot write the snapshot to {self._path}: {exc}") from exc
        if _published_generation(self._path) != snapshot.generation:
            raise PublishError(
                f"the snapshot written to {self._path} does not read back as generation {snapshot.generation}"
            )
        return _display(self._path)

    def _write_atomically(self, payload: bytes) -> None:
        fd, tmp_name = tempfile.mkstemp(dir=self._path.parent, prefix=f".{self._path.name}.", suffix=".tmp")
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                os.fchmod(handle.fileno(), _FILE_MODE)
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            tmp.replace(self._path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                tmp.unlink()
            raise

    def status(self) -> SinkStatus:
        """The target, the generation published there and whether the file mode is 0600."""
        try:
            mode_ok = stat.S_IMODE(self._path.stat().st_mode) & 0o077 == 0
        except FileNotFoundError:
            mode_ok = True
        return SinkStatus(
            name=_display(self._path), generation=_published_generation(self._path), mode_ok=mode_ok
        )
