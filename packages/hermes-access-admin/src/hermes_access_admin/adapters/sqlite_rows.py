"""Row mapping of the SQLite store: read a whole ``StoreState``, write the difference between two states."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TypeVar

from hermes_access_client.domain.manifest_v2 import manifest_v1_view, parse_any_manifest
from hermes_access_client.domain.refs import (
    BOARD_TYPE,
    GROUP_TYPE,
    PROFILE_TYPE,
    ROLE_TYPE,
    USER_TYPE,
    CedarValue,
    EntityRef,
)

from hermes_access_admin.adapters.sqlite_v2 import read_v2, v2_delta, write_v2
from hermes_access_admin.domain.reports import AppRecord, EntityRecord, PolicyRecord, StoreState

K = TypeVar("K")
V = TypeVar("V")

_TABLE_OF = {USER_TYPE: "users", GROUP_TYPE: "groups", ROLE_TYPE: "roles"}
_INVENTORY_TYPES = (PROFILE_TYPE, BOARD_TYPE)


def read_generation(conn: sqlite3.Connection) -> int:
    """The store's current generation."""
    row = conn.execute("SELECT value FROM meta WHERE key='generation'").fetchone()
    return int(row[0]) if row else 0


def _entity_refs(conn: sqlite3.Connection) -> dict[EntityRef, bool]:
    """Every stored entity ref, with its ``gone`` flag."""
    refs: dict[EntityRef, bool] = {}
    for type_, table in _TABLE_OF.items():
        refs.update({EntityRef(type_, row[0]): False for row in conn.execute(f"SELECT id FROM {table}")})
    for row in conn.execute("SELECT type, id, state FROM inventory"):
        refs[EntityRef(row[0], row[1])] = row[2] == "gone"
    return refs


def read_state(conn: sqlite3.Connection) -> StoreState:
    """Everything in the store (call inside one read transaction for a consistent view)."""
    attrs: dict[EntityRef, dict[str, CedarValue]] = {}
    for type_, id_, name, value in conn.execute("SELECT type, id, name, value_json FROM entity_attrs"):
        attrs.setdefault(EntityRef(type_, id_), {})[name] = json.loads(value)
    parents: dict[EntityRef, list[EntityRef]] = {}
    for mt, mi, pt, pi in conn.execute(
        "SELECT member_type, member_id, parent_type, parent_id FROM memberships"
    ):
        parents.setdefault(EntityRef(mt, mi), []).append(EntityRef(pt, pi))
    entities = tuple(
        EntityRecord(
            ref=ref,
            attrs=attrs.get(ref, {}),
            parents=tuple(sorted(parents.get(ref, ()), key=_ref_key)),
            gone=gone,
        )
        for ref, gone in sorted(_entity_refs(conn).items(), key=lambda kv: _ref_key(kv[0]))
    )
    policies = tuple(
        PolicyRecord(id=r[0], text=r[1], owner=r[2], enabled=bool(r[3]))
        for r in conn.execute("SELECT id, text, owner, enabled FROM policies ORDER BY id")
    )
    apps = tuple(
        AppRecord(name=r[0], namespace=r[1], manifest_json=r[2])
        for r in conn.execute("SELECT name, namespace, manifest_json FROM apps ORDER BY name")
    )
    v2 = read_v2(conn)
    return StoreState(
        generation=read_generation(conn),
        entities=entities,
        policies=policies,
        apps=apps,
        users=v2.users,
        entity_owners=v2.entity_owners,
        membership_owners=v2.membership_owners,
        default_roles=v2.default_roles,
        links=v2.links,
    )


def _ref_key(ref: EntityRef) -> tuple[str, str]:
    return (ref.type, ref.id)


@dataclass(frozen=True, slots=True, kw_only=True)
class WriteContext:
    """Who/when the rows being written are attributed to."""

    actor: str
    at: str


def _delete_entity(conn: sqlite3.Connection, ref: EntityRef) -> None:
    table = _TABLE_OF.get(ref.type)
    if table is not None:
        conn.execute(f"DELETE FROM {table} WHERE id = ?", (ref.id,))
    else:
        conn.execute("DELETE FROM inventory WHERE type = ? AND id = ?", (ref.type, ref.id))
    conn.execute("DELETE FROM entity_attrs WHERE type = ? AND id = ?", (ref.type, ref.id))
    conn.execute("DELETE FROM memberships WHERE member_type = ? AND member_id = ?", (ref.type, ref.id))


