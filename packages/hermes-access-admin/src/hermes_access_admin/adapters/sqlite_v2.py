"""Store v2 rows: user info, owners, Default roles and links (read into / written from a ``StoreState``)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import cast

from hermes_access_client.domain.refs import GROUP_TYPE, ROLE_TYPE, USER_TYPE, EntityRef

from hermes_access_admin.domain.records import (
    OWNER_ADMIN,
    EntityOwner,
    LinkRecord,
    MembershipOwner,
    UserInfo,
    UserState,
)
from hermes_access_admin.domain.reports import StoreState

_OWNED_TABLES = {USER_TYPE: "users", GROUP_TYPE: "groups", ROLE_TYPE: "roles"}
_STATES: dict[str, UserState] = {"invited": "invited", "active": "active", "disabled": "disabled"}


@dataclass(frozen=True, slots=True, kw_only=True)
class V2Facts:
    """The v2 part of a ``StoreState`` as the tables hold it."""

    users: tuple[UserInfo, ...] = ()
    entity_owners: tuple[EntityOwner, ...] = ()
    membership_owners: tuple[MembershipOwner, ...] = ()
    default_roles: tuple[str, ...] = ()
    links: tuple[LinkRecord, ...] = ()


def _when(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _read_users(conn: sqlite3.Connection) -> tuple[UserInfo, ...]:
    rows = conn.execute(
        "SELECT id, state, name, first_seen, last_seen, defaults_applied_at FROM users ORDER BY id"
    )
    return tuple(
        UserInfo(
            email=r[0],
            state=_STATES[r[1]],
            name=r[2],
            first_seen=_when(r[3]),
            last_seen=_when(r[4]),
            defaults_applied_at=_when(r[5]),
        )
        for r in rows
    )


def _read_owners(conn: sqlite3.Connection) -> tuple[EntityOwner, ...]:
    return tuple(
        EntityOwner(ref=EntityRef(type_, row[0]), owner=row[1])
        for type_, table in _OWNED_TABLES.items()
        for row in conn.execute(f"SELECT id, owner FROM {table} WHERE owner != ? ORDER BY id", (OWNER_ADMIN,))
    )


def _read_edge_owners(conn: sqlite3.Connection) -> tuple[MembershipOwner, ...]:
    rows = conn.execute(
        "SELECT member_type, member_id, parent_type, parent_id, owner FROM memberships WHERE owner != ? "
        "ORDER BY member_type, member_id, parent_type, parent_id",
        (OWNER_ADMIN,),
    )
    return tuple(
        MembershipOwner(member=EntityRef(r[0], r[1]), parent=EntityRef(r[2], r[3]), owner=r[4]) for r in rows
    )


def _read_links(conn: sqlite3.Connection) -> tuple[LinkRecord, ...]:
    rows = conn.execute(
        "SELECT id, title, url, icon, description, roles_json, owner, position FROM links "
        "ORDER BY position, id"
    )
    return tuple(
        LinkRecord(
            id=r[0],
            title=r[1],
            url=r[2],
            icon=r[3],
            description=r[4],
            roles=tuple(cast("list[str]", json.loads(r[5]))),
            owner=r[6],
            position=r[7],
        )
        for r in rows
    )


def read_v2(conn: sqlite3.Connection) -> V2Facts:
    """Every v2 fact in the store."""
    row = conn.execute("SELECT value_json FROM settings WHERE key = 'default_roles'").fetchone()
    return V2Facts(
        users=_read_users(conn),
        entity_owners=_read_owners(conn),
        membership_owners=_read_edge_owners(conn),
        default_roles=tuple(cast("list[str]", json.loads(row[0]))) if row else (),
        links=_read_links(conn),
    )


def _write_users(conn: sqlite3.Connection, old: StoreState, new: StoreState) -> None:
    for info in new.users:
        if old.user(info.email) != info:
            conn.execute(
                "UPDATE users SET state = ?, name = ?, first_seen = ?, last_seen = ?, "
                "defaults_applied_at = ? WHERE id = ?",
                (
                    info.state,
                    info.name,
                    _iso(info.first_seen),
                    _iso(info.last_seen),
                    _iso(info.defaults_applied_at),
                    info.email,
                ),
            )


def _write_owners(
    conn: sqlite3.Connection, old: StoreState, new: StoreState, touched: set[EntityRef]
) -> None:
    refs = touched | {o.ref for o in old.entity_owners} | {o.ref for o in new.entity_owners}
    for ref in refs:
        table = _OWNED_TABLES.get(ref.type)
        if table is not None:
            conn.execute(f"UPDATE {table} SET owner = ? WHERE id = ?", (new.owner_of(ref), ref.id))
    edges = {(o.member, o.parent) for o in (*old.membership_owners, *new.membership_owners)}
    edges |= {(e.ref, p) for e in new.entities if e.ref in touched for p in e.parents}
    for member, parent in edges:
        conn.execute(
            "UPDATE memberships SET owner = ? WHERE member_type = ? AND member_id = ? "
            "AND parent_type = ? AND parent_id = ?",
            (new.membership_owner(member, parent), member.type, member.id, parent.type, parent.id),
        )


def _write_links(conn: sqlite3.Connection, old: StoreState, new: StoreState) -> None:
    kept = {link.id for link in new.links}
    for link in old.links:
        if link.id not in kept:
            conn.execute("DELETE FROM links WHERE id = ?", (link.id,))
    for link in new.links:
        if link in old.links:
            continue
        conn.execute(
            "INSERT INTO links (id, title, url, icon, description, roles_json, owner, position) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET title = excluded.title, "
            "url = excluded.url, icon = excluded.icon, description = excluded.description, "
            "roles_json = excluded.roles_json, owner = excluded.owner, position = excluded.position",
            (
                link.id,
                link.title,
                link.url,
                link.icon,
                link.description,
                json.dumps(list(link.roles)),
                link.owner,
                link.position,
            ),
        )


def write_v2(conn: sqlite3.Connection, old: StoreState, new: StoreState, touched: set[EntityRef]) -> None:
    """Make the v2 rows equal ``new``; ``touched`` are the entities whose rows were rewritten (their owner
    columns are set again). Call after the entity rows are written."""
    _write_users(conn, old, new)
    _write_owners(conn, old, new, touched)
    _write_links(conn, old, new)
    if old.default_roles != new.default_roles:
        conn.execute(
            "UPDATE settings SET value_json = ? WHERE key = 'default_roles'",
            (json.dumps(list(new.default_roles)),),
        )


def v2_delta(old: StoreState, new: StoreState) -> tuple[dict[str, object], dict[str, object]]:
    """The (before, after) audit JSON parts for users, Default roles and links that changed."""
    before: dict[str, object] = {}
    after: dict[str, object] = {}
    users_b = [u.email for u in old.users if new.user(u.email) != u]
    users_a = [u.email for u in new.users if old.user(u.email) != u]
    if users_b or users_a:
        before["users"], after["users"] = users_b, users_a
    links_b = [link.id for link in old.links if link not in new.links]
    links_a = [link.id for link in new.links if link not in old.links]
    if links_b or links_a:
        before["links"], after["links"] = links_b, links_a
    if old.default_roles != new.default_roles:
        before["default_roles"], after["default_roles"] = list(old.default_roles), list(new.default_roles)
    return before, after
