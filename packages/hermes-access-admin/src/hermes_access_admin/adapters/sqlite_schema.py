"""SQLite schema of the admin store: ordered, forward-only migrations and the version guard."""

from __future__ import annotations

import sqlite3

from hermes_access_admin.domain.errors import SchemaVersionError

_V1 = (
    "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE users (id TEXT PRIMARY KEY)",
    "CREATE TABLE groups (id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('entra', 'local')))",
    "CREATE TABLE roles (id TEXT PRIMARY KEY)",
    """CREATE TABLE inventory (
        type TEXT NOT NULL, id TEXT NOT NULL,
        state TEXT NOT NULL CHECK (state IN ('seen', 'gone')), seen_at TEXT NOT NULL,
        PRIMARY KEY (type, id))""",
    """CREATE TABLE entity_attrs (
        type TEXT NOT NULL, id TEXT NOT NULL, name TEXT NOT NULL, value_json TEXT NOT NULL,
        PRIMARY KEY (type, id, name))""",
    """CREATE TABLE memberships (
        member_type TEXT NOT NULL, member_id TEXT NOT NULL,
        parent_type TEXT NOT NULL, parent_id TEXT NOT NULL,
        PRIMARY KEY (member_type, member_id, parent_type, parent_id))""",
    """CREATE TABLE policies (
        id TEXT PRIMARY KEY, text TEXT NOT NULL, owner TEXT NOT NULL, enabled INTEGER NOT NULL,
        created_by TEXT NOT NULL)""",
    """CREATE TABLE policy_tests (
        app TEXT NOT NULL, name TEXT NOT NULL, test_json TEXT NOT NULL, PRIMARY KEY (app, name))""",
    """CREATE TABLE apps (
        name TEXT PRIMARY KEY, namespace TEXT NOT NULL UNIQUE, manifest_v INTEGER NOT NULL,
        schema TEXT NOT NULL, manifest_json TEXT NOT NULL, registered_at TEXT NOT NULL)""",
    """CREATE TABLE audit (
        id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor_kind TEXT NOT NULL,
        actor_name TEXT NOT NULL, session_id TEXT, what TEXT NOT NULL, before TEXT NOT NULL,
        after TEXT NOT NULL, reason TEXT NOT NULL, generation INTEGER NOT NULL, outcome TEXT NOT NULL)""",
    "INSERT INTO meta (key, value) VALUES ('generation', '0')",
)

_V2 = (
    "ALTER TABLE users ADD COLUMN owner TEXT NOT NULL DEFAULT 'admin'",
    "ALTER TABLE groups ADD COLUMN owner TEXT NOT NULL DEFAULT 'admin'",
    "ALTER TABLE roles ADD COLUMN owner TEXT NOT NULL DEFAULT 'admin'",
    "ALTER TABLE memberships ADD COLUMN owner TEXT NOT NULL DEFAULT 'admin'",
    """ALTER TABLE users ADD COLUMN state TEXT NOT NULL DEFAULT 'active'
        CHECK (state IN ('invited', 'active', 'disabled'))""",
    "ALTER TABLE users ADD COLUMN name TEXT",
    "ALTER TABLE users ADD COLUMN first_seen TEXT",
    "ALTER TABLE users ADD COLUMN last_seen TEXT",
    "ALTER TABLE users ADD COLUMN defaults_applied_at TEXT",
    # Users that exist before v2 never get Default roles applied retroactively (no backfill).
    "UPDATE users SET defaults_applied_at = strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now')",
    "CREATE TABLE settings (key TEXT PRIMARY KEY, value_json TEXT NOT NULL)",
    "INSERT INTO settings (key, value_json) VALUES ('default_roles', '[]')",
    """CREATE TABLE links (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL, icon TEXT,
        description TEXT NOT NULL DEFAULT '', roles_json TEXT NOT NULL DEFAULT '[]',
        owner TEXT NOT NULL DEFAULT 'admin', position INTEGER NOT NULL DEFAULT 0)""",
    "ALTER TABLE audit ADD COLUMN via TEXT",
)

MIGRATIONS: tuple[tuple[int, tuple[str, ...]], ...] = ((1, _V1), (2, _V2))
"""Ordered ``(version, statements)``; a migration is never edited once released, only appended to."""

CURRENT_VERSION = MIGRATIONS[-1][0]


def stored_version(conn: sqlite3.Connection) -> int:
    """The schema version recorded in the file (0 for a fresh database)."""
    has_meta = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone()
    if has_meta is None:
        return 0
    row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    return int(row[0]) if row else 0


def ensure_current(conn: sqlite3.Connection) -> None:
    """Inside an open write transaction: refuse a newer schema, run any missing migrations in order."""
    version = stored_version(conn)
    if version > CURRENT_VERSION:
        raise SchemaVersionError(
            f"store schema v{version} is newer than this hermes-access (v{CURRENT_VERSION}); upgrade it"
        )
    for number, statements in MIGRATIONS:
        if number <= version:
            continue
        for statement in statements:
            conn.execute(statement)
        conn.execute(
            "INSERT INTO meta (key, value) VALUES ('schema_version', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (str(number),),
        )