def _write_entity(conn: sqlite3.Connection, rec: EntityRecord, ctx: WriteContext) -> None:
    ref = rec.ref
    if ref.type == USER_TYPE:
        conn.execute("INSERT OR IGNORE INTO users (id) VALUES (?)", (ref.id,))
    elif ref.type == ROLE_TYPE:
        conn.execute("INSERT OR IGNORE INTO roles (id) VALUES (?)", (ref.id,))
    elif ref.type == GROUP_TYPE:
        kind = rec.attrs.get("kind")
        conn.execute("INSERT OR REPLACE INTO groups (id, kind) VALUES (?, ?)", (ref.id, kind or "local"))
    else:
        conn.execute(
            "INSERT INTO inventory (type, id, state, seen_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(type, id) DO UPDATE SET state = excluded.state",
            (ref.type, ref.id, "gone" if rec.gone else "seen", ctx.at),
        )
    conn.execute("DELETE FROM entity_attrs WHERE type = ? AND id = ?", (ref.type, ref.id))
    conn.executemany(
        "INSERT INTO entity_attrs (type, id, name, value_json) VALUES (?, ?, ?, ?)",
        [(ref.type, ref.id, k, json.dumps(v, sort_keys=True)) for k, v in rec.attrs.items()],
    )
    conn.execute("DELETE FROM memberships WHERE member_type = ? AND member_id = ?", (ref.type, ref.id))
    conn.executemany(
        "INSERT INTO memberships (member_type, member_id, parent_type, parent_id) VALUES (?, ?, ?, ?)",
        [(ref.type, ref.id, p.type, p.id) for p in rec.parents],
    )


def _write_policy(conn: sqlite3.Connection, rec: PolicyRecord, ctx: WriteContext) -> None:
    conn.execute(
        "INSERT INTO policies (id, text, owner, enabled, created_by) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET text = excluded.text, owner = excluded.owner, "
        "enabled = excluded.enabled",
        (rec.id, rec.text, rec.owner, int(rec.enabled), ctx.actor),
    )


def _write_app(conn: sqlite3.Connection, rec: AppRecord, ctx: WriteContext) -> None:
    parsed = parse_any_manifest(json.loads(rec.manifest_json))
    manifest = manifest_v1_view(parsed)
    conn.execute(
        "INSERT INTO apps (name, namespace, manifest_v, schema, manifest_json, registered_at) "
        "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(name) DO UPDATE SET namespace = excluded.namespace, "
        "manifest_v = excluded.manifest_v, schema = excluded.schema, manifest_json = excluded.manifest_json",
        (rec.name, rec.namespace, parsed.v, manifest.schema_text, rec.manifest_json, ctx.at),
    )
    conn.execute("DELETE FROM policy_tests WHERE app = ?", (rec.name,))
    conn.executemany(
        "INSERT INTO policy_tests (app, name, test_json) VALUES (?, ?, ?)",
        [(rec.name, t.name, t.model_dump_json(by_alias=True)) for t in manifest.tests],
    )


def _delete_app(conn: sqlite3.Connection, name: str) -> None:
    conn.execute("DELETE FROM apps WHERE name = ?", (name,))
    conn.execute("DELETE FROM policy_tests WHERE app = ?", (name,))


def _sync_table(
    old: Mapping[K, V],
    new: Mapping[K, V],
    delete: Callable[[K], object],
    write: Callable[[V], None],
) -> tuple[list[V], list[V]]:
    """Apply the difference ``old`` -> ``new`` through ``delete``/``write``; returns the (before, after)
    values of every key that changed."""
    before = [v for k, v in old.items() if new.get(k) != v]
    after = [v for k, v in new.items() if old.get(k) != v]
    for key in old:
        if key not in new:
            delete(key)
    for value in after:
        write(value)
    return before, after


def write_diff(
    conn: sqlite3.Connection, old: StoreState, new: StoreState, ctx: WriteContext
) -> tuple[str, str]:
    """Make the rows equal ``new`` touching only what differs from ``old``; returns the (before, after) JSON
    of the changed entities, policies and apps for the audit row."""
    ent_before, ent_after = _sync_table(
        {e.ref: e for e in old.entities},
        {e.ref: e for e in new.entities},
        lambda ref: _delete_entity(conn, ref),
        lambda rec: _write_entity(conn, rec, ctx),
    )
    pol_before, pol_after = _sync_table(
        {p.id: p for p in old.policies},
        {p.id: p for p in new.policies},
        lambda pid: conn.execute("DELETE FROM policies WHERE id = ?", (pid,)),
        lambda rec: _write_policy(conn, rec, ctx),
    )
    app_before, app_after = _sync_table(
        {a.name: a for a in old.apps},
        {a.name: a for a in new.apps},
        lambda name: _delete_app(conn, name),
        lambda rec: _write_app(conn, rec, ctx),
    )
    write_v2(conn, old, new, {e.ref for e in ent_after})
    extra_before, extra_after = v2_delta(old, new)
    return (
        _delta_json(ent_before, pol_before, app_before, extra_before),
        _delta_json(ent_after, pol_after, app_after, extra_after),
    )


def _delta_json(
    entities: list[EntityRecord],
    policies: list[PolicyRecord],
    apps: list[AppRecord],
    extra: dict[str, object],
) -> str:
    return json.dumps(
        {
            "entities": [_entity_json(e) for e in entities],
            "policies": [_policy_json(p) for p in policies],
            "apps": [a.name for a in apps],
            **extra,
        },
        sort_keys=True,
    )


def _entity_json(rec: EntityRecord) -> dict[str, object]:
    return {
        "ref": str(rec.ref),
        "attrs": dict(rec.attrs),
        "parents": [str(p) for p in rec.parents],
        "gone": rec.gone,
    }


def _policy_json(rec: PolicyRecord) -> dict[str, object]:
    return {"id": rec.id, "owner": rec.owner, "enabled": rec.enabled, "text": rec.text}
