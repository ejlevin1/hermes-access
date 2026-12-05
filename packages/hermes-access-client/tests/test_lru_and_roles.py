"""Bounded LRU memo and the role lookup."""

from __future__ import annotations

from hermes_access_client.domain.snapshot import Snapshot
from hermes_access_client.services.decision_cache import BoundedLru
from hermes_access_client.services.roles import roles_of


def test_lru_evicts_the_least_recently_used() -> None:
    lru: BoundedLru[str, int] = BoundedLru(max_entries=2)
    lru.put("a", 1)
    lru.put("b", 2)
    assert lru.get("a") == 1  # refresh a
    lru.put("c", 3)
    assert lru.get("b") is None
    assert (lru.get("a"), lru.get("c")) == (1, 3)
    assert len(lru) == 2


def test_lru_clear_drops_everything() -> None:
    lru: BoundedLru[str, int] = BoundedLru()
    lru.put("a", 1)
    lru.clear()
    assert lru.get("a") is None


def test_roles_of_snapshot(snapshot: Snapshot) -> None:
    assert roles_of(snapshot, " Alice@example.com ", iter(["guid-ops", "unknown"])) == {
        "family",
        "viewer",
        "operator",
    }
    assert roles_of(snapshot, "alice@example.com", None) == {"family", "viewer"}
