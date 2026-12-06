"""``SqliteAccessRepository``: the SQLite store. WAL; every write is ONE ``BEGIN IMMEDIATE`` transaction (the
change, generation + 1 and the audit row); schema-versioned with forward-only migrations."""

from __future__ import annotations

import logging
import os
import sqlite3
import stat
from collections.abc import Callable, Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import TypeAdapter

from hermes_access_admin.adapters.sqlite_rows import WriteContext, read_generation, read_state, write_diff
from hermes_access_admin.adapters.sqlite_schema import CURRENT_VERSION, ensure_current, stored_version
from hermes_access_admin.domain.changes import Actor, ActorKind, ChangeSet
from hermes_access_admin.domain.errors import StoreError
from hermes_access_admin.domain.reports import AuditEntry, StoreHealth, StoreState
from hermes_access_admin.services.state_ops import apply_change

log = logging.getLogger(__name__)

_CHANGE = TypeAdapter(ChangeSet)
_FILE_MODE = 0o600
_BUSY_TIMEOUT_S = 30.0
_Outcome = Literal["applied", "rejected", "dry-run", "denied"]
_OUTCOMES: dict[str, _Outcome] = {
    "applied": "applied",
    "rejected": "rejected",
    "dry-run": "dry-run",
    "denied": "denied",
}
_KINDS: dict[str, ActorKind] = {"cli": "cli", "agent": "agent", "web": "web"}
_AuditRow = tuple[str, str, str, str | None, str, str, str, int, str, str, str | None]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class SqliteAccessRepository:
    """``AccessRepository`` over a SQLite file (created 0600; one connection per operation)."""

    def __init__(self, path: Path, *, now: Callable[[], datetime] = _utc_now) -> None:
        self._path = path
        self._now = now
        self._create_file()
        with self._write():
            pass  # the transaction itself runs the migrations and the version guard

    @property
    def path(self) -> Path:
        """The SQLite file."""
        return self._path

    def _create_file(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            os.close(os.open(self._path, os.O_CREAT | os.O_RDWR, _FILE_MODE))
        except OSError as exc:
            raise StoreError(f"cannot create the store at {self._path}: {exc}") from exc

    def _connect(self) -> sqlite3.Connection:
        try:
            conn = sqlite3.connect(self._path, timeout=_BUSY_TIMEOUT_S, isolation_level=None)
            conn.execute("PRAGMA journal_mode=WAL")
        except sqlite3.Error as exc:
            raise StoreError(f"cannot open the store at {self._path}: {exc}") from exc
        return conn

    @contextmanager
    def _write(self) -> Generator[sqlite3.Connection]:
        """One ``BEGIN IMMEDIATE`` transaction: migrations + version guard first; commit or roll back."""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            ensure_current(conn)
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    @contextmanager
    def _read(self) -> Generator[sqlite3.Connection]:
        conn = self._connect()
        try:
            conn.execute("BEGIN")
            if stored_version(conn) > CURRENT_VERSION:
                ensure_current(conn)  # raises SchemaVersionError
            yield conn
        finally:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            conn.close()

    def load_state(self) -> StoreState:
        """See ``AccessRepository.load_state``."""
        with self._read() as conn:
            return read_state(conn)

    def apply(self, change: ChangeSet, *, actor: Actor, reason: str) -> int:
        """See ``AccessRepository.apply``."""
        now = self._now()
        with self._write() as conn:
            old = read_state(conn)
            new = apply_change(old, change)
            before, after = write_diff(conn, old, new, WriteContext(actor=actor.name, at=now.isoformat()))
            generation = old.generation + 1
            conn.execute("UPDATE meta SET value = ? WHERE key = 'generation'", (str(generation),))
            entry = AuditEntry(
                at=now, actor=actor, reason=reason, change=change, generation=generation, outcome="applied"
            )
            _insert_audit(conn, _row(entry, (before, after)))
        log.debug("applied %d ops as generation %d", len(change.ops), generation)
        return generation

    def record(self, entry: AuditEntry) -> None:
        """See ``AccessRepository.record``."""
        with self._write() as conn:
            generation = entry.generation if entry.generation is not None else read_generation(conn)
            stamped = AuditEntry(
                at=entry.at,
                actor=entry.actor,
                reason=entry.reason,
                change=entry.change,
                generation=generation,
                outcome=entry.outcome,
            )
            _insert_audit(conn, _row(stamped, ("{}", "{}")))

    def touch_user(self, email: str, at: datetime) -> None:
        """See ``AccessRepository.touch_user``."""
        with self._write() as conn:
            conn.execute("UPDATE users SET last_seen = ? WHERE id = ?", (at.isoformat(), email.lower()))

    def audit(self, since: datetime | None, who: str | None) -> tuple[AuditEntry, ...]:
        """See ``AccessRepository.audit``."""
        sql = (
            "SELECT at, actor_kind, actor_name, session_id, what, reason, generation, outcome, via FROM audit"
            " WHERE (? IS NULL OR at >= ?) AND (? IS NULL OR actor_name = ?) ORDER BY id DESC"
        )
        floor = since.replace(tzinfo=UTC) if since is not None and since.tzinfo is None else since
        floor_text = floor.isoformat() if floor is not None else None
        with self._read() as conn:
            rows = conn.execute(sql, (floor_text, floor_text, who, who)).fetchall()
        return tuple(_entry(r) for r in rows)

    def health(self) -> StoreHealth:
        """See ``AccessRepository.health``."""
        mode = stat.S_IMODE(self._path.stat().st_mode)
        with self._read() as conn:
            generation, version = read_generation(conn), stored_version(conn)
        return StoreHealth(
            path=str(self._path),
            generation=generation,
            schema_version=version,
            code_version=CURRENT_VERSION,
            writable=os.access(self._path, os.W_OK) and os.access(self._path.parent, os.W_OK),
            mode_ok=mode & 0o077 == 0,
        )


def _row(entry: AuditEntry, delta: tuple[str, str]) -> _AuditRow:
    what = _CHANGE.dump_json(entry.change).decode()
    actor = entry.actor
    generation = entry.generation if entry.generation is not None else -1
    at = entry.at.isoformat()
    return (
        at,
        actor.kind,
        actor.name,
        actor.session_id,
        what,
        *delta,
        generation,
        entry.reason,
        entry.outcome,
        actor.via,
    )


def _insert_audit(conn: sqlite3.Connection, row: _AuditRow) -> None:
    conn.execute(
        "INSERT INTO audit (at, actor_kind, actor_name, session_id, what, before, after, generation, reason,"
        " outcome, via) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        row,
    )


def _entry(row: tuple[str, str, str, str | None, str, str, int, str, str | None]) -> AuditEntry:
    at, kind, name, session, what, reason, generation, outcome, via = row
    return AuditEntry(
        at=datetime.fromisoformat(at),
        actor=Actor(kind=_KINDS.get(kind, "cli"), name=name, session_id=session, via=via),
        reason=reason,
        change=_CHANGE.validate_json(what),
        generation=generation,
        outcome=_OUTCOMES[outcome],
    )
