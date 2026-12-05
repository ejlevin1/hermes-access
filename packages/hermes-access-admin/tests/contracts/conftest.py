"""Contract kit for snapshot sink/source adapter pairs.

Every pair registered in ``PAIR_FACTORIES`` runs through every case in ``test_snapshot_contract.py``. A new
pair (for example Redis) is accepted only when the whole kit is green for it.

To register a pair:

1. Write a factory ``def my_pair(tmp_path: Path) -> Pair`` that builds a fresh sink and a ``make_source``
   callable returning a new, independent source over the same target (each call is a new reader process).
2. Fill the fault injectors: ``garble`` (replace the published payload with garbage), ``truncate`` (cut it
   short), ``publish_newer_version`` (replace it with a snapshot whose ``v`` is above the supported one) and
   ``mode`` (the permission bits of the published payload, or ``None`` when the medium has no file mode).
3. Add the factory to ``PAIR_FACTORIES``. Nothing else changes: the cases pick it up by parametrisation.

The in-memory source of the client (``MemorySnapshotSource``) is not a pair: it has no sink-shaped writer
(``publish`` returns nothing, there is no ``status`` and no persisted medium to damage).
"""

from __future__ import annotations

import json
import stat
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest
from hermes_access_admin.adapters.file_sink import FileSnapshotSink
from hermes_access_admin.ports import SnapshotSink
from hermes_access_client.adapters.file_source import FileSnapshotSource
from hermes_access_client.adapters.system_clock import SystemClock
from hermes_access_client.domain.hermes_schema import HERMES_SCHEMA
from hermes_access_client.domain.snapshot import AppInfo, PolicyText, Snapshot
from hermes_access_client.ports import SnapshotSource


@dataclass(frozen=True, slots=True, kw_only=True)
class Pair:
    """One sink plus a factory for readers of the same target, and the fault injectors of its medium."""

    name: str
    sink: SnapshotSink
    make_source: Callable[[], SnapshotSource]
    garble: Callable[[], None]
    truncate: Callable[[], None]
    publish_newer_version: Callable[[], None]
    mode: Callable[[], int | None]


def file_pair(tmp_path: Path) -> Pair:
    """``FileSnapshotSink`` + ``FileSnapshotSource`` on one file under ``tmp_path``."""
    path = tmp_path / "snap" / "access-snapshot.json"

    def newer() -> None:
        data = json.loads(path.read_text())
        data["v"] = 2
        path.write_text(json.dumps(data))

    def garble() -> None:
        path.write_bytes(b"\x00not json at all{{")

    def truncate() -> None:
        path.write_bytes(path.read_bytes()[:25])

    return Pair(
        name="file",
        sink=FileSnapshotSink(path),
        make_source=lambda: FileSnapshotSource(path, clock=SystemClock()),
        garble=garble,
        truncate=truncate,
        publish_newer_version=newer,
        mode=lambda: stat.S_IMODE(path.stat().st_mode),
    )


PAIR_FACTORIES: dict[str, Callable[[Path], Pair]] = {"file": file_pair}


@pytest.fixture(params=sorted(PAIR_FACTORIES))
def pair(request: pytest.FixtureRequest, tmp_path: Path) -> Pair:
    """Each registered sink/source pair, fresh per test."""
    return PAIR_FACTORIES[str(request.param)](tmp_path)


def _make_snapshot(generation: int, *, marker: str = "") -> Snapshot:
    return Snapshot(
        generation=generation,
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        schema=HERMES_SCHEMA,
        policies=(PolicyText(id="p1", text="permit(principal, action, resource);"),),
        roles_index={"alice@example.com": ("family", marker or f"gen{generation}")},
        group_roles={"local:family": ("family",)},
        apps=(AppInfo(name="example-app", namespace="ExampleApp"),),
    )


MakeSnapshot = Callable[..., Snapshot]


@pytest.fixture
def make_snapshot() -> MakeSnapshot:
    """Builds a small valid snapshot; ``marker`` shows up in ``roles_index`` so readers differ."""
    return _make_snapshot
