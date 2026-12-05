"""Cases every snapshot sink/source pair must pass (see ``conftest.py`` for how to register a pair)."""

from __future__ import annotations

import contextlib
import threading
import time
from typing import TYPE_CHECKING

import pytest
from hermes_access_admin.domain.errors import AccessAdminError
from hermes_access_client.adapters.cedar_engine import CedarEngine
from hermes_access_client.adapters.system_clock import SystemClock
from hermes_access_client.domain.decision import Request
from hermes_access_client.domain.refs import ActionRef, EntityRef
from hermes_access_client.services.access_client import AccessClient

if TYPE_CHECKING:
    from conftest import MakeSnapshot, Pair

pytestmark = pytest.mark.adapter


def test_round_trip_every_field(pair: Pair, make_snapshot: MakeSnapshot) -> None:
    published = make_snapshot(3)
    pair.sink.publish(published)
    loaded = pair.make_source().current()
    assert loaded is not None
    assert loaded.snapshot == published
    assert loaded.snapshot.model_dump(by_alias=True) == published.model_dump(by_alias=True)


def test_health_reports_generation_and_no_error(pair: Pair, make_snapshot: MakeSnapshot) -> None:
    pair.sink.publish(make_snapshot(4))
    source = pair.make_source()
    source.current()
    health = source.health()
    assert (health.generation, health.last_error) == (4, None)
    assert health.age_s is not None


def test_sink_status_matches_published(pair: Pair, make_snapshot: MakeSnapshot) -> None:
    pair.sink.publish(make_snapshot(5))
    assert pair.sink.status().generation == 5


def test_generation_is_monotonic(pair: Pair, make_snapshot: MakeSnapshot) -> None:
    pair.sink.publish(make_snapshot(5, marker="new"))
    with contextlib.suppress(AccessAdminError):  # refusing an older publish is as good as ignoring it
        pair.sink.publish(make_snapshot(2, marker="old"))
    loaded = pair.make_source().current()
    assert loaded is not None
    assert loaded.snapshot.generation == 5
    assert loaded.snapshot.roles_index["alice@example.com"][-1] == "new"


@pytest.mark.parametrize("damage", ["garble", "truncate", "publish_newer_version"])
def test_last_good_kept_on_bad_snapshot(pair: Pair, make_snapshot: MakeSnapshot, damage: str) -> None:
    pair.sink.publish(make_snapshot(1))
    source = pair.make_source()
    good = source.current()
    assert good is not None
    getattr(pair, damage)()
    kept = source.current()
    assert kept is not None
    assert kept.snapshot == good.snapshot
    health = source.health()
    assert health.generation == 1
    assert health.last_error


def test_recovers_after_corruption(pair: Pair, make_snapshot: MakeSnapshot) -> None:
    pair.sink.publish(make_snapshot(1))
    source = pair.make_source()
    source.current()
    pair.garble()
    source.current()
    pair.sink.publish(make_snapshot(2))
    loaded = source.current()
    assert loaded is not None
    assert loaded.snapshot.generation == 2
    assert source.health().last_error is None


def test_fail_closed_when_nothing_published(pair: Pair, make_snapshot: MakeSnapshot) -> None:
    source = pair.make_source()
    assert source.current() is None
    assert source.health().generation is None
    client = AccessClient(app="example-app", source=source, engine=CedarEngine(), clock=SystemClock())
    assert client.roles_of("alice@example.com", None) == frozenset()
    request = Request(
        principal="alice@example.com",
        groups=frozenset(),
        action=ActionRef("Hermes", "profile.view"),
        resource=EntityRef("Hermes::Profile", "assistant"),
        context={},
    )
    assert client.is_authorized(request).allow is False


def test_fail_closed_when_first_snapshot_is_bad(pair: Pair, make_snapshot: MakeSnapshot) -> None:
    pair.sink.publish(make_snapshot(1))
    pair.garble()
    source = pair.make_source()
    assert source.current() is None
    assert source.health().last_error


def test_newer_version_refused_at_start(pair: Pair, make_snapshot: MakeSnapshot) -> None:
    pair.sink.publish(make_snapshot(1))
    pair.publish_newer_version()
    source = pair.make_source()
    assert source.current() is None
    assert source.health().last_error


def test_published_mode_is_0600(pair: Pair, make_snapshot: MakeSnapshot) -> None:
    pair.sink.publish(make_snapshot(1))
    mode = pair.mode()
    if mode is not None:
        assert mode == 0o600
    assert pair.sink.status().mode_ok is True


def test_reader_never_sees_a_partial_snapshot(pair: Pair, make_snapshot: MakeSnapshot) -> None:
    pair.sink.publish(make_snapshot(1))
    source = pair.make_source()
    source.current()
    last = 40
    errors: list[str] = []

    def writer() -> None:
        for generation in range(2, last + 1):
            pair.sink.publish(make_snapshot(generation))

    thread = threading.Thread(target=writer)
    deadline = time.monotonic() + 30
    seen: list[int] = []
    thread.start()
    while thread.is_alive() and time.monotonic() < deadline:
        loaded = source.current()
        assert loaded is not None
        snap = loaded.snapshot
        if snap.roles_index["alice@example.com"][-1] != f"gen{snap.generation}":
            errors.append(f"torn snapshot at generation {snap.generation}")
        seen.append(snap.generation)
    thread.join(timeout=30)
    assert not thread.is_alive()
    assert not errors
    assert seen == sorted(seen)
    assert source.health().last_error is None
    final = source.current()
    assert final is not None
    assert final.snapshot.generation == last
