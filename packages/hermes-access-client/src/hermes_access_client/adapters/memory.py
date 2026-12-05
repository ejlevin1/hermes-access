"""In-memory adapters for tests and embedding: ``MemorySnapshotSource``, ``StaticGroupSource``, ``FakeClock``
(stubs; client lane). Every source/sink adapter must pass the shared contract kit."""

from __future__ import annotations

from hermes_access_client.domain.decision import GroupLookup, Health
from hermes_access_client.domain.snapshot import LoadedSnapshot, Snapshot

_LANE = "client lane"


class MemorySnapshotSource:
    """``SnapshotSource`` holding a snapshot set by the test (``publish``)."""

    def publish(self, snapshot: Snapshot) -> None:
        """Make ``snapshot`` current."""
        raise NotImplementedError(_LANE)

    def current(self) -> LoadedSnapshot | None:
        """The last published snapshot."""
        raise NotImplementedError(_LANE)

    def health(self) -> Health:
        """Generation, age, ``memory``."""
        raise NotImplementedError(_LANE)


class StaticGroupSource:
    """``GroupSource`` answering from a fixed token -> groups map."""

    def __init__(self, groups_by_token: dict[str, frozenset[str]]) -> None:
        self._groups_by_token = groups_by_token

    def groups_for(self, token: str, exp: float) -> GroupLookup:
        """Known groups for a mapped token, unknown otherwise."""
        raise NotImplementedError(_LANE)


class FakeClock:
    """``Clock`` that only moves when told."""

    def __init__(self, start: float = 0.0) -> None:
        self._now = start

    def now(self) -> float:
        """The current fake time."""
        raise NotImplementedError(_LANE)

    def advance(self, seconds: float) -> None:
        """Move time forward."""
        raise NotImplementedError(_LANE)
