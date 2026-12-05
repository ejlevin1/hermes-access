"""``SqliteAccessRepository``: the SQLite store (stub; admin lane). WAL, one transaction per ``apply``,
schema-versioned with forward-only migrations."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from hermes_access_admin.domain.changes import Actor, ChangeSet
from hermes_access_admin.domain.reports import AuditEntry, StoreState

_LANE = "admin lane: SqliteAccessRepository is not built yet"


class SqliteAccessRepository:
    """``AccessRepository`` over a SQLite file."""

    def __init__(self, path: Path) -> None:
        raise NotImplementedError(_LANE)

    def load_state(self) -> StoreState:
        """See ``AccessRepository.load_state``."""
        raise NotImplementedError(_LANE)

    def apply(self, change: ChangeSet, *, actor: Actor, reason: str) -> int:
        """See ``AccessRepository.apply``."""
        raise NotImplementedError(_LANE)

    def audit(self, since: datetime | None, who: str | None) -> tuple[AuditEntry, ...]:
        """See ``AccessRepository.audit``."""
        raise NotImplementedError(_LANE)
