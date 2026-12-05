from __future__ import annotations

import json
import stat
from datetime import UTC, datetime
from pathlib import Path

import pytest
from hermes_access_admin.adapters.file_sink import FileSnapshotSink
from hermes_access_admin.adapters.hermes_inventory import FsHermesInventory
from hermes_access_admin.domain.errors import PublishError
from hermes_access_client.domain.refs import EntityRef
from hermes_access_client.domain.snapshot import Snapshot, parse_snapshot_json

pytestmark = pytest.mark.adapter
SCHEMA = "namespace Hermes {}"


def _snapshot(generation: int) -> Snapshot:
    return Snapshot(generation=generation, published_at=datetime(2026, 1, 1, tzinfo=UTC), schema=SCHEMA)


def test_inventory_lists_profiles_default_and_boards(home: Path) -> None:
    inventory = FsHermesInventory(home)
    assert [i.ref for i in inventory.profiles()] == [
        EntityRef("Hermes::Profile", "default"),
        EntityRef("Hermes::Profile", "assistant"),
        EntityRef("Hermes::Profile", "household"),
    ]
    assert [i.ref for i in inventory.boards()] == [EntityRef("Hermes::Board", "main")]


def test_inventory_without_config_has_no_default_and_ignores_files_and_hidden_dirs(home: Path) -> None:
    (home / "config.yaml").unlink()
    (home / "profiles" / ".cache").mkdir()
    (home / "profiles" / "notes.txt").write_text("x")
    names = [i.ref.id for i in FsHermesInventory(home).profiles()]
    assert names == ["assistant", "household"]


def test_inventory_of_a_missing_home_is_empty(tmp_path: Path) -> None:
    inventory = FsHermesInventory(tmp_path / "nope")
    assert inventory.profiles() == ()
    assert inventory.boards() == ()


def test_sink_writes_0600_and_the_file_parses(tmp_path: Path) -> None:
    path = tmp_path / "out" / "snapshot.json"
    name = FileSnapshotSink(path).publish(_snapshot(3))
    assert name.startswith("file:")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert parse_snapshot_json(path.read_bytes()).generation == 3
    assert list(path.parent.iterdir()) == [path]


def test_sink_never_writes_an_older_generation_and_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "snapshot.json"
    sink = FileSnapshotSink(path)
    sink.publish(_snapshot(5))
    before = path.read_bytes()
    sink.publish(_snapshot(4))
    sink.publish(_snapshot(5))
    assert path.read_bytes() == before
    sink.publish(_snapshot(6))
    assert parse_snapshot_json(path.read_bytes()).generation == 6


def test_sink_repairs_a_corrupt_file(tmp_path: Path) -> None:
    path = tmp_path / "snapshot.json"
    path.write_text("{not json")
    FileSnapshotSink(path).publish(_snapshot(1))
    assert parse_snapshot_json(path.read_bytes()).generation == 1


def test_sink_failure_leaves_no_partial_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "snapshot.json"
    FileSnapshotSink(path).publish(_snapshot(1))
    good = path.read_bytes()

    def boom(self: Path, target: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", boom)
    with pytest.raises(PublishError, match="disk full"):
        FileSnapshotSink(path).publish(_snapshot(2))
    monkeypatch.undo()
    assert path.read_bytes() == good
    assert list(tmp_path.iterdir()) == [path]


def test_sink_status_reports_generation_and_mode(tmp_path: Path) -> None:
    path = tmp_path / "snapshot.json"
    sink = FileSnapshotSink(path)
    assert sink.status().generation is None
    sink.publish(_snapshot(2))
    assert (sink.status().generation, sink.status().mode_ok) == (2, True)
    path.chmod(0o644)
    assert not sink.status().mode_ok
    assert json.loads(path.read_text())["v"] == 1
