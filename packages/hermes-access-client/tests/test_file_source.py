"""``FileSnapshotSource`` on ``tmp_path``: stat-driven reload, keep last good, fail closed."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path

import pytest
from hermes_access_client.adapters.file_source import FileSnapshotSource
from hermes_access_client.adapters.memory import FakeClock
from hermes_access_client.domain.snapshot import Snapshot

pytestmark = pytest.mark.adapter


def _write(path: Path, snapshot: Snapshot, **changes: object) -> None:
    text = snapshot.model_copy(update=changes).model_dump_json()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text)
    tmp.replace(path)  # atomic, new inode: what the file sink does


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "snapshot.json"


@pytest.fixture
def source(path: Path) -> FileSnapshotSource:
    return FileSnapshotSource(path, clock=FakeClock(2_000_000_000.0))


def test_missing_at_start_is_none_with_health_error(source: FileSnapshotSource) -> None:
    assert source.current() is None
    health = source.health()
    assert health.generation is None
    assert health.last_error is not None
    assert health.source_kind == "file"


def test_loads_and_reports_health(path: Path, source: FileSnapshotSource, snapshot: Snapshot) -> None:
    _write(path, snapshot)
    loaded = source.current()
    assert loaded is not None
    assert loaded.snapshot.generation == 1
    assert loaded.source_kind == "file"
    health = source.health()
    assert (health.generation, health.last_error) == (1, None)
    assert health.age_s is not None
    assert health.age_s > 0


def test_unchanged_file_is_not_parsed_again(
    path: Path, source: FileSnapshotSource, snapshot: Snapshot, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(path, snapshot)
    os.utime(path, ns=(1, 1))  # settled long ago: no same-tick rewrite is possible
    first = source.current()

    def fail(_self: Path) -> bytes:
        pytest.fail("re-read an unchanged file")

    monkeypatch.setattr(Path, "read_bytes", fail)
    assert source.current() is first


def test_fresh_publish_settles_to_one_stat(
    path: Path, source: FileSnapshotSource, snapshot: Snapshot, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(path, snapshot)
    mtime = path.stat().st_mtime_ns
    now = [mtime + 1]  # loaded right after the write
    monkeypatch.setattr(time, "time_ns", lambda: now[0])
    first = source.current()
    now[0] = mtime + 3_000_000_000  # well past the recent window
    assert source.current() is first  # one last recheck, which advances the read time
    reads: list[Path] = []
    original = Path.read_bytes

    def counting(self: Path) -> bytes:
        reads.append(self)
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", counting)
    for _ in range(5):
        assert source.current() is first
    assert not reads


def test_reload_on_change(path: Path, source: FileSnapshotSource, snapshot: Snapshot) -> None:
    _write(path, snapshot)
    source.current()
    _write(path, snapshot, generation=2)
    loaded = source.current()
    assert loaded is not None
    assert loaded.snapshot.generation == 2


def test_corrupt_file_keeps_last_good_and_logs_once(
    path: Path, source: FileSnapshotSource, snapshot: Snapshot, caplog: pytest.LogCaptureFixture
) -> None:
    _write(path, snapshot)
    source.current()
    path.write_text("{ not json")
    with caplog.at_level(logging.WARNING):
        loaded = [source.current() for _ in range(3)][-1]
    assert loaded is not None
    assert loaded.snapshot.generation == 1
    assert source.health().last_error is not None
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1
    _write(path, snapshot, generation=3)
    assert source.health().last_error is not None
    source.current()
    assert source.health().last_error is None


def test_newer_version_keeps_last_good(path: Path, source: FileSnapshotSource, snapshot: Snapshot) -> None:
    _write(path, snapshot)
    source.current()
    path.write_text(snapshot.model_dump_json().replace('"v":1', '"v":2'))
    loaded = source.current()
    assert loaded is not None
    assert loaded.snapshot.generation == 1
    assert "newer" in (source.health().last_error or "")


def test_same_size_rewrite_with_pinned_mtime_is_detected(
    path: Path, source: FileSnapshotSource, snapshot: Snapshot
) -> None:
    _write(path, snapshot)
    stamp = path.stat().st_mtime_ns
    source.current()
    path.write_text(snapshot.model_dump_json().replace('"v":1', '"v":2'))
    os.utime(path, ns=(stamp, stamp))  # same mtime, inode and size as the first load
    loaded = source.current()
    assert loaded is not None
    assert loaded.snapshot.generation == 1
    assert "newer" in (source.health().last_error or "")


def test_bad_file_at_start_is_none(path: Path, source: FileSnapshotSource) -> None:
    path.write_text("[]")
    assert source.current() is None
    assert source.health().last_error is not None


def test_file_vanishing_keeps_last_good_then_recovers(
    path: Path, source: FileSnapshotSource, snapshot: Snapshot
) -> None:
    _write(path, snapshot)
    source.current()
    path.unlink()
    loaded = source.current()
    assert loaded is not None
    assert source.health().last_error is not None
    _write(path, snapshot, generation=5)
    loaded = source.current()
    assert loaded is not None
    assert loaded.snapshot.generation == 5
