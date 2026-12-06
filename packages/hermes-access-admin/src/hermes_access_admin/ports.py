"""Ports of the admin: store, snapshot sinks and the Hermes inventory (the engine port lives in the
client)."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from hermes_access_client.domain.snapshot import Snapshot

from hermes_access_admin.domain.changes import Actor, ChangeSet
from hermes_access_admin.domain.reports import AuditEntry, InventoryItem, SinkStatus, StoreHealth, StoreState


class AccessRepository(Protocol):
    """The admin store (SQLite). The only writer of access data; every write is audited."""

    def load_state(self) -> StoreState:
        """Everything in the store at its current generation."""
        ...

    def apply(self, change: ChangeSet, *, actor: Actor, reason: str) -> int:
        """Apply ``change`` atomically, bump and return the generation, write the audit entry.

        Raises ``NotFoundError``/``ConflictError`` (nothing written) when an op does not fit the store.
        """
        ...

    def audit(self, since: datetime | None, who: str | None) -> tuple[AuditEntry, ...]:
        """Audit entries, newest first, optionally since a time and/or by actor name."""
        ...

    def record(self, entry: AuditEntry) -> None:
        """Write one audit row that changes no access data (a rejected change, a logged denial); the
        generation is not bumped."""
        ...

    def touch_user(self, email: str, at: datetime) -> None:
        """Set ``last_seen`` of ``email`` to ``at`` (no generation, no audit row; unknown user: no-op)."""
        ...

    def health(self) -> StoreHealth:
        """Path, generation, schema version, writability and file mode of the store."""
        ...


class SnapshotSink(Protocol):
    """Where ``publish`` writes snapshots (file today; Redis reserved)."""

    def publish(self, snapshot: Snapshot) -> str:
        """Write ``snapshot`` atomically; returns a display name of the target (``file:~/...``)."""
        ...

    def status(self) -> SinkStatus:
        """The target's name, the generation currently published there and whether its mode is 0600."""
        ...


class HermesInventory(Protocol):
    """The profiles and boards of one Hermes home."""

    def profiles(self) -> tuple[InventoryItem, ...]:
        """Dirs under ``<hermes_home>/profiles`` plus ``default`` when the home has ``config.yaml``."""
        ...

    def boards(self) -> tuple[InventoryItem, ...]:
        """Dirs under ``<hermes_home>/kanban/boards``."""
        ...
