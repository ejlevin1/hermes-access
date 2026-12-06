"""A copy of a v1 store migrates to v2 losslessly: same data, owners admin, no Default-role backfill."""

from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from hermes_access_admin.adapters.sqlite_repository import SqliteAccessRepository
from hermes_access_admin.adapters.sqlite_schema import MIGRATIONS
from hermes_access_admin.domain.changes import (
    Actor,
    AddPolicy,
    AssignMembership,
    ChangeSet,
    RegisterApp,
    UpsertEntity,
)
from hermes_access_admin.domain.reports import StoreState
from hermes_access_admin.services.publisher import build_snapshot
from hermes_access_client.domain.manifest import Manifest
from hermes_access_client.domain.refs import EntityRef

AT = datetime(2026, 1, 1, tzinfo=UTC)
ALICE = EntityRef("Hermes::User", "alice@example.com")
FAMILY = EntityRef("Hermes::Role", "family")
PERMIT = 'permit(principal in Hermes::Role::"family", action, resource);'
Make = Callable[..., Manifest]


def _v1_copy(path: Path, manifest: Manifest) -> None:
    """A store exactly as the v1 schema holds it (users, roles, groups, edges, policies, app, audit)."""
    with sqlite3.connect(path) as conn:
        for statement in MIGRATIONS[0][1]:
            conn.execute(statement)
        conn.execute("INSERT INTO meta (key, value) VALUES ('schema_version', '1')")
        conn.execute("UPDATE meta SET value = '4' WHERE key = 'generation'")
        conn.executemany("INSERT INTO users (id) VALUES (?)", [("alice@example.com",), ("bob@example.com",)])
        conn.execute("INSERT INTO roles (id) VALUES ('family')")
        conn.execute("INSERT INTO groups (id, kind) VALUES ('local:kids', 'local')")
        conn.execute(
            "INSERT INTO entity_attrs (type, id, name, value_json) VALUES "
            "('Hermes::User', 'alice@example.com', 'email', '\"alice@example.com\"'), "
            "('Hermes::User', 'alice@example.com', 'attrs', '[]'), "
            "('Hermes::User', 'bob@example.com', 'email', '\"bob@example.com\"'), "
            "('Hermes::User', 'bob@example.com', 'attrs', '[]'), "
            "('Hermes::Group', 'local:kids', 'kind', '\"local\"'), "
            "('Hermes::Group', 'local:kids', 'name', '\"kids\"'), "
            "('Hermes::Role', 'family', 'description', '\"\"')"
        )
        conn.execute(
            "INSERT INTO memberships (member_type, member_id, parent_type, parent_id) VALUES "
            "('Hermes::User', 'alice@example.com', 'Hermes::Role', 'family')"
        )
        conn.execute(
            "INSERT INTO policies (id, text, owner, enabled, created_by) VALUES (?, ?, 'admin', 1, 'alice')",
            ("p1", PERMIT),
        )
        conn.executemany(
            "INSERT INTO policies (id, text, owner, enabled, created_by) VALUES (?, ?, ?, 1, 'alice')",
            [(d.id, d.text, f"app:{manifest.app}") for d in manifest.default_policies],
        )
        conn.execute(
            "INSERT INTO apps (name, namespace, manifest_v, schema, manifest_json, registered_at) "
            "VALUES (?, ?, 1, ?, ?, ?)",
            (
                manifest.app,
                manifest.namespace,
                manifest.schema_text,
                manifest.model_dump_json(by_alias=True),
                AT.isoformat(),
            ),
        )
        conn.execute(
            "INSERT INTO audit (at, actor_kind, actor_name, session_id, what, before, after, reason, "
            "generation, outcome) VALUES (?, 'cli', 'alice', NULL, '{\"ops\": []}', '{}', '{}', 'seed', 4, "
            "'applied')",
            (AT.isoformat(),),
        )


def _fresh_state(tmp_path: Path, manifest: Manifest) -> StoreState:
    """The same data written by the current code into a fresh store."""
    repo = SqliteAccessRepository(tmp_path / "fresh.sqlite")
    ops = (
        AssignMembership(member=ALICE, parent=FAMILY),
        UpsertEntity(entity=EntityRef("Hermes::User", "bob@example.com"), attrs={}),
        UpsertEntity(entity=EntityRef("Hermes::Group", "local:kids"), attrs={}),
        AddPolicy(id="p1", text=PERMIT, owner="admin"),
        RegisterApp(manifest=manifest),
    )
    repo.apply(ChangeSet(ops=ops), actor=Actor(kind="cli", name="alice"), reason="seed")
    return repo.load_state()


@pytest.mark.adapter
def test_a_v1_store_copy_migrates_losslessly(tmp_path: Path, make_manifest: Make) -> None:
    manifest = make_manifest()
    original = tmp_path / "v1.sqlite"
    _v1_copy(original, manifest)
    copy = tmp_path / "copy.sqlite"
    shutil.copy(original, copy)

    migrated = SqliteAccessRepository(copy)
    state = migrated.load_state()

    assert state.generation == 4
    assert next(e for e in state.entities if e.ref == ALICE).parents == (FAMILY,)
    assert EntityRef("Hermes::Group", "local:kids") in {e.ref for e in state.entities}
    assert ("p1", PERMIT, "admin", True) in [(p.id, p.text, p.owner, p.enabled) for p in state.policies]
    assert [a.name for a in state.apps] == [manifest.app]
    assert state.entity_owners == () and state.membership_owners == ()
    assert state.default_roles == () and state.links == ()
    assert {u.email: u.state for u in state.users} == {
        "alice@example.com": "active",
        "bob@example.com": "active",
    }
    assert all(u.defaults_applied_at is not None for u in state.users)
    assert [(e.reason, e.generation) for e in migrated.audit(None, None)] == [("seed", 4)]
    assert migrated.health().schema_version == 2
    with sqlite3.connect(original) as conn:  # the original file is untouched
        assert conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone() == ("1",)


@pytest.mark.adapter
def test_the_migrated_snapshot_equals_a_fresh_one_but_for_generation_and_time(
    tmp_path: Path, make_manifest: Make
) -> None:
    manifest = make_manifest()
    _v1_copy(tmp_path / "v1.sqlite", manifest)
    state = SqliteAccessRepository(tmp_path / "v1.sqlite").load_state()
    got = build_snapshot(state, published_at=AT)
    want = build_snapshot(_fresh_state(tmp_path, manifest), published_at=AT)
    assert got.entities == want.entities
    assert got.roles_index == want.roles_index
    assert got.group_roles == want.group_roles
    assert got.model_copy(update={"generation": 0}) == want.model_copy(update={"generation": 0})
